"""Unit tests for the Order and OrderItem models."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.utils import timezone
from django.utils.translation import override

from orders.models import Order, OrderItem
from tests.factories import BookFactory, OrderFactory, OrderItemFactory, UserFactory


pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Order
# ---------------------------------------------------------------------------


# Generated with AI, reviewed and modified
def test_new_order_has_safe_defaults():
    order = OrderFactory()

    assert order.status == Order.Status.PENDING
    assert order.total_amount == Decimal("0.00")
    assert order.paid_at is None
    assert order.stripe_session_id is None
    assert order.created_at is not None


# Generated with AI, reviewed and modified
def test_order_string_shows_number_and_status_in_ukrainian():
    order = OrderFactory()

    with override("uk"):
        assert str(order) == f"Замовлення №{order.pk} — Очікує оплати"


# Generated with AI, reviewed and modified
def test_order_string_is_translated_to_english():
    order = OrderFactory(status=Order.Status.PAID)

    with override("en"):
        text = str(order)

    assert text.startswith(f"Order #{order.pk} — ")


# Generated with AI, reviewed and modified
def test_orders_are_sorted_newest_first():
    older = OrderFactory()
    newer = OrderFactory()

    Order.objects.filter(pk=older.pk).update(
        created_at=timezone.now() - timedelta(days=1)
    )

    assert list(Order.objects.all()) == [newer, older]


# Generated with AI, reviewed and modified
def test_get_total_from_items_sums_all_items():
    order = OrderFactory()
    OrderItemFactory(order=order, price=Decimal("100.00"), quantity=2)
    OrderItemFactory(order=order, price=Decimal("49.90"), quantity=1)

    assert order.get_total_from_items() == Decimal("249.90")


# Generated with AI, reviewed and modified
def test_get_total_from_items_of_empty_order_is_zero_decimal():
    order = OrderFactory()

    total = order.get_total_from_items()

    assert total == Decimal("0.00")
    assert isinstance(total, Decimal)


# Generated with AI, reviewed and modified
def test_mark_as_paid_sets_status_and_payment_time():
    order = OrderFactory()

    order.mark_as_paid()
    order.refresh_from_db()

    assert order.status == Order.Status.PAID
    assert order.paid_at is not None


# Generated with AI, reviewed and modified
def test_mark_as_paid_twice_keeps_first_payment_time():
    order = OrderFactory()
    order.mark_as_paid()
    first_paid_at = order.paid_at

    order.mark_as_paid()
    order.refresh_from_db()

    assert order.paid_at == first_paid_at


# Generated with AI, reviewed and modified
def test_mark_as_paid_moves_review_order_to_paid():
    order = OrderFactory(status=Order.Status.REVIEW)

    order.mark_as_paid()

    assert order.status == Order.Status.PAID


# Generated with AI, reviewed and modified
def test_unknown_status_is_rejected_by_validation():
    order = OrderFactory.build(user=UserFactory(), status="shipped")

    with pytest.raises(ValidationError) as error:
        order.full_clean()

    assert "status" in error.value.message_dict


# Generated with AI, reviewed and modified
def test_stripe_session_id_must_be_unique():
    OrderFactory(stripe_session_id="cs_test_same")

    with pytest.raises(IntegrityError), transaction.atomic():
        OrderFactory(stripe_session_id="cs_test_same")


# Generated with AI, reviewed and modified
def test_many_orders_can_exist_without_stripe_session():
    OrderFactory(stripe_session_id=None)
    OrderFactory(stripe_session_id=None)

    assert Order.objects.filter(stripe_session_id__isnull=True).count() == 2


# Generated with AI, reviewed and modified
def test_user_with_orders_cannot_be_deleted():
    order = OrderFactory()

    with pytest.raises(ProtectedError):
        order.user.delete()


# ---------------------------------------------------------------------------
# OrderItem
# ---------------------------------------------------------------------------


# Generated with AI, reviewed and modified
def test_order_item_cost_is_price_times_quantity():
    item = OrderItemFactory(price=Decimal("125.50"), quantity=3)

    assert item.get_cost() == Decimal("376.50")


# Generated with AI, reviewed and modified
def test_order_item_string_shows_title_and_quantity():
    item = OrderItemFactory(book_title="Kobzar", quantity=2)

    assert str(item) == "Kobzar × 2"


# Generated with AI, reviewed and modified
@pytest.mark.parametrize("quantity", [0, -5])
def test_order_item_quantity_must_be_positive(quantity):
    # PositiveIntegerField still allows 0; the CheckConstraint
    # "order_item_quantity_positive" is what rejects it.
    with pytest.raises(IntegrityError), transaction.atomic():
        OrderItemFactory(quantity=quantity)


# Generated with AI, reviewed and modified
def test_order_item_keeps_title_and_price_after_book_changes():
    book = BookFactory(title="Old title", price=Decimal("100.00"))
    item = OrderItemFactory(book=book)

    book.title = "New title"
    book.price = Decimal("150.00")
    book.save()
    item.refresh_from_db()

    assert item.book_title == "Old title"
    assert item.price == Decimal("100.00")


# Generated with AI, reviewed and modified
def test_deleting_order_deletes_its_items():
    item = OrderItemFactory()

    item.order.delete()

    assert not OrderItem.objects.filter(pk=item.pk).exists()


# Generated with AI, reviewed and modified
def test_book_that_was_ordered_cannot_be_deleted():
    item = OrderItemFactory()

    with pytest.raises(ProtectedError):
        item.book.delete()


# Generated with AI, reviewed and modified
def test_order_items_are_available_through_related_name():
    order = OrderFactory()
    first = OrderItemFactory(order=order)
    second = OrderItemFactory(order=order)

    assert set(order.items.all()) == {first, second}
