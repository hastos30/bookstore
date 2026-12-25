import pytest
from django.urls import reverse
from rest_framework import status

pytestmark = pytest.mark.django_db

ALLOWED_ORIGIN = "http://frontend.example"


@pytest.fixture(autouse=True)
def cors_settings(settings):
    settings.CORS_ALLOWED_ORIGINS = [ALLOWED_ORIGIN]


def test_docs_page_is_public(api_client):
    response = api_client.get("/api/docs/")

    assert response.status_code == status.HTTP_200_OK
    assert "swagger" in response.content.decode().lower()


def test_schema_describes_all_resources(api_client):
    response = api_client.get(reverse("api:schema"))

    assert response.status_code == status.HTTP_200_OK
    assert {
        "/api/books/",
        "/api/categories/",
        "/api/orders/",
        "/api/cart/",
        "/api/token/",
    } <= set(response.data["paths"])


def test_cors_allows_configured_origin(api_client):
    response = api_client.get(
        reverse("api:book-list"), HTTP_ORIGIN=ALLOWED_ORIGIN
    )

    assert response.headers["Access-Control-Allow-Origin"] == ALLOWED_ORIGIN


def test_cors_preflight_allows_authorization_header(api_client):
    response = api_client.options(
        reverse("api:cart-list"),
        HTTP_ORIGIN=ALLOWED_ORIGIN,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization",
    )

    assert response.status_code == status.HTTP_200_OK
    assert "authorization" in response.headers["Access-Control-Allow-Headers"]


def test_cors_ignores_unknown_origin(api_client):
    response = api_client.get(
        reverse("api:book-list"), HTTP_ORIGIN="http://evil.example"
    )

    assert "Access-Control-Allow-Origin" not in response.headers


def test_cors_is_disabled_outside_the_api(api_client):
    response = api_client.get(
        reverse("catalog:book_list"), HTTP_ORIGIN=ALLOWED_ORIGIN
    )

    assert "Access-Control-Allow-Origin" not in response.headers
