"""REST client for the ESTW Installateurportal backend.

Reverse-engineered by inspecting the portal frontend's actual XHR calls
(`customer-portal-api.sls.epilot.io/v2/portal/...`, epilot's generic
Customer Portal API). Two generic endpoints (`entity:search`,
`entity:get`) cover essentially everything the UI does, parameterised by
an epilot entity *schema* (`opportunity` for "Anträge", `file` for
"Dokumente", `portal_user` for the own profile, ...) - so this client
exposes both the generic escape hatches and a few convenience wrappers
for the schemas actually used by the "Anträge"/"Dokumente" nav items,
rather than hardcoding every possible schema.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any, Self

import httpx

from vnbportal.operators.estw._jwt import decode_jwt_payload
from vnbportal.operators.estw.exceptions import ApiError, AuthenticationError, EstwClientError
from vnbportal.operators.estw.tokens import TokenSet, TokenStore

DEFAULT_BASE_URL = "https://customer-portal-api.sls.epilot.io"
JOURNEY_CONFIG_URL = "https://journey-config.sls.epilot.io/v1/journey/configuration/{journey_id}?source=journey"
DEFAULT_DOMAIN = "installateurportal2-erlangen.ecp.epilot.io"
"""Sent as the `domain` param on endpoints that need it (e.g. `pages`) - identifies
the portal instance to the (multi-tenant) epilot backend."""

TokenRefresher = Callable[[TokenSet], TokenSet]


class EstwClient:
    """Plain-httpx client - no browser involved, see `auth.py` for login.

    The bearer token is the Cognito **id_token**, not the access_token -
    the backend reads tenant/org context (`org_id`, `portal_id`, ...) from
    its custom claims. Pass `on_token_expired` (typically re-running
    `vnbportal.operators.estw.auth.login`) so the client can transparently renew an
    expired token instead of raising.
    """

    def __init__(
        self,
        tokens: TokenSet,
        *,
        base_url: str = DEFAULT_BASE_URL,
        on_token_expired: TokenRefresher | None = None,
        token_store: TokenStore | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._tokens = tokens
        self._on_token_expired = on_token_expired
        self._token_store = token_store
        self._http = httpx.Client(
            base_url=base_url,
            timeout=timeout,
            headers={"Accept-Language": "de", "x-time-zone": "Europe/Berlin"},
        )

    @classmethod
    def from_token_store(cls, token_store: TokenStore, **kwargs: Any) -> EstwClient:
        tokens = token_store.load()
        if tokens is None:
            raise AuthenticationError(f"No cached tokens found at {token_store.path}")
        return cls(tokens, token_store=token_store, **kwargs)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    @property
    def tokens(self) -> TokenSet:
        return self._tokens

    @property
    def own_contact_id(self) -> str | None:
        """This account's own `contact` entity id (`custom:contact_entity_id` in the
        id_token) - used to tell "me, the installer" apart from the actual customer
        in a request's `customer` relation list (see `formatting.flatten_requests`).
        """
        try:
            return decode_jwt_payload(self._tokens.access_token).get("custom:contact_entity_id")
        except ValueError:
            return None

    def _renew(self) -> None:
        if self._on_token_expired is None:
            raise AuthenticationError("id_token expired/rejected and no on_token_expired callback was configured")
        self._tokens = self._on_token_expired(self._tokens)
        if self._token_store is not None:
            self._token_store.save(self._tokens)

    def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        if self._tokens.is_expired:
            self._renew()

        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {self._tokens.access_token}"
        response = self._request(method, path, headers=headers, **kwargs)

        if response.status_code == 401 and self._on_token_expired is not None:
            self._renew()
            headers["Authorization"] = f"Bearer {self._tokens.access_token}"
            response = self._request(method, path, headers=headers, **kwargs)

        if response.is_error:
            raise ApiError(response.status_code, response.text)
        return response

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise EstwClientError(f"Verbindung zum Portal fehlgeschlagen ({exc.__class__.__name__}: {exc})") from exc

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        response = self._send(method, path, **kwargs)
        if not response.content:
            return None
        return response.json()

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Any:
        return self.request("POST", path, **kwargs)

    # --- Generic entity API (every schema: opportunity, file, portal_user, ...) -----
    def search_entities(self, slug: str | list[dict[str, Any]], **body: Any) -> Any:
        """`POST /v2/portal/entity:search` - the generic listing/search endpoint the
        portal frontend uses for every entity schema. `slug` is either a plain schema
        name (`"file"`) or a list of per-schema search configs (as the frontend sends
        for `opportunity`, to add per-schema title/grouping templates) - see
        `list_requests`/`list_documents` for both shapes in use.
        """
        return self.post("/v2/portal/entity:search", json={"slug": slug, **body})

    def get_entity(self, slug: str, entity_id: str, *, hydrate: bool = True, **body: Any) -> Any:
        """`POST /v2/portal/entity:get` - the generic single-entity fetch endpoint."""
        return self.post(
            "/v2/portal/entity:get", json={"slug": slug, "entity_id": entity_id, "hydrate": hydrate, **body}
        )

    # --- Requests ("Anträge" / Netzanschluss-Vorgänge, epilot schema "opportunity") -
    def list_requests(self, *, size: int = 50, offset: int = 0, **body: Any) -> Any:
        params = {
            "group": "opportunity_number",
            "group_size": size,
            "group_sort": "desc",
            "from": offset,
            "size": size,
            "hydrate": False,
            "fields": ["_created_at", "_id", "_schema", "_title", "opportunity_number", "status", "customer"],
            "include": ["active_workflow"],
            **body,
        }
        return self.search_entities([{"slug": "opportunity"}], **params)

    def resolve_request_id(self, opportunity_number_or_id: str) -> str:
        """Accept either the entity UUID or the human-readable `opportunity_number`
        shown in the web UI (e.g. `ESTW-1234`, the "Vorgangsnummer") and return the
        UUID `get_request`/`get_request_workflow` need - those endpoints only accept
        the UUID (confirmed: `opportunity_number` there 400s with a "must match
        format uuid" error), so this resolves it via a one-off search first.
        """
        try:
            uuid.UUID(opportunity_number_or_id)
        except ValueError:
            pass
        else:
            return opportunity_number_or_id

        result = self.search_entities(
            [{"slug": "opportunity"}],
            filters=[{"term": {"opportunity_number.keyword": opportunity_number_or_id}}],
            hydrate=False,
            fields=["_id"],
            size=1,
            **{"from": 0},
        )
        hits = result.get("results", [])
        if not hits:
            raise ApiError(404, f"Kein Antrag mit Vorgangsnummer '{opportunity_number_or_id}' gefunden")
        return hits[0]["_id"]

    def get_request(self, opportunity_id: str) -> Any:
        """Full entity data (incl. `journey_data`, `customer` relation) for one request.

        `opportunity_id` must be the UUID - pass through `resolve_request_id` first
        if you only have the `opportunity_number` ("ESTW-1234").
        """
        return self.get(f"/v2/portal/opportunities/{opportunity_id}")

    def get_request_workflow(self, opportunity_id: str) -> Any:
        """The process/workflow steps ("Wir prüfen Ihren Antrag.", ...) for one request.

        `opportunity_id` must be the UUID - see `get_request`.
        """
        return self.get(f"/v2/portal/entity/opportunity/{opportunity_id}/workflows/linearized")

    def list_request_workflows(self, opportunity_ids: list[str]) -> Any:
        """Batch variant of `get_request_workflow`, for the "Meine aktuellen Anträge" list view."""
        return self.post(
            "/v2/portal/entities/workflows/linearized/batch",
            json={"entities": [{"id": oid, "slug": "opportunity"} for oid in opportunity_ids]},
        )

    # --- Documents (epilot schema "file") -------------------------------------------
    def list_documents(self, *, size: int = 25, offset: int = 0, **body: Any) -> Any:
        """Own documents (uploaded and grid-operator-provided), incl. a pre-signed,
        time-limited (~15 min) S3 download URL per file - download it directly
        with e.g. `httpx.get(url)`, no separate download endpoint needed.
        """
        params = {
            "group_size": size,
            "sort": "file_date:desc",
            "from": offset,
            "size": size,
            "hydrate": False,
            "filters": [{"terms": {"type.keyword": ["document"]}}],
            "filters_context": [{"contact": True}],
            **body,
        }
        return self.search_entities("file", **params)

    # --- Journeys (Formulare der Portal-Prozesse) ---------------------------------------
    def get_journey_config(self, journey_id: str) -> Any:
        """Konfiguration einer Journey (Schritte, Felder, Regeln) vom journey-config-Dienst.

        Gleicher Bearer (Cognito-id_token) wie für die Portal-API, nur anderer Host.
        """
        return self.get(JOURNEY_CONFIG_URL.format(journey_id=journey_id))
