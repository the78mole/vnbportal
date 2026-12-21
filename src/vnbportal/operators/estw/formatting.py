"""Generic, schema-less human-readable rendering for CLI output.

Response shapes vary per endpoint and can change over time, so this renders
whatever comes back - a list of dicts as one indented paragraph per item, a
single dict as indented key/value lines - rather than assuming fixed columns
or fields.
"""

from __future__ import annotations

from typing import Any


def format_result(data: Any) -> str:
    if isinstance(data, list):
        if not data:
            return "(leer)"
        if all(isinstance(item, dict) for item in data):
            return format_list(data)
        return "\n".join(str(item) for item in data)
    if isinstance(data, dict):
        return format_dict(data)
    return str(data)


def format_list(items: list[dict[str, Any]]) -> str:
    """One numbered paragraph per item, full contents indented via `format_dict`."""
    blocks = []
    for i, item in enumerate(items, start=1):
        body = format_dict(item, indent=1)
        blocks.append(f"[{i}]\n{body}" if body else f"[{i}]")
    return "\n\n".join(blocks)


def format_dict(obj: dict[str, Any], indent: int = 0) -> str:
    pad = "  " * indent
    lines: list[str] = []
    for key, value in obj.items():
        if isinstance(value, dict):
            if not value:
                lines.append(f"{pad}{key}: {{}}")
            else:
                lines.append(f"{pad}{key}:")
                lines.append(format_dict(value, indent + 1))
        elif isinstance(value, list):
            if not value:
                lines.append(f"{pad}{key}: []")
            elif all(isinstance(item, dict) for item in value):
                lines.append(f"{pad}{key}:")
                for i, item in enumerate(value):
                    lines.append(f"{pad}  [{i}]")
                    lines.append(format_dict(item, indent + 2))
            else:
                lines.append(f"{pad}{key}: {', '.join(str(item) for item in value)}")
        else:
            lines.append(f"{pad}{key}: {_scalar(value)}")
    return "\n".join(lines)


def _scalar(value: Any) -> str:
    return "" if value is None else str(value)


# --- Requests ("Anträge", epilot schema "opportunity") - domain-specific rendering ---
#
# `list_requests()`'s raw response is deeply nested (`groups[].results[]`,
# plus a separate top-level `includes.active_workflow` keyed by entity id
# for the status) and far too verbose for a terminal - mirrors the portal's
# own grouped list view, not something you'd want to read as-is. These two
# functions curate that down to one line per request (`short=True`) or one
# short paragraph with a task checklist (`short=False`), the same idea as
# bayernwerk-client's `map.formatting.render_orders`.

_DONE_TASK_STATUSES = ("COMPLETED", "SKIPPED")
"""Task-level status values that count as "done" for the progress fraction -
confirmed against the portal frontend bundle (`status:"COMPLETED"` on a step);
`SKIPPED` is included too since it's not outstanding work either way."""


def flatten_requests(
    list_requests_response: dict[str, Any],
    *,
    workflows: dict[str, Any] | None = None,
    own_contact_id: str | None = None,
) -> list[dict[str, Any]]:
    """Flatten `list_requests()`'s `groups[].results[]` into one dict per
    request, enriched with everything `render_requests` needs that isn't
    directly on the raw item:

    - `status`: merged in from the separate `includes.active_workflow` map
      (keyed by entity id).
    - `anschlussnehmer`: picked from the `customer` relation list (requires
      `"customer"` in `list_requests(fields=...)`, which is the default) -
      the party that isn't `own_contact_id` (see `EstwClient.own_contact_id`;
      pass `None` to just take the first entry, e.g. when not logged in as
      an installer with a known contact id).
    - `tasks`/`progress`: from `list_request_workflows()`'s batch response
      (pass as `workflows`), which is the actual per-step checklist the
      portal shows ("Antragsprüfung", "Netzverträglichkeitsprüfung wird
      durchgeführt", ...) - omitted (empty tasks, `None` progress) if
      `workflows` isn't given.
    """
    statuses = list_requests_response.get("includes", {}).get("active_workflow", {})
    tasks_by_id = _tasks_by_entity_id(workflows) if workflows else {}

    items = []
    for group in list_requests_response.get("groups", []):
        for item in group.get("results", []):
            entity_id = item.get("_id")
            status = (statuses.get(entity_id) or {}).get("status")
            tasks = tasks_by_id.get(entity_id, [])
            done = sum(1 for task in tasks if task["status"] in _DONE_TASK_STATUSES)
            items.append(
                {
                    **item,
                    "status": status,
                    "anschlussnehmer": _pick_anschlussnehmer(item.get("customer"), own_contact_id),
                    "tasks": tasks,
                    "progress": (done, len(tasks)) if tasks else None,
                }
            )
    return items


def _tasks_by_entity_id(workflows: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    """`list_request_workflows()`'s `results[].portal_workflows[].tasks[]`,
    reduced to `{entity_id: [{"label": ..., "status": ...}, ...]}` - the
    installer-facing label (what Daniel sees as the assigned party) rather
    than the internal `name`, which often has operator-only notes attached.
    """
    by_id: dict[str, list[dict[str, str]]] = {}
    for result in workflows.get("results", []):
        tasks = []
        for workflow in result.get("portal_workflows", []):
            for task in workflow.get("tasks", []):
                label = (task.get("installer") or {}).get("label") or task.get("name", "?")
                tasks.append({"label": label, "status": task.get("status", "?")})
        by_id[result.get("entity_id")] = tasks
    return by_id


def _pick_anschlussnehmer(customers: list[dict[str, Any]] | None, own_contact_id: str | None) -> str:
    """Best-effort pick of the "Anschlussnehmer" (grid connection customer) from
    an opportunity's `customer` relation list, which mixes the installer's own
    contact in with the actual customer(s) and carries no reliable role tag to
    tell them apart - excluding `own_contact_id` (the logged-in installer's own
    contact, from `EstwClient.own_contact_id`) is the best signal available.
    """
    if not customers:
        return "-"
    others = [c for c in customers if c.get("id") != own_contact_id] if own_contact_id else customers[1:]
    candidates = others or customers
    return candidates[0].get("_title", "-")


def render_requests(items: list[dict[str, Any]], *, short: bool = False) -> str:
    """Human-readable rendering of `flatten_requests(list_requests())`.

    `short=True` prints only the headline per request (no task checklist/
    details), one per line rather than separated by a blank line.
    """
    if not items:
        return "(leer)"
    separator = "\n" if short else "\n\n"
    return separator.join(_render_request(item, short=short) for item in items)


def _render_request(item: dict[str, Any], *, short: bool = False) -> str:
    status = item.get("status") or "-"
    date = _short_date(item.get("_created_at"))
    number = item.get("opportunity_number", "-")
    anschlussnehmer = item.get("anschlussnehmer", "-")
    title = item.get("_title", "-")
    progress = item.get("progress")
    progress_str = f"{progress[0]}/{progress[1]} erledigt" if progress else "-"

    headline = f"{status} | {date} | {number} | {anschlussnehmer} | {title} | {progress_str}"
    if short:
        return headline

    lines = [headline]
    for task in item.get("tasks", []):
        mark = "x" if task["status"] in _DONE_TASK_STATUSES else " "
        lines.append(f"  [{mark}] {task['label']}")
    return "\n".join(lines)


def _short_date(value: Any) -> str:
    if not isinstance(value, str):
        return "-"
    date_part = value.split("T", 1)[0]
    year, _, rest = date_part.partition("-")
    month, _, day = rest.partition("-")
    if not (year and month and day):
        return date_part
    return f"{day}.{month}.{year}"
