from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from catalog.models import Book
from django.utils.translation import gettext_lazy as _


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("Очікує оплати")
        PAID = "paid", _("Оплачено")
        REVIEW = "payment_review", _("Оплачено, потрібна перевірка")
        FAILED = "failed", _("Помилка оплати")
        CANCELED = "canceled", _("Скасовано")

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
        verbose_name=_("Користувач"),
    )

    email = models.EmailField(
        verbose_name=_("Email покупця"),
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
        verbose_name=_("Статус"),
    )

    total_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        verbose_name=_("Сума замовлення"),
    )

    stripe_session_id = models.CharField(
        max_length=255,
        unique=True,
        null=True,
        blank=True,
        verbose_name=_("Stripe Checkout Session ID"),
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name=_("Дата створення"),
    )

    paid_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Дата оплати"),
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("Замовлення")
        verbose_name_plural = _("Замовлення")

    def __str__(self):
        return _("Замовлення №%(number)s — %(status)s") % {
            "number": self.pk,
            "status": self.get_status_display(),
        }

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
        verbose_name=_("Замовлення"),
    )

    book = models.ForeignKey(
        Book,
        on_delete=models.PROTECT,
        related_name="order_items",
        verbose_name=_("Книга"),
    )

    book_title = models.CharField(
        max_length=255,
        verbose_name=_("Назва книги на момент покупки"),
    )

    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        verbose_name=_("Ціна за одиницю"),
    )

    quantity = models.PositiveIntegerField(
        verbose_name=_("Кількість"),
    )

    class Meta:
        verbose_name = _("Позиція замовлення")
        verbose_name_plural = _("Позиції замовлення")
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


class Cart(models.Model):
    """Shopping cart of a registered user, stored in the database.

    Used by the REST API: JWT requests are stateless, so the session cart
    of the website (orders.cart.Cart) is not available there.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cart",
        verbose_name=_("Користувач"),
    )

    class Meta:
        verbose_name = _("Кошик")
        verbose_name_plural = _("Кошики")

    def __str__(self):
        return _("Кошик користувача %(user)s") % {"user": self.user}

    def get_total_quantity(self):
        return sum(item.quantity for item in self.items.all())

    def get_total_price(self):
        return sum(
            (item.get_cost() for item in self.items.all()),
            Decimal("0.00"),
        )


class CartItem(models.Model):
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="items",
        verbose_name=_("Кошик"),
    )

    book = models.ForeignKey(
        Book,
        on_delete=models.CASCADE,
        related_name="cart_items",
        verbose_name=_("Книга"),
    )

    quantity = models.PositiveIntegerField(
        verbose_name=_("Кількість"),
    )

    class Meta:
        verbose_name = _("Позиція кошика")
        verbose_name_plural = _("Позиції кошика")
        ordering = ["pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "book"],
                name="cart_item_unique_book",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="cart_item_quantity_positive",
            ),
        ]

    def __str__(self):
        return f"{self.book} × {self.quantity}"

    def get_cost(self):
        return self.book.price * self.quantity
