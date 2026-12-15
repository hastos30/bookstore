from decimal import Decimal
from unittest.mock import patch

import pytest
from django.urls import reverse

from orders.models import Order
from tests.factories import BookFactory, UserFactory


pytestmark = pytest.mark.django_db


def test_user_can_browse_catalog_and_open_book(client):
    book = BookFactory(title="Django Handbook")

    catalog = client.get(reverse("catalog:book_list"))
    detail = client.get(
        reverse("catalog:book_detail", args=[book.pk])
    )

    assert catalog.status_code == 200
    assert detail.status_code == 200
    assert b"Django Handbook" in detail.content


def test_user_can_add_book_to_cart(client):
    book = BookFactory(stock=10)

    response = client.post(
        reverse("orders:cart_add", args=[book.pk]),
        {"quantity": 2},
    )

    assert response.status_code == 302
    assert client.session["cart"][str(book.pk)] == 2

    cart_page = client.get(
        reverse("orders:cart_detail")
    )
    assert cart_page.status_code == 200


def test_user_can_increase_cart_quantity(client):
    book = BookFactory(stock=10)
    url = reverse("orders:cart_add", args=[book.pk])

    client.post(url, {"quantity": 2})
    client.post(url, {"quantity": 3})

    assert client.session["cart"][str(book.pk)] == 5


def test_user_cannot_exceed_available_stock(client):
    book = BookFactory(stock=2)
    url = reverse("orders:cart_add", args=[book.pk])

    client.post(url, {"quantity": 2})
    response = client.post(url, {"quantity": 1})

    assert response.status_code == 302
    assert client.session["cart"][str(book.pk)] == 2


def test_checkout_requires_authentication(client):
    book = BookFactory()
    client.post(
        reverse("orders:cart_add", args=[book.pk]),
        {"quantity": 1},
    )

    response = client.get(
        reverse("orders:order_create")
    )

    assert response.status_code == 302
    assert "login" in response.url


def test_user_can_create_order_and_trigger_email(
    client,
    django_capture_on_commit_callbacks,
):
    user = UserFactory()
    book = BookFactory(
        title="Python Guide",
        stock=5,
        price=Decimal("25.00"),
    )

    client.force_login(user)

    client.post(
        reverse("orders:cart_add", args=[book.pk]),
        {"quantity": 2},
    )

    with patch(
        "orders.services.send_order_created_email"
    ) as mocked_email:
        with django_capture_on_commit_callbacks(
            execute=True
        ):
            response = client.post(
                reverse("orders:order_create"),
                {"email": "buyer@example.com"},
            )

    assert response.status_code == 302

    order = Order.objects.get(user=user)

    assert order.email == "buyer@example.com"
    assert order.status == Order.Status.PENDING
    assert order.total_amount == Decimal("50.00")

    item = order.items.get()
    assert item.book_id == book.pk
    assert item.quantity == 2
    assert item.price == Decimal("25.00")

    assert client.session["cart"] == {}
    mocked_email.assert_called_once_with(order.pk)
