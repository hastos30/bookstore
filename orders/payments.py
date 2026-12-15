import logging

import stripe

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .models import Order
from .money import to_minor_units

logger = logging.getLogger(__name__)


@login_required
@require_POST
def create_checkout_session(request, order_id):
    """Start a Stripe Checkout payment for an order (POST only).

    Flow:
        1. Lock the order row so two parallel clicks cannot create
           two Checkout Sessions.
        2. Reuse an existing session while it is still "open".
           If it has "expired", create a new one. If it is "complete",
           the payment is already done and no new session is created.
        3. Check that the order has items and that their total matches
           order.total_amount.
        4. Create the session and redirect the user to Stripe.

    The order becomes "paid" only later, in the Stripe webhook
    (orders.webhooks.stripe_webhook), never in this view.

    Requires login; only the order owner can pay (404 otherwise).
    Works only with a test-mode key (sk_test_...).
    """
    if not settings.STRIPE_SECRET_KEY.startswith("sk_test_"):
        return _back_to_order(
            request, order_id, _("Stripe Test Mode ще не налаштовано.")
        )

    client = stripe.StripeClient(settings.STRIPE_SECRET_KEY)

    try:
        # The order row stays locked until commit, so two parallel clicks
        # on "Pay" cannot create two Checkout Sessions for one order.
        with transaction.atomic():
            order = get_object_or_404(
                Order.objects.select_for_update().prefetch_related("items"),
                pk=order_id,
                user=request.user,
            )

            if order.status != Order.Status.PENDING:
                return _back_to_order(
                    request, order.pk, _("Це замовлення недоступне для оплати.")
                )

            if order.stripe_session_id:
                session = client.v1.checkout.sessions.retrieve(order.stripe_session_id)

                if session.status == "open":
                    return HttpResponseRedirect(session.url)

                if session.status != "expired":
                    # "complete": the customer has already paid and we are
                    # waiting for the webhook. A second session would mean
                    # a second payment, so we stop here.
                    return _back_to_order(
                        request,
                        order.pk,
                        _("Оплату вже отримано. Замовлення обробляється, оновіть сторінку за хвилину."),
                    )

                # "expired": the old session can no longer be paid,
                # so we fall through and create a fresh one.

            items = list(order.items.all())

            if not items:
                return _back_to_order(
                    request, order.pk, _("У замовленні немає товарів.")
                )

            if sum(item.get_cost() for item in items) != order.total_amount:
                return _back_to_order(
                    request, order.pk, _("Сума замовлення не збігається.")
                )

            session = client.v1.checkout.sessions.create(
                _build_session_params(request, order, items)
            )

            order.stripe_session_id = session.id
            order.save(update_fields=["stripe_session_id"])

        return HttpResponseRedirect(session.url)

    except stripe.StripeError:
        logger.exception(
            "Stripe Checkout error for order %s",
            order_id,
        )

        return _back_to_order(
            request,
            order_id,
            _("Не вдалося відкрити сторінку оплати. Спробуйте пізніше."),
        )


def _back_to_order(request, order_id, error_message):
    """Show an error message and return the user to the order page."""
    messages.error(request, error_message)
    return redirect("orders:order_detail", order_id=order_id)


def _build_session_params(request, order, items):
    """Build the parameters for stripe.checkout.Session.create."""
    order_url = request.build_absolute_uri(
        reverse("orders:order_detail", args=[order.pk])
    )

    return {
        "mode": "payment",
        "payment_method_types": ["card"],
        "line_items": [
            {
                "price_data": {
                    "currency": settings.STRIPE_CURRENCY,
                    "product_data": {"name": item.book_title},
                    "unit_amount": to_minor_units(item.price),
                },
                "quantity": item.quantity,
            }
            for item in items
        ],
        "customer_email": order.email,
        "client_reference_id": str(order.pk),
        "metadata": {"order_id": str(order.pk)},
        "success_url": order_url,
        "cancel_url": order_url,
    }
