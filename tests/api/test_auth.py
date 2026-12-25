import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.throttling import SimpleRateThrottle

from tests.factories import UserFactory

pytestmark = pytest.mark.django_db

PASSWORD = "TestPassword123!"


def obtain_tokens(client, user, password=PASSWORD):
    return client.post(
        reverse("api:token_obtain"),
        {"username": user.username, "password": password},
    )


def test_obtain_returns_access_and_refresh_tokens(api_client, user):
    response = obtain_tokens(api_client, user)

    assert response.status_code == status.HTTP_200_OK
    assert set(response.data) == {"access", "refresh"}


def test_obtain_rejects_wrong_password(api_client, user):
    response = obtain_tokens(api_client, user, password="wrong")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_obtain_rejects_inactive_user(api_client):
    response = obtain_tokens(api_client, UserFactory(is_active=False))

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_access_token_opens_protected_endpoint(api_client, user):
    access = obtain_tokens(api_client, user).data["access"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

    response = api_client.get(reverse("api:cart-list"))

    assert response.status_code == status.HTTP_200_OK


def test_invalid_token_is_rejected(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")

    response = api_client.get(reverse("api:cart-list"))

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_refresh_returns_new_access_token(api_client, user):
    refresh = obtain_tokens(api_client, user).data["refresh"]

    response = api_client.post(reverse("api:token_refresh"), {"refresh": refresh})

    assert response.status_code == status.HTTP_200_OK
    assert "access" in response.data


def test_refresh_token_cannot_be_used_as_access_token(api_client, user):
    refresh = obtain_tokens(api_client, user).data["refresh"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh}")

    response = api_client.get(reverse("api:cart-list"))

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_verify_accepts_valid_token(api_client, user):
    access = obtain_tokens(api_client, user).data["access"]

    response = api_client.post(reverse("api:token_verify"), {"token": access})

    assert response.status_code == status.HTTP_200_OK


def test_verify_rejects_invalid_token(api_client):
    response = api_client.post(reverse("api:token_verify"), {"token": "broken"})

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_login_is_throttled_even_with_spoofed_ip(api_client, user):
    statuses = [
        api_client.post(
            reverse("api:token_obtain"),
            {"username": user.username, "password": "wrong"},
            HTTP_X_FORWARDED_FOR=f"10.0.0.{number}",
        ).status_code
        for number in range(6)
    ]

    assert statuses == [status.HTTP_401_UNAUTHORIZED] * 5 + [
        status.HTTP_429_TOO_MANY_REQUESTS
    ]


@pytest.mark.parametrize(
    ("scope", "client_fixture"), [("anon", "api_client"), ("user", "user_client")]
)
def test_requests_over_the_limit_are_throttled(
    request, monkeypatch, scope, client_fixture
):
    monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, scope, "2/min")
    client = request.getfixturevalue(client_fixture)
    url = reverse("api:book-list")

    statuses = [client.get(url).status_code for _ in range(3)]

    assert statuses == [
        status.HTTP_200_OK,
        status.HTTP_200_OK,
        status.HTTP_429_TOO_MANY_REQUESTS,
    ]
