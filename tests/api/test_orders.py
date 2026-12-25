from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from orders.models import CartItem, Order
from orders.services import add_book_to_cart
from tests.factories import (
    BookFactory,
    OrderFactory,
    OrderItemFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db

LIST_URL = reverse("api:order-list")


def detail_url(order):
    return reverse("api:order-detail", args=[order.pk])


def cancel_url(order):
    return reverse("api:order-cancel", args=[order.pk])


@pytest.fixture
def book_in_cart(user):
    book = BookFactory(price=Decimal("100.00"), stock=5)
    add_book_to_cart(user=user, book=book, quantity=2)
    return book


# Creating


def test_guest_cannot_create_order(api_client):
    response = api_client.post(LIST_URL)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_order_is_created_from_cart(user_client, user, book_in_cart):
    response = user_client.post(LIST_URL)

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["user"] == user.username
    assert response.data["email"] == user.email
    assert response.data["status"] == Order.Status.PENDING
    assert response.data["total_amount"] == "200.00"
    assert response.data["items"][0]["book_title"] == book_in_cart.title
    assert not CartItem.objects.exists()


def test_order_uses_email_from_request(user_client, book_in_cart):
    response = user_client.post(LIST_URL, {"email": "gift@example.com"})

    assert response.data["email"] == "gift@example.com"


def test_email_is_required_if_account_has_none(make_client):
    client = make_client(UserFactory(email=""))

    response = client.post(LIST_URL)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "email" in response.data


def test_client_cannot_set_price_or_status(user_client, book_in_cart):
    user_client.post(LIST_URL, {"status": "paid", "total_amount": "0.01"})

    order = Order.objects.get()
    assert order.status == Order.Status.PENDING
    assert order.total_amount == Decimal("200.00")


def test_empty_cart_cannot_be_ordered(user_client):
    response = user_client.post(LIST_URL)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not Order.objects.exists()


def test_failed_order_keeps_cart(user_client, book_in_cart):
    book_in_cart.stock = 1
    book_in_cart.save()

    response = user_client.post(LIST_URL)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not Order.objects.exists()
    assert CartItem.objects.get().quantity == 2


# Reading


def test_customer_sees_only_own_orders(user_client, user):
    own_order = OrderFactory(user=user)
    OrderFactory()

    response = user_client.get(LIST_URL)

    assert [order["id"] for order in response.data["results"]] == [own_order.pk]


def test_order_of_another_customer_returns_404(user_client):
    response = user_client.get(detail_url(OrderFactory()))

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_staff_sees_all_orders(staff_client):
    OrderFactory.create_batch(2)

    response = staff_client.get(LIST_URL)

    assert response.data["count"] == 2


def test_list_uses_constant_number_of_queries(
    user_client, user, django_assert_num_queries
):
    for order in OrderFactory.create_batch(3, user=user):
        OrderItemFactory(order=order)

    # Count, orders with users, items.
    with django_assert_num_queries(3):
        user_client.get(LIST_URL)


def test_orders_can_be_filtered_by_status(user_client, user):
    OrderFactory(user=user)
    paid = OrderFactory(user=user, status=Order.Status.PAID)

    response = user_client.get(LIST_URL, {"status": "paid"})

    assert [order["id"] for order in response.data["results"]] == [paid.pk]


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_order_cannot_be_edited_or_deleted(user_client, user, method):
    order = OrderFactory(user=user)

    response = getattr(user_client, method)(detail_url(order), {})

    assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED


# Canceling


def test_owner_can_cancel_pending_order(user_client, user):
    order = OrderFactory(user=user)

    response = user_client.post(cancel_url(order))

    order.refresh_from_db()
    assert response.status_code == status.HTTP_200_OK
    assert order.status == Order.Status.CANCELED


def test_staff_can_read_but_not_cancel_order_of_customer(staff_client):
    order = OrderFactory()

    assert staff_client.get(detail_url(order)).status_code == status.HTTP_200_OK

    response = staff_client.post(cancel_url(order))

    order.refresh_from_db()
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert order.status == Order.Status.PENDING


@pytest.mark.parametrize(
    "fields",
    [{"status": Order.Status.PAID}, {"stripe_session_id": "cs_test_1"}],
    ids=["already-paid", "payment-started"],
)
def test_order_with_payment_cannot_be_canceled(user_client, user, fields):
    order = OrderFactory(user=user, **fields)

    response = user_client.post(cancel_url(order))

    order.refresh_from_db()
    assert response.status_code == status.HTTP_409_CONFLICT
    assert order.status != Order.Status.CANCELED
