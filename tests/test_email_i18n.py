from decimal import Decimal
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils.translation import gettext, override

from orders.emails import send_order_created_email
from orders.models import Order, OrderItem
from tests.factories import BookFactory, UserFactory


pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("language", "greeting"),
    [
        ("uk", "Вітаємо!"),
        ("en", "Welcome!"),
    ],
)
def test_order_email_uses_selected_language(
    language,
    greeting,
):
    user = UserFactory()
    book = BookFactory(
        title="Python Guide",
        price=Decimal("25.00"),
    )

    order = Order.objects.create(
        user=user,
        email="customer@example.com",
        total_amount=Decimal("50.00"),
    )

    OrderItem.objects.create(
        order=order,
        book=book,
        book_title=book.title,
        price=book.price,
        quantity=2,
    )

    with override(language):
        expected_subject = gettext(
            "BookStore — замовлення №%(number)s"
        ) % {"number": order.pk}

        expected_total = gettext(
            "Загальна сума: %(total)s грн"
        ) % {"total": order.total_amount}

        expected_order_text = gettext(
            "Замовлення №%(number)s — %(status)s"
        ) % {
            "number": order.pk,
            "status": order.get_status_display(),
        }

        with patch("orders.emails.send_mail") as mocked:
            send_order_created_email(order.pk)

        assert str(order) == expected_order_text

    mocked.assert_called_once()

    kwargs = mocked.call_args.kwargs

    assert kwargs["recipient_list"] == [
        "customer@example.com"
    ]
    assert kwargs["subject"] == expected_subject

    message = kwargs["message"]

    assert greeting in message
    assert expected_total in message
    assert "Python Guide" in message
    assert "50.00" in message

    if language == "uk":
        assert "2 × 25.00 грн" in message
    else:
        assert "2 × 25.00 UAH" in message

    if language == "en":
        assert "Вітаємо!" not in message
        assert "Склад замовлення:" not in message


def test_checkout_email_keeps_request_language(
    client,
    django_capture_on_commit_callbacks,
):
    user = UserFactory()
    book = BookFactory(
        stock=5,
        price=Decimal("12.50"),
    )

    client.force_login(user)

    add_response = client.post(
        reverse("orders:cart_add", args=[book.pk]),
        {"quantity": 2},
        HTTP_ACCEPT_LANGUAGE="en",
    )

    assert add_response.status_code == 302

    with patch("orders.emails.send_mail") as mocked:
        with django_capture_on_commit_callbacks(
            execute=True
        ):
            response = client.post(
                reverse("orders:order_create"),
                {"email": "english@example.com"},
                HTTP_ACCEPT_LANGUAGE="en",
            )

    assert response.status_code == 302

    order = Order.objects.get(user=user)

    assert order.total_amount == Decimal("25.00")
    assert order.email == "english@example.com"

    mocked.assert_called_once()

    kwargs = mocked.call_args.kwargs

    assert kwargs["recipient_list"] == [
        "english@example.com"
    ]
    assert "Welcome!" in kwargs["message"]
    assert "Вітаємо!" not in kwargs["message"]
