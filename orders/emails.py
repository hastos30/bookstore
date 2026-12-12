import logging

from django.conf import settings
from django.core.mail import send_mail
from django.utils.translation import get_language, gettext as _

from .models import Order

logger = logging.getLogger(__name__)


def send_order_created_email(order_id):
    order = Order.objects.prefetch_related("items").get(pk=order_id)

    language = (get_language() or "uk").split("-")[0]
    currency = "UAH" if language == "en" else "грн"

    items = "\n".join(
        f"- {item.book_title}: {item.quantity} × {item.price} {currency}"
        for item in order.items.all()
    )

    created_line = _(
        "Ваше замовлення №%(number)s створено."
    ) % {"number": order.pk}

    total_line = _(
        "Загальна сума: %(total)s грн"
    ) % {"total": order.total_amount}

    subject = _(
        "BookStore — замовлення №%(number)s"
    ) % {"number": order.pk}

    message = (
        f'{_("Вітаємо!")}\n\n'
        f"{created_line}\n\n"
        f'{_("Склад замовлення:")}\n'
        f"{items}\n\n"
        f"{total_line}\n"
        f'{_("Статус: очікує оплати.")}\n\n'
        "BookStore"
    )

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.email],
        fail_silently=False,
    )

    logger.info(
        "Order created email processed for order %s",
        order_id,
    )
