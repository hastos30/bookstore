from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from orders.models import CartItem
from orders.services import add_book_to_cart
from tests.factories import BookFactory, UserFactory

pytestmark = pytest.mark.django_db

CART_URL = reverse("api:cart-list")
CLEAR_URL = reverse("api:cart-clear")
ITEMS_URL = reverse("api:cart-item-list")


def item_url(item):
    return reverse("api:cart-item-detail", args=[item.pk])


@pytest.fixture
def item(user):
    book = BookFactory(price=Decimal("100.00"), stock=5)
    return add_book_to_cart(user=user, book=book, quantity=2)[0]


def test_cart_requires_login(api_client):
    response = api_client.get(CART_URL)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_new_user_has_empty_cart(user_client):
    response = user_client.get(CART_URL)

    assert response.data == {
        "items": [],
        "total_quantity": 0,
        "total_price": "0.00",
    }


def test_cart_shows_nested_items_and_totals(user_client, user, item):
    add_book_to_cart(
        user=user, book=BookFactory(price=Decimal("19.90")), quantity=1
    )

    response = user_client.get(CART_URL)

    assert response.data["items"][0]["book"]["title"] == item.book.title
    assert response.data["items"][0]["cost"] == "200.00"
    assert response.data["total_quantity"] == 3
    assert response.data["total_price"] == "219.90"


def test_add_new_book_returns_201(user_client):
    book = BookFactory()

    response = user_client.post(ITEMS_URL, {"book_id": book.pk, "quantity": 2})

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["quantity"] == 2


def test_adding_same_book_increases_quantity(user_client, item):
    response = user_client.post(
        ITEMS_URL, {"book_id": item.book_id, "quantity": 3}
    )

    assert response.status_code == status.HTTP_200_OK
    assert CartItem.objects.get().quantity == 5


def test_cannot_add_more_than_in_stock(user_client, item):
    response = user_client.post(
        ITEMS_URL, {"book_id": item.book_id, "quantity": 4}
    )

    item.refresh_from_db()
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert item.quantity == 2


@pytest.mark.parametrize("quantity", [0, -1, 1001, "many"])
def test_invalid_quantity_is_rejected(user_client, quantity):
    book = BookFactory(stock=5000)

    response = user_client.post(
        ITEMS_URL, {"book_id": book.pk, "quantity": quantity}
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not CartItem.objects.exists()


def test_update_replaces_quantity(user_client, item):
    response = user_client.patch(item_url(item), {"quantity": 5})

    item.refresh_from_db()
    assert response.status_code == status.HTTP_200_OK
    assert item.quantity == 5


def test_update_over_stock_is_rejected(user_client, item):
    response = user_client.patch(item_url(item), {"quantity": 6})

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_remove_item(user_client, item):
    response = user_client.delete(item_url(item))

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not CartItem.objects.exists()


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_other_user_cannot_touch_item(make_client, item, method):
    client = make_client(UserFactory())

    response = getattr(client, method)(item_url(item), {"quantity": 1})

    item.refresh_from_db()
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert item.quantity == 2


def test_clear_empties_only_own_cart(user_client, item):
    other_item, _ = add_book_to_cart(
        user=UserFactory(), book=item.book, quantity=1
    )

    response = user_client.delete(CLEAR_URL)

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert CartItem.objects.get() == other_item
