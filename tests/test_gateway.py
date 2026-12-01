import httpx
import pytest
from fastapi.testclient import TestClient

from gateway import main as gateway


@pytest.fixture
def client():
    return TestClient(gateway.app)


def test_swagger_ui_has_service_selector(client):
    response = client.get("/docs")

    assert response.status_code == 200
    assert 'id="service-select"' in response.text
    assert "Auth &amp; Membership" in response.text
    assert 'value="catalogue"' in response.text
    assert 'value="circulation"' in response.text
    assert 'value="fine_management"' in response.text
    assert 'value="reporting"' in response.text
    assert 'value="gateway_health"' in response.text
    assert 'id="service-select"' in response.text
    assert 'showServiceDocs(serviceSelect.value);' in response.text
    assert "SwaggerUIBundle" in response.text
    assert "persistAuthorization: true" in response.text
    assert "serviceSelect.addEventListener" in response.text


def test_gateway_health_openapi_spec_documents_all_service_statuses(client):
    response = client.get("/service-openapi/gateway_health.json")

    assert response.status_code == 200
    specification = response.json()
    health_operation = specification["paths"]["/health"]["get"]
    assert health_operation["responses"]["200"]["description"]
    assert specification["paths"].keys() == {"/health"}


def test_service_openapi_proxy_hides_internal_routes(client, monkeypatch):
    class FakeAsyncClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def get(self, url):
            assert url.endswith("/openapi.json")
            return httpx.Response(
                200,
                request=httpx.Request("GET", url),
                json={"paths": {
                    "/books": {"get": {}},
                    "/internal/copies/example": {"get": {}},
                }},
            )

    monkeypatch.setattr(gateway.httpx, "AsyncClient", FakeAsyncClient)

    response = client.get("/service-openapi/catalogue.json")

    assert response.status_code == 200
    assert response.json()["paths"] == {"/books": {"get": {}}}


def test_service_openapi_rejects_unknown_service(client):
    response = client.get("/service-openapi/unknown.json")

    assert response.status_code == 404


def test_gateway_forwards_path_query_body_and_auth_header(client, monkeypatch):
    seen = {}

    class FakeAsyncClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def request(self, method, url, params, content, headers):
            seen.update(method=method, url=url, params=params, content=content, headers=headers)
            return httpx.Response(201, json={"created": True})

    monkeypatch.setattr(gateway.httpx, "AsyncClient", FakeAsyncClient)

    response = client.post(
        "/books/book-id/copies?quantity=2",
        headers={"Authorization": "Bearer example-token"},
        json={"quantity": 2},
    )

    assert response.status_code == 201
    assert seen["url"].endswith("/books/book-id/copies")
    assert seen["params"] == "quantity=2"
    assert seen["headers"]["authorization"] == "Bearer example-token"
    assert b'"quantity":2' in seen["content"]


def test_gateway_does_not_expose_internal_routes(client):
    response = client.get("/loans/internal/reports/most-borrowed")

    assert response.status_code == 404


def test_gateway_returns_service_unavailable_when_upstream_fails(client, monkeypatch):
    class BrokenAsyncClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def request(self, *args, **kwargs):
            raise httpx.ConnectError("unavailable")

    monkeypatch.setattr(gateway.httpx, "AsyncClient", BrokenAsyncClient)

    response = client.get("/books")

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "service_unavailable"


def test_gateway_health_reports_all_service_states(client, monkeypatch):
    class HealthyAsyncClient:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc_value, traceback):
            return False

        async def get(self, url):
            return httpx.Response(200, json={"database": "ok"})

    monkeypatch.setattr(gateway.httpx, "AsyncClient", HealthyAsyncClient)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert set(response.json()["services"]) == {
        "auth_membership",
        "catalogue",
        "circulation",
        "fine_management",
        "reporting",
    }
