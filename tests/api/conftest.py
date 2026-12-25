import pytest
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from tests.factories import UserFactory


@pytest.fixture(autouse=True)
def clear_throttle_history():
    """Throttling counts requests in the cache, so tests must not share it."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return UserFactory()


@pytest.fixture
def make_client():
    """Return a function that creates a client logged in as the given user."""

    def _make_client(user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    return _make_client


@pytest.fixture
def user_client(make_client, user):
    return make_client(user)


@pytest.fixture
def staff_client(make_client, db):
    return make_client(UserFactory(is_staff=True))


@pytest.fixture
def groups(db):
    """Create the same groups and permissions as on the real site."""
    call_command("setup_groups", verbosity=0)


@pytest.fixture
def manager_client(make_client, groups):
    manager = UserFactory()
    manager.groups.add(Group.objects.get(name="Managers"))
    return make_client(manager)


@pytest.fixture
def administrator_client(make_client, groups):
    administrator = UserFactory()
    administrator.groups.add(Group.objects.get(name="Administrators"))
    return make_client(administrator)
