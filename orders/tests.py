from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from catalog.models import Book, Category
from .models import Order, OrderItem

User = get_user_model()


class OrderFlowTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="SecureTestPassword123!",
        )

        cls.category = Category.objects.create(
            name="Fantasy",
            slug="fantasy",
        )

        cls.book = Book.objects.create(
            title="Test Book",
            author="Test Author",
            price=Decimal("450.00"),
            description="Test description",
            stock=10,
            category=cls.category,
        )

    def add_to_cart(self, quantity=2):
        return self.client.post(
            reverse(
                "orders:cart_add",
                args=[self.book.pk],
            ),
            {"quantity": quantity},
        )

    def test_add_book_to_cart(self):
        response = self.add_to_cart(2)

        self.assertRedirects(
            response,
            reverse("orders:cart_detail"),
        )

        self.assertEqual(
            self.client.session["cart"][str(self.book.pk)],
            2,
        )

    def test_remove_book_from_cart(self):
        self.add_to_cart()

        response = self.client.post(
            reverse(
                "orders:cart_remove",
                args=[self.book.pk],
            )
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session["cart"], {})

    def test_clear_cart(self):
        self.add_to_cart()

        response = self.client.post(reverse("orders:cart_clear"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session["cart"], {})

    def test_cannot_add_more_than_stock(self):
        self.add_to_cart(11)

        self.assertEqual(self.client.session["cart"], {})

    def test_guest_cannot_checkout(self):
        self.add_to_cart()

        response = self.client.get(reverse("orders:order_create"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(
            reverse("accounts:login"),
            response["Location"],
        )

    def test_order_creation_and_email(self):
        self.client.force_login(self.user)
        self.add_to_cart(2)

        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            response = self.client.post(
                reverse("orders:order_create"),
                {"email": "buyer@example.com"},
            )

        order = Order.objects.get()

        self.assertRedirects(
            response,
            reverse(
                "orders:order_detail",
                args=[order.pk],
            ),
        )

        self.assertEqual(len(callbacks), 1)
        self.assertEqual(order.status, Order.Status.PENDING)

        self.assertEqual(
            order.total_amount,
            Decimal("900.00"),
        )

        self.assertEqual(OrderItem.objects.count(), 1)

        item = order.items.get()

        self.assertEqual(item.quantity, 2)
        self.assertEqual(item.price, Decimal("450.00"))
        self.assertEqual(item.book_title, "Test Book")

        self.assertEqual(self.client.session["cart"], {})

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(
            str(order.pk),
            mail.outbox[0].subject,
        )
        self.assertEqual(
            mail.outbox[0].to,
            ["buyer@example.com"],
        )

    def test_insufficient_stock_prevents_order(self):
        self.client.force_login(self.user)
        self.add_to_cart(2)

        Book.objects.filter(pk=self.book.pk).update(stock=1)

        response = self.client.post(
            reverse("orders:order_create"),
            {"email": "buyer@example.com"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_transaction_rolls_back_on_item_error(self):
        self.client.force_login(self.user)
        self.add_to_cart(2)

        with patch(
            "orders.services.OrderItem.objects.bulk_create",
            side_effect=IntegrityError("Simulated DB failure"),
        ):
            with self.assertRaises(IntegrityError):
                with self.captureOnCommitCallbacks() as callbacks:
                    self.client.post(
                        reverse("orders:order_create"),
                        {"email": "buyer@example.com"},
                    )

        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)
        self.assertEqual(len(callbacks), 0)
        self.assertEqual(len(mail.outbox), 0)
