import hashlib
import hmac
import json
import time

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import Book, Category

from .models import Order, OrderItem


@override_settings(
    STRIPE_WEBHOOK_SECRET="whsec_test_signing_secret",
    STRIPE_CURRENCY="uah",
)
class StripeWebhookTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="stripe_buyer",
            email="stripe@example.com",
            password="TestPassword123!",
        )

        cls.category = Category.objects.create(
            name="Stripe Test",
            slug="stripe-test",
        )

        cls.book = Book.objects.create(
            title="Stripe Book",
            author="Test Author",
            price=Decimal("450.00"),
            description="Test",
            stock=10,
            category=cls.category,
        )

    def setUp(self):
        self.order = Order.objects.create(
            user=self.user,
            email="stripe@example.com",
            total_amount=Decimal("900.00"),
            stripe_session_id="cs_test_example",
        )

        OrderItem.objects.create(
            order=self.order,
            book=self.book,
            book_title=self.book.title,
            price=Decimal("450.00"),
            quantity=2,
        )

    def send_event(
        self,
        *,
        amount=90000,
        currency="uah",
        payment_status="paid",
        session_id="cs_test_example",
        event_type="checkout.session.completed",
        signed=True,
    ):
        event = {
            "id": "evt_test_example",
            "object": "event",
            "type": event_type,
            "data": {
                "object": {
                    "id": session_id,
                    "object": "checkout.session",
                    "mode": "payment",
                    "payment_status": payment_status,
                    "amount_total": amount,
                    "currency": currency,
                    "metadata": {
                        "order_id": str(self.order.pk),
                    },
                }
            },
        }

        payload = json.dumps(event).encode("utf-8")
        timestamp = int(time.time())

        signed_payload = str(timestamp).encode("utf-8") + b"." + payload

        signature = hmac.new(
            b"whsec_test_signing_secret",
            signed_payload,
            hashlib.sha256,
        ).hexdigest()

        header = f"t={timestamp},v1={signature}"

        if not signed:
            header = "t=1,v1=invalid"

        return self.client.post(
            reverse("orders:stripe_webhook"),
            data=payload,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=header,
        )

    def test_successful_payment(self):
        response = self.send_event()

        self.assertEqual(response.status_code, 200)

        self.order.refresh_from_db()
        self.book.refresh_from_db()

        self.assertEqual(
            self.order.status,
            Order.Status.PAID,
        )

        self.assertIsNotNone(self.order.paid_at)
        self.assertEqual(self.book.stock, 8)

    def test_duplicate_event_does_not_deduct_twice(self):
        self.assertEqual(
            self.send_event().status_code,
            200,
        )

        self.assertEqual(
            self.send_event().status_code,
            200,
        )

        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 8)

    def test_invalid_signature_rejected(self):
        response = self.send_event(signed=False)

        self.assertEqual(response.status_code, 400)

        self.order.refresh_from_db()
        self.book.refresh_from_db()

        self.assertEqual(
            self.order.status,
            Order.Status.PENDING,
        )
        self.assertEqual(self.book.stock, 10)

    def test_wrong_amount_rejected(self):
        response = self.send_event(amount=100)

        self.assertEqual(response.status_code, 400)

        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 10)

    def test_wrong_session_rejected(self):
        response = self.send_event(session_id="cs_test_another_order")

        self.assertEqual(response.status_code, 400)

        self.order.refresh_from_db()
        self.assertEqual(
            self.order.status,
            Order.Status.PENDING,
        )

    def test_unpaid_session_not_fulfilled(self):
        response = self.send_event(payment_status="unpaid")

        self.assertEqual(response.status_code, 200)

        self.order.refresh_from_db()
        self.book.refresh_from_db()

        self.assertEqual(
            self.order.status,
            Order.Status.PENDING,
        )
        self.assertEqual(self.book.stock, 10)

    def test_async_payment_success(self):
        response = self.send_event(
            event_type=("checkout.session." "async_payment_succeeded")
        )

        self.assertEqual(response.status_code, 200)

        self.order.refresh_from_db()
        self.book.refresh_from_db()

        self.assertEqual(
            self.order.status,
            Order.Status.PAID,
        )
        self.assertEqual(self.book.stock, 8)

    def test_insufficient_stock_requires_review(self):
        Book.objects.filter(pk=self.book.pk).update(stock=1)

        response = self.send_event()

        self.assertEqual(response.status_code, 200)

        self.order.refresh_from_db()
        self.book.refresh_from_db()

        self.assertEqual(
            self.order.status,
            Order.Status.REVIEW,
        )
        self.assertIsNotNone(self.order.paid_at)
        self.assertEqual(self.book.stock, 1)

    def test_wrong_currency_rejected(self):
        response = self.send_event(currency="usd")

        self.assertEqual(response.status_code, 400)

        self.order.refresh_from_db()
        self.assertEqual(
            self.order.status,
            Order.Status.PENDING,
        )
