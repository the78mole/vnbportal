import httpx
import pytest
import respx

from vnbportal.operators.estw.client import DEFAULT_BASE_URL, EstwClient
from vnbportal.operators.estw.exceptions import ApiError, AuthenticationError
from vnbportal.operators.estw.tokens import TokenSet, TokenStore


def _tokens(*, expired: bool = False) -> TokenSet:
    expires_at = 0.0 if expired else None
    return TokenSet(access_token="valid-id-token", expires_at=expires_at)


@respx.mock
def test_list_requests_sends_bearer_header_and_expected_body():
    route = respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:search").mock(
        return_value=httpx.Response(200, json={"groups": []})
    )
    client = EstwClient(_tokens())

    result = client.list_requests()

    assert result == {"groups": []}
    request = route.calls.last.request
    assert request.headers["authorization"] == "Bearer valid-id-token"
    import json

    body = json.loads(request.content)
    assert body["slug"] == [{"slug": "opportunity"}]
    assert body["from"] == 0
    assert body["size"] == 50


@respx.mock
def test_list_documents_sends_expected_filters():
    route = respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:search").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    client = EstwClient(_tokens())

    client.list_documents()

    import json

    body = json.loads(route.calls.last.request.content)
    assert body["slug"] == "file"
    assert body["filters"] == [{"terms": {"type.keyword": ["document"]}}]


def test_resolve_request_id_passes_through_a_uuid():
    client = EstwClient(_tokens())

    resolved = client.resolve_request_id("3f2a7c1e-0b4d-4e8a-9c6f-123456789abc")

    assert resolved == "3f2a7c1e-0b4d-4e8a-9c6f-123456789abc"


@respx.mock
def test_resolve_request_id_looks_up_opportunity_number():
    route = respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:search").mock(
        return_value=httpx.Response(200, json={"results": [{"_id": "3f2a7c1e-0b4d-4e8a-9c6f-123456789abc"}]})
    )
    client = EstwClient(_tokens())

    resolved = client.resolve_request_id("ESTW-1234")

    assert resolved == "3f2a7c1e-0b4d-4e8a-9c6f-123456789abc"
    import json

    body = json.loads(route.calls.last.request.content)
    assert body["filters"] == [{"term": {"opportunity_number.keyword": "ESTW-1234"}}]


@respx.mock
def test_resolve_request_id_raises_when_not_found():
    respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:search").mock(
        return_value=httpx.Response(200, json={"results": []})
    )
    client = EstwClient(_tokens())

    with pytest.raises(ApiError):
        client.resolve_request_id("ESTW-9999")


@respx.mock
def test_get_request_builds_expected_path():
    respx.get(f"{DEFAULT_BASE_URL}/v2/portal/opportunities/42").mock(
        return_value=httpx.Response(200, json={"entity": {"_id": "42"}})
    )
    client = EstwClient(_tokens())

    assert client.get_request("42") == {"entity": {"_id": "42"}}


@respx.mock
def test_get_request_workflow_builds_expected_path():
    respx.get(f"{DEFAULT_BASE_URL}/v2/portal/entity/opportunity/42/workflows/linearized").mock(
        return_value=httpx.Response(200, json={"portal_workflows": []})
    )
    client = EstwClient(_tokens())

    assert client.get_request_workflow("42") == {"portal_workflows": []}


@respx.mock
def test_list_request_workflows_batches_entities():
    route = respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entities/workflows/linearized/batch").mock(
        return_value=httpx.Response(200, json=[])
    )
    client = EstwClient(_tokens())

    client.list_request_workflows(["a", "b"])

    import json

    body = json.loads(route.calls.last.request.content)
    assert body["entities"] == [{"id": "a", "slug": "opportunity"}, {"id": "b", "slug": "opportunity"}]


@respx.mock
def test_get_entity_generic_endpoint():
    route = respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:get").mock(return_value=httpx.Response(200, json={}))
    client = EstwClient(_tokens())

    client.get_entity("portal_user", "user-1")

    import json

    body = json.loads(route.calls.last.request.content)
    assert body == {"slug": "portal_user", "entity_id": "user-1", "hydrate": True}


@respx.mock
def test_error_response_raises_api_error():
    respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:search").mock(return_value=httpx.Response(500, text="boom"))
    client = EstwClient(_tokens())

    with pytest.raises(ApiError) as exc_info:
        client.list_requests()
    assert exc_info.value.status_code == 500


def test_expired_token_without_callback_raises():
    client = EstwClient(_tokens(expired=True))

    with pytest.raises(AuthenticationError):
        client.list_requests()


@respx.mock
def test_expired_token_renews_via_callback_before_request():
    route = respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:search").mock(return_value=httpx.Response(200, json={}))
    fresh = TokenSet(access_token="fresh-id-token")

    client = EstwClient(_tokens(expired=True), on_token_expired=lambda _old: fresh)
    client.list_requests()

    assert route.calls.last.request.headers["authorization"] == "Bearer fresh-id-token"


@respx.mock
def test_401_triggers_retry_with_renewed_token():
    route = respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:search")
    route.side_effect = [
        httpx.Response(401, text="expired"),
        httpx.Response(200, json={"groups": []}),
    ]
    fresh = TokenSet(access_token="fresh-id-token")

    client = EstwClient(_tokens(), on_token_expired=lambda _old: fresh)
    result = client.list_requests()

    assert result == {"groups": []}
    assert client.tokens.access_token == "fresh-id-token"


@respx.mock
def test_401_without_callback_raises_api_error():
    respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:search").mock(return_value=httpx.Response(401, text="expired"))
    client = EstwClient(_tokens())

    with pytest.raises(ApiError):
        client.list_requests()


def test_from_token_store_raises_when_no_cached_tokens(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    with pytest.raises(AuthenticationError):
        EstwClient.from_token_store(store)


def test_from_token_store_loads_cached_tokens(tmp_path):
    store = TokenStore(tmp_path / "tokens.json")
    store.save(_tokens())

    client = EstwClient.from_token_store(store)

    assert client.tokens.access_token == "valid-id-token"


def test_context_manager_closes_http_client():
    with EstwClient(_tokens()) as client:
        assert client.tokens.access_token == "valid-id-token"
    assert client._http.is_closed


@respx.mock
def test_connection_error_becomes_client_error():
    from vnbportal.operators.estw.exceptions import EstwClientError

    respx.post(f"{DEFAULT_BASE_URL}/v2/portal/entity:search").mock(side_effect=httpx.ConnectError("offline"))
    with pytest.raises(EstwClientError, match="Verbindung"):
        EstwClient(_tokens()).list_requests()
