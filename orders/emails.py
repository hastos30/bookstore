import logging

from django.conf import settings
from django.core.mail import send_mail

from .models import Order

logger = logging.getLogger(__name__)


def send_order_created_email(order_id):
    order = Order.objects.prefetch_related("items").get(pk=order_id)

    items = "\n".join(
        f"- {item.book_title}: " f"{item.quantity} × {item.price} грн"
        for item in order.items.all()
    )

    message = (
        f"Вітаємо!\n\n"
        f"Ваше замовлення №{order.pk} створено.\n\n"
        f"Склад замовлення:\n"
        f"{items}\n\n"
        f"Загальна сума: {order.total_amount} грн\n"
        f"Статус: очікує оплати.\n\n"
        f"BookStore"
    )

    send_mail(
        subject=f"BookStore — замовлення №{order.pk}",
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.email],
        fail_silently=False,
    )

    logger.info(
        "Order created email processed for order %s",
        order_id,
    )
