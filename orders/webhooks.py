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

logger = logging.getLogger(__name__)


class InvalidPaymentEvent(Exception):
    pass


def process_paid_checkout(session):
    # Stripe Session may be a StripeObject or a dict.
    if hasattr(session, 'to_dict'):
        session = session.to_dict()

    session_id = session.get("id")
    order_id = session.get("metadata", {}).get("order_id")

    if not session_id or not order_id:
        raise InvalidPaymentEvent("Missing Checkout Session ID or order ID")

    try:
        order_id = int(order_id)
    except (TypeError, ValueError) as error:
        raise InvalidPaymentEvent("Invalid order ID") from error

    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(pk=order_id)
        except Order.DoesNotExist as error:
            raise InvalidPaymentEvent("Order does not exist") from error

        if order.stripe_session_id != session_id:
            raise InvalidPaymentEvent("Checkout Session does not match order")

        if session.get("payment_status") != "paid":
            return "unpaid"

        if session.get("mode") != "payment":
            raise InvalidPaymentEvent("Unexpected Checkout mode")

        if session.get("currency") != settings.STRIPE_CURRENCY:
            raise InvalidPaymentEvent("Payment currency mismatch")

        expected_amount = order.total_amount * 100

        if expected_amount != expected_amount.to_integral_value() or session.get(
            "amount_total"
        ) != int(expected_amount):
            raise InvalidPaymentEvent("Payment amount mismatch")

        items = list(order.items.all())

        if not items:
            raise InvalidPaymentEvent("Order has no items")

        actual_total = sum(
            (item.get_cost() for item in items),
            Decimal("0.00"),
        )

        if actual_total != order.total_amount:
            raise InvalidPaymentEvent("Order items total mismatch")

        # These statuses already represent a processed payment.
        if order.status in (
            Order.Status.PAID,
            Order.Status.REVIEW,
        ):
            return "already_processed"

        if order.status != Order.Status.PENDING:
            raise InvalidPaymentEvent("Unexpected order status")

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
    except stripe.error.SignatureVerificationError:
        return HttpResponse(
            "Invalid signature",
            status=400,
        )

    # Stripe SDK returns StripeObject, not a regular dict.

    # Convert verified Stripe event and nested objects to dictionaries.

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
