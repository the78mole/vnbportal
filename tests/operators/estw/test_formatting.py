from vnbportal.operators.estw.formatting import (
    flatten_requests,
    format_dict,
    format_list,
    format_result,
    render_requests,
)


def test_format_result_empty_list():
    assert format_result([]) == "(leer)"


def test_format_result_list_of_dicts_renders_as_paragraphs():
    output = format_result([{"id": "1", "name": "A"}, {"id": "2", "name": "B"}])

    assert output == format_list([{"id": "1", "name": "A"}, {"id": "2", "name": "B"}])


def test_format_result_list_of_scalars():
    assert format_result(["a", "b"]) == "a\nb"


def test_format_result_single_dict_delegates_to_format_dict():
    assert format_result({"a": 1}) == format_dict({"a": 1})


def test_format_result_scalar_passthrough():
    assert format_result(42) == "42"
    assert format_result(None) == "None"


def test_format_list_numbers_items_and_shows_nested_fields():
    items = [
        {"id": "1", "customer": {"lastname": "Mustermann", "firstname": "Max"}},
        {"id": "2"},
    ]

    output = format_list(items)
    blocks = output.split("\n\n")

    assert blocks[0].startswith("[1]")
    assert "customer:" in blocks[0]
    assert "lastname: Mustermann" in blocks[0]
    assert blocks[1].startswith("[2]")


def test_format_dict_nested_dict_and_list():
    data = {
        "name": "Test",
        "address": {"city": "Erlangen", "zip": "91052"},
        "tags": ["a", "b"],
        "children": [{"id": 1}, {"id": 2}],
        "empty_dict": {},
        "empty_list": [],
    }

    output = format_dict(data)

    assert "name: Test" in output
    assert "address:" in output
    assert "  city: Erlangen" in output
    assert "tags: a, b" in output
    assert "children:" in output
    assert "[0]" in output and "[1]" in output
    assert "empty_dict: {}" in output
    assert "empty_list: []" in output


_LIST_REQUESTS_RESPONSE = {
    "groups": [
        {
            "group": "estw-1234",
            "results": [
                {
                    "_id": "id-1267",
                    "_schema": "opportunity",
                    "_title": "Erlangen, Musterweg 1",
                    "_created_at": "2026-08-10T20:35:16.680Z",
                    "opportunity_number": "ESTW-1234",
                    "customer": [
                        {"id": "installer-id", "_title": "Daniel Glaser"},
                        {"id": "customer-id", "_title": "Max Mustermann"},
                    ],
                }
            ],
        },
        {
            "group": "estw-1235",
            "results": [
                {
                    "_id": "id-1186",
                    "_schema": "opportunity",
                    "_title": "Erlangen, Musterstraße 1",
                    "_created_at": "2026-07-30T19:32:08.928Z",
                    "opportunity_number": "ESTW-1235",
                }
            ],
        },
    ],
    "includes": {"active_workflow": {"id-1267": {"status": "STARTED"}}},
}

_WORKFLOWS_RESPONSE = {
    "results": [
        {
            "entity_id": "id-1267",
            "portal_workflows": [
                {
                    "tasks": [
                        {"name": "Pruefung", "status": "COMPLETED", "installer": {"label": "Antragsprüfung"}},
                        {"name": "NVP", "status": "PENDING", "installer": {"label": "Netzverträglichkeitsprüfung"}},
                    ]
                }
            ],
        }
    ]
}


def test_flatten_requests_merges_status_from_includes():
    items = flatten_requests(_LIST_REQUESTS_RESPONSE)

    assert [item["opportunity_number"] for item in items] == ["ESTW-1234", "ESTW-1235"]
    assert items[0]["status"] == "STARTED"
    assert items[1]["status"] is None


def test_flatten_requests_picks_anschlussnehmer_excluding_own_contact():
    items = flatten_requests(_LIST_REQUESTS_RESPONSE, own_contact_id="installer-id")

    assert items[0]["anschlussnehmer"] == "Max Mustermann"
    assert items[1]["anschlussnehmer"] == "-"  # no customer relation at all


def test_flatten_requests_falls_back_to_second_entry_without_own_contact_id():
    items = flatten_requests(_LIST_REQUESTS_RESPONSE)

    assert items[0]["anschlussnehmer"] == "Max Mustermann"


def test_flatten_requests_computes_progress_from_workflows():
    items = flatten_requests(_LIST_REQUESTS_RESPONSE, workflows=_WORKFLOWS_RESPONSE)

    assert items[0]["progress"] == (1, 2)
    assert [t["status"] for t in items[0]["tasks"]] == ["COMPLETED", "PENDING"]
    assert items[1]["progress"] is None  # no workflow entry for id-1186


def test_flatten_requests_handles_empty_response():
    assert flatten_requests({}) == []


def test_render_requests_empty():
    assert render_requests([]) == "(leer)"


def test_render_requests_short_is_one_line_per_item():
    items = flatten_requests(_LIST_REQUESTS_RESPONSE, workflows=_WORKFLOWS_RESPONSE, own_contact_id="installer-id")

    output = render_requests(items, short=True)

    lines = output.splitlines()
    assert len(lines) == 2
    assert lines[0] == "STARTED | 10.08.2026 | ESTW-1234 | Max Mustermann | Erlangen, Musterweg 1 | 1/2 erledigt"
    assert lines[1] == "- | 30.07.2026 | ESTW-1235 | - | Erlangen, Musterstraße 1 | -"


def test_render_requests_default_includes_task_checklist_but_not_id():
    items = flatten_requests(_LIST_REQUESTS_RESPONSE, workflows=_WORKFLOWS_RESPONSE, own_contact_id="installer-id")

    output = render_requests(items)

    assert "_id" not in output
    assert "_schema" not in output
    assert "customer:" not in output
    assert "[x] Antragsprüfung" in output
    assert "[ ] Netzverträglichkeitsprüfung" in output
    assert "\n\n" in output  # blank line between requests, unlike short mode
