import logging
from decimal import Decimal

import stripe

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from catalog.models import Book

from .models import Order
from .money import to_minor_units

logger = logging.getLogger(__name__)


class InvalidPaymentEvent(Exception):
    """The Stripe event does not match the order; Stripe should not retry it."""


def process_paid_checkout(session):
    """Mark an order as paid and deduct stock after a successful Checkout.

    Returns one of: "unpaid", "already_processed", "review", "paid".
    Raises InvalidPaymentEvent if the event does not match the order.
    """
    # Stripe Session may be a StripeObject or a dict.
    if hasattr(session, "to_dict"):
        session = session.to_dict()

    session_id, order_id = _extract_ids(session)

    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(pk=order_id)
        except Order.DoesNotExist as error:
            raise InvalidPaymentEvent("Order does not exist") from error

        if order.stripe_session_id != session_id:
            raise InvalidPaymentEvent("Checkout Session does not match order")

        if session.get("payment_status") != "paid":
            return "unpaid"

        items = list(order.items.all())

        _validate_payment(session, order, items)

        # These statuses already represent a processed payment.
        if order.status in (
            Order.Status.PAID,
            Order.Status.REVIEW,
        ):
            return "already_processed"

        if order.status != Order.Status.PENDING:
            raise InvalidPaymentEvent("Unexpected order status")

        return _fulfill_order(order, items)


def _extract_ids(session):
    """Return (session_id, order_id) or raise InvalidPaymentEvent."""
    session_id = session.get("id")
    order_id = (session.get("metadata") or {}).get("order_id")

    if not session_id or not order_id:
        raise InvalidPaymentEvent("Missing Checkout Session ID or order ID")

    try:
        return session_id, int(order_id)
    except (TypeError, ValueError) as error:
        raise InvalidPaymentEvent("Invalid order ID") from error


def _validate_payment(session, order, items):
    """Check that Stripe charged exactly what the order says."""
    if session.get("mode") != "payment":
        raise InvalidPaymentEvent("Unexpected Checkout mode")

    if session.get("currency") != settings.STRIPE_CURRENCY:
        raise InvalidPaymentEvent("Payment currency mismatch")

    try:
        expected_amount = to_minor_units(order.total_amount)
    except ValueError as error:
        raise InvalidPaymentEvent("Payment amount mismatch") from error

    if session.get("amount_total") != expected_amount:
        raise InvalidPaymentEvent("Payment amount mismatch")

    if not items:
        raise InvalidPaymentEvent("Order has no items")

    actual_total = sum(
        (item.get_cost() for item in items),
        Decimal("0.00"),
    )

    if actual_total != order.total_amount:
        raise InvalidPaymentEvent("Order items total mismatch")


def _fulfill_order(order, items):
    """Deduct stock and mark the order paid, or send it to manual review."""
    book_ids = sorted({item.book_id for item in items})

    books = {
        book.pk: book
        for book in (
            Book.objects.select_for_update().filter(pk__in=book_ids).order_by("pk")
        )
    }

    quantities = {}

    for item in items:
        if item.quantity <= 0:
            raise InvalidPaymentEvent("Invalid order item quantity")

        quantities[item.book_id] = quantities.get(item.book_id, 0) + item.quantity

    has_stock = all(
        book_id in books and books[book_id].stock >= quantity
        for book_id, quantity in quantities.items()
    )

    if not has_stock:
        # The money is already taken, so we cannot just fail:
        # a manager has to resolve this order by hand.
        order.status = Order.Status.REVIEW
        order.paid_at = timezone.now()
        order.save(update_fields=["status", "paid_at"])

        logger.error(
            "PAID ORDER REQUIRES MANUAL REVIEW: %s",
            order.pk,
        )

        return "review"

    for book_id, quantity in quantities.items():
        book = books[book_id]
        book.stock -= quantity
        book.save(update_fields=["stock"])

    order.mark_as_paid()

    logger.info(
        "Order %s marked paid; stock updated",
        order.pk,
    )

    return "paid"


@csrf_exempt
@require_POST
def stripe_webhook(request):
    """Receive payment events from Stripe.

    Verifies the Stripe-Signature header with STRIPE_WEBHOOK_SECRET,
    so only Stripe can call this endpoint (CSRF is disabled on purpose:
    Stripe cannot send a CSRF token).

    Handles "checkout.session.completed" and
    "checkout.session.async_payment_succeeded"; other events are
    acknowledged with 200 and ignored.

    Returns:
        200: Event processed, ignored, or already processed earlier.
        400: Invalid payload, invalid signature, or the payment does
            not match the order. Stripe will not retry.
        500: Unexpected error. Stripe will retry the event later.
        503: The webhook secret is not configured.
    """
    if not settings.STRIPE_WEBHOOK_SECRET.startswith("whsec_"):
        logger.error("Stripe webhook secret is not configured")
        return HttpResponse(
            "Webhook unavailable",
            status=503,
        )

    signature = request.headers.get("Stripe-Signature")

    try:
        event = stripe.Webhook.construct_event(
            request.body,
            signature,
            settings.STRIPE_WEBHOOK_SECRET,
        )
    except ValueError:
        return HttpResponse(
            "Invalid payload",
            status=400,
        )
    except stripe.SignatureVerificationError:
        return HttpResponse(
            "Invalid signature",
            status=400,
        )

    if event["type"] not in (
        "checkout.session.completed",
        "checkout.session.async_payment_succeeded",
    ):
        return HttpResponse(status=200)

    try:
        result = process_paid_checkout(event["data"]["object"])
    except InvalidPaymentEvent:
        logger.exception(
            "Invalid Stripe payment event: %s",
            event["id"],
        )

        return HttpResponse(
            "Payment validation failed",
            status=400,
        )
    except Exception:
        logger.exception("Webhook processing failed")

        return HttpResponse(
            "Temporary processing failure",
            status=500,
        )

    logger.info(
        "Stripe event %s processed: %s",
        event["id"],
        result,
    )

    return HttpResponse(status=200)
