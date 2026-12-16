from decimal import Decimal

import pytest

from orders.models import Order
from orders.services import OrderCreationError, create_order_from_cart
from tests.factories import BookFactory, UserFactory


pytestmark = pytest.mark.django_db


# Generated with AI (code review follow-up, see AI_REVIEW.md)
def test_service_creates_order_with_items():
    user = UserFactory()
    book = BookFactory(price=Decimal("100.00"), stock=5)

    order = create_order_from_cart(
        user=user,
        email="buyer@example.com",
        cart_data={str(book.pk): 3},
    )

    assert order.total_amount == Decimal("300.00")
    assert order.items.get().quantity == 3


# Generated with AI (code review follow-up, see AI_REVIEW.md)
@pytest.mark.parametrize(
    "cart_data",
    [
        {},
        {"not-a-number": 1},
        {"999999": 1},
    ],
    ids=["empty", "corrupted-id", "deleted-book"],
)
def test_service_rejects_invalid_cart(cart_data):
    with pytest.raises(OrderCreationError):
        create_order_from_cart(
            user=UserFactory(),
            email="buyer@example.com",
            cart_data=cart_data,
        )

    assert Order.objects.count() == 0


# Generated with AI (code review follow-up, see AI_REVIEW.md)
@pytest.mark.parametrize("quantity", [0, -1, 1001, True, "2"])
def test_service_rejects_invalid_quantity(quantity):
    book = BookFactory(stock=5000)

    with pytest.raises(OrderCreationError):
        create_order_from_cart(
            user=UserFactory(),
            email="buyer@example.com",
            cart_data={str(book.pk): quantity},
        )

    assert Order.objects.count() == 0
