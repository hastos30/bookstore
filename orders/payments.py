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

logger = logging.getLogger(__name__)


@login_required
@require_POST
def create_checkout_session(request, order_id):
    if not settings.STRIPE_SECRET_KEY.startswith("sk_test_"):
        messages.error(
            request,
            _("Stripe Test Mode ще не налаштовано."),
        )
        return redirect(
            "orders:order_detail",
            order_id=order_id,
        )

    client = stripe.StripeClient(settings.STRIPE_SECRET_KEY)

    try:
        with transaction.atomic():
            order = get_object_or_404(
                Order.objects.select_for_update().prefetch_related("items"),
                pk=order_id,
                user=request.user,
            )

            if order.status != Order.Status.PENDING:
                messages.error(
                    request,
                    _("Це замовлення недоступне для оплати."),
                )
                return redirect(
                    "orders:order_detail",
                    order_id=order.pk,
                )

            if order.stripe_session_id:
                session = client.v1.checkout.sessions.retrieve(order.stripe_session_id)

                if session.status != "open":
                    messages.error(
                        request,
                        _("Платіжна сесія завершена. Створіть нове замовлення."),
                    )
                    return redirect(
                        "orders:order_detail",
                        order_id=order.pk,
                    )

                return HttpResponseRedirect(session.url)

            items = list(order.items.all())

            if not items:
                messages.error(
                    request,
                    _("У замовленні немає товарів."),
                )
                return redirect(
                    "orders:order_detail",
                    order_id=order.pk,
                )

            line_items = [
                {
                    "price_data": {
                        "currency": settings.STRIPE_CURRENCY,
                        "product_data": {
                            "name": item.book_title,
                        },
                        "unit_amount": int(item.price * 100),
                    },
                    "quantity": item.quantity,
                }
                for item in items
            ]

            calculated_total = sum(item.price * item.quantity for item in items)

            if calculated_total != order.total_amount:
                messages.error(
                    request,
                    _("Сума замовлення не збігається."),
                )
                return redirect(
                    "orders:order_detail",
                    order_id=order.pk,
                )

            success_url = request.build_absolute_uri(
                reverse(
                    "orders:order_detail",
                    args=[order.pk],
                )
            )

            cancel_url = success_url

            session = client.v1.checkout.sessions.create(
                {
                    "mode": "payment",
                    "payment_method_types": ["card"],
                    "line_items": line_items,
                    "customer_email": order.email,
                    "client_reference_id": str(order.pk),
                    "metadata": {
                        "order_id": str(order.pk),
                    },
                    "success_url": success_url,
                    "cancel_url": cancel_url,
                }
            )

            order.stripe_session_id = session.id
            order.save(update_fields=["stripe_session_id"])

        return HttpResponseRedirect(session.url)

    except stripe.StripeError:
        logger.exception(
            "Stripe Checkout error for order %s",
            order_id,
        )

        messages.error(
            request,
            _("Не вдалося відкрити сторінку оплати. Спробуйте пізніше."),
        )

        return redirect(
            "orders:order_detail",
            order_id=order_id,
        )
