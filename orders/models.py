from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from catalog.models import Book


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Очікує оплати"
        PAID = "paid", "Оплачено"
        REVIEW = "payment_review", "Оплачено, потрібна перевірка"
        FAILED = "failed", "Помилка оплати"
        CANCELED = "canceled", "Скасовано"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name="Користувач",
    )

    email = models.EmailField(
        verbose_name="Email покупця",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
        verbose_name="Статус",
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name="Сума замовлення",
    )

    stripe_session_id = models.CharField(
        max_length=255,
        unique=True,
        null=True,
        blank=True,
        verbose_name="Stripe Checkout Session ID",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата створення",
    )

    paid_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата оплати",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Замовлення"
        verbose_name_plural = "Замовлення"

    def __str__(self):
        return f"Замовлення №{self.pk} — " f"{self.get_status_display()}"

    def get_total_from_items(self):
        return sum(
            (item.get_cost() for item in self.items.all()),
            Decimal("0.00"),
        )

    def mark_as_paid(self):
        if self.status != self.Status.PAID:
            self.status = self.Status.PAID
            self.paid_at = timezone.now()
            self.save(update_fields=["status", "paid_at"])


class OrderItem(models.Model):
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name="Замовлення",
    )

    book = models.ForeignKey(
        Book,
        on_delete=models.PROTECT,
        related_name="order_items",
        verbose_name="Книга",
    )

    book_title = models.CharField(
        max_length=255,
        verbose_name="Назва книги на момент покупки",
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name="Ціна за одиницю",
    )

    quantity = models.PositiveIntegerField(
        verbose_name="Кількість",
    )

    class Meta:
        verbose_name = "Позиція замовлення"
        verbose_name_plural = "Позиції замовлення"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="order_item_quantity_positive",
            ),
        ]

    def __str__(self):
        return f"{self.book_title} × {self.quantity}"

    def get_cost(self):
        return self.price * self.quantity
