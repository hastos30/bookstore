from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import stripe

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import Book, Category
from .models import Order, OrderItem


@override_settings(
    STRIPE_SECRET_KEY="sk_test_example",
    STRIPE_CURRENCY="uah",
)
class StripeCheckoutTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        cls.user = User.objects.create_user(
            username="checkout_buyer",
            email="buyer@example.com",
            password="TestPassword123!",
        )

        cls.other_user = User.objects.create_user(
            username="another_buyer",
            email="another@example.com",
            password="TestPassword123!",
        )

        category = Category.objects.create(
            name="Checkout Test",
            slug="checkout-test",
        )

        cls.book = Book.objects.create(
            title="Checkout Book",
            author="Test Author",
            price=Decimal("450.00"),
            description="Stripe Checkout test",
            stock=10,
            category=category,
        )

    def setUp(self):
        self.order = Order.objects.create(
            user=self.user,
            email="buyer@example.com",
            total_amount=Decimal("900.00"),
        )

        OrderItem.objects.create(
            order=self.order,
            book=self.book,
            book_title=self.book.title,
            price=Decimal("450.00"),
            quantity=2,
        )

        self.pay_url = reverse(
            "orders:order_pay",
            args=[self.order.pk],
        )

    def test_checkout_requires_login(self):
        response = self.client.post(self.pay_url)

        self.assertEqual(response.status_code, 302)
        self.assertIn(
            reverse("accounts:login"),
            response["Location"],
        )

    def test_checkout_requires_post(self):
        self.client.force_login(self.user)

        response = self.client.get(self.pay_url)

        self.assertEqual(response.status_code, 405)

    @patch("orders.payments.stripe.StripeClient")
    def test_checkout_session_is_created(self, mock_client):
        self.client.force_login(self.user)

        fake_session = SimpleNamespace(
            id="cs_test_new_session",
            url="https://checkout.stripe.com/c/pay/test",
            status="open",
        )

        service = mock_client.return_value.v1.checkout.sessions
        service.create.return_value = fake_session

        response = self.client.post(self.pay_url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], fake_session.url)

        self.order.refresh_from_db()

        self.assertEqual(
            self.order.stripe_session_id,
            fake_session.id,
        )

        service.create.assert_called_once()

        params = service.create.call_args.args[0]

        self.assertEqual(params["mode"], "payment")
        self.assertEqual(
            params["client_reference_id"],
            str(self.order.pk),
        )
        self.assertEqual(
            params["customer_email"],
            "buyer@example.com",
        )
        self.assertEqual(
            params["metadata"]["order_id"],
            str(self.order.pk),
        )

        self.assertEqual(len(params["line_items"]), 1)

        item = params["line_items"][0]

        self.assertEqual(item["quantity"], 2)
        self.assertEqual(
            item["price_data"]["currency"],
            "uah",
        )
        self.assertEqual(
            item["price_data"]["unit_amount"],
            45000,
        )

    @patch("orders.payments.stripe.StripeClient")
    def test_other_user_cannot_pay_order(self, mock_client):
        self.client.force_login(self.other_user)

        response = self.client.post(self.pay_url)

        self.assertEqual(response.status_code, 404)

        service = mock_client.return_value.v1.checkout.sessions
        service.create.assert_not_called()

    @patch("orders.payments.stripe.StripeClient")
    def test_paid_order_cannot_be_paid_again(self, mock_client):
        self.client.force_login(self.user)

        self.order.status = Order.Status.PAID
        self.order.save(update_fields=["status"])

        response = self.client.post(self.pay_url)

        self.assertRedirects(
            response,
            reverse(
                "orders:order_detail",
                args=[self.order.pk],
            ),
        )

        service = mock_client.return_value.v1.checkout.sessions
        service.create.assert_not_called()

    @patch("orders.payments.stripe.StripeClient")
    def test_existing_open_session_is_reused(self, mock_client):
        self.client.force_login(self.user)

        self.order.stripe_session_id = "cs_test_existing"
        self.order.save(update_fields=["stripe_session_id"])

        fake_session = SimpleNamespace(
            id="cs_test_existing",
            url="https://checkout.stripe.com/c/pay/existing",
            status="open",
        )

        service = mock_client.return_value.v1.checkout.sessions
        service.retrieve.return_value = fake_session

        response = self.client.post(self.pay_url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], fake_session.url)

        service.retrieve.assert_called_once_with("cs_test_existing")
        service.create.assert_not_called()


    # Generated with AI (code review follow-up, see AI_REVIEW.md)
    @patch("orders.payments.stripe.StripeClient")
    def test_expired_session_is_replaced_with_new_one(self, mock_client):
        self.client.force_login(self.user)

        self.order.stripe_session_id = "cs_test_expired"
        self.order.save(update_fields=["stripe_session_id"])

        service = mock_client.return_value.v1.checkout.sessions
        service.retrieve.return_value = SimpleNamespace(
            id="cs_test_expired",
            url=None,
            status="expired",
        )
        service.create.return_value = SimpleNamespace(
            id="cs_test_fresh",
            url="https://checkout.stripe.com/c/pay/fresh",
            status="open",
        )

        response = self.client.post(self.pay_url)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "https://checkout.stripe.com/c/pay/fresh")

        self.order.refresh_from_db()
        self.assertEqual(self.order.stripe_session_id, "cs_test_fresh")
        service.create.assert_called_once()

    # Generated with AI (code review follow-up, see AI_REVIEW.md)
    @patch("orders.payments.stripe.StripeClient")
    def test_completed_session_is_not_paid_twice(self, mock_client):
        self.client.force_login(self.user)

        self.order.stripe_session_id = "cs_test_complete"
        self.order.save(update_fields=["stripe_session_id"])

        service = mock_client.return_value.v1.checkout.sessions
        service.retrieve.return_value = SimpleNamespace(
            id="cs_test_complete",
            url=None,
            status="complete",
        )

        response = self.client.post(self.pay_url)

        self.assertRedirects(
            response,
            reverse("orders:order_detail", args=[self.order.pk]),
        )
        service.create.assert_not_called()

        self.order.refresh_from_db()
        self.assertEqual(self.order.stripe_session_id, "cs_test_complete")

    # Generated with AI (code review follow-up, see AI_REVIEW.md)
    @patch("orders.payments.stripe.StripeClient")
    def test_stripe_error_returns_user_to_order(self, mock_client):
        self.client.force_login(self.user)

        service = mock_client.return_value.v1.checkout.sessions
        service.create.side_effect = stripe.APIConnectionError("Network down")

        with self.assertLogs("orders.payments", level="ERROR"):
            response = self.client.post(self.pay_url)

        self.assertRedirects(
            response,
            reverse("orders:order_detail", args=[self.order.pk]),
        )

        self.order.refresh_from_db()
        self.assertIsNone(self.order.stripe_session_id)
