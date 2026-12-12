import pytest
from django.contrib.auth import authenticate
from django.contrib.auth.hashers import check_password

from tests.factories import UserFactory


@pytest.mark.django_db
def test_user_factory_creates_valid_hashed_password():
    user = UserFactory()

    assert user.password != "TestPassword123!"
    assert user.password.startswith(
        ("pbkdf2_", "argon2", "bcrypt", "scrypt")
    )
    assert check_password(
        "TestPassword123!",
        user.password,
    )


@pytest.mark.django_db
def test_user_factory_supports_authentication():
    user = UserFactory()

    authenticated = authenticate(
        username=user.username,
        password="TestPassword123!",
    )

    assert authenticated is not None
    assert authenticated.pk == user.pk
