"""Unit tests for the custom User model (accounts.User)."""

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils.translation import override

from accounts.models import User
from tests.factories import UserFactory


pytestmark = pytest.mark.django_db


# Generated with AI, reviewed and modified
def test_project_uses_custom_user_model():
    assert get_user_model() is User


# Generated with AI, reviewed and modified
def test_user_string_is_username():
    user = UserFactory(username="viktor")

    assert str(user) == "viktor"


# Generated with AI, reviewed and modified
def test_create_user_hashes_password_and_is_not_staff():
    user = User.objects.create_user(
        username="customer",
        email="customer@example.com",
        password="StrongTestPassword123!",
    )

    assert user.password != "StrongTestPassword123!"
    assert user.check_password("StrongTestPassword123!")
    assert user.is_active
    assert not user.is_staff
    assert not user.is_superuser


# Generated with AI, reviewed and modified
def test_create_superuser_gets_admin_flags():
    admin = User.objects.create_superuser(
        username="admin",
        email="admin@example.com",
        password="StrongTestPassword123!",
    )

    assert admin.is_staff
    assert admin.is_superuser


# Generated with AI, reviewed and modified
def test_username_must_be_unique():
    UserFactory(username="duplicate")

    with pytest.raises(IntegrityError), transaction.atomic():
        UserFactory(username="duplicate")


# Generated with AI, reviewed and modified
def test_user_has_ukrainian_verbose_names():
    with override("uk"):
        assert str(User._meta.verbose_name) == "Користувач"
        assert str(User._meta.verbose_name_plural) == "Користувачі"
