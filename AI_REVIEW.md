# AI Code Review

This document records an AI-assisted code review of the three most complex views in the BookStore project: the original code, the AI recommendations (accepted and rejected, with reasons), and the final code.

- **AI tool:** Claude (Anthropic)
- **Prompts used:** see [AI_PROMPTS.md](AI_PROMPTS.md)
- **Branch:** `homework/ai-review`

> **Note on serializers.** The assignment mentions "views/serializers". This project does not use Django REST Framework, so there are no serializers: the HTML pages use Django views and forms, and the JSON endpoints in `catalog/async_views.py` build their responses by hand. The review therefore covers three views.

## Summary

| | Before | After |
|---|---|---|
| Tests (all apps) | 86 passed | 103 passed |
| Total coverage | 84.9% | 87.2% |
| `orders/payments.py` coverage | 76.2% | 90.5% |
| `order_create`: non-blank lines of code | 80 | 28 |
| `process_paid_checkout`: non-blank lines of code | 80 | 23 (+ 3 small helpers) |

Reviewed views:

1. [`order_create`](#1-order_create--ordersviewspy) in `orders/views.py`: turns the session cart into an order.
2. [`create_checkout_session`](#2-create_checkout_session--orderspaymentspy) in `orders/payments.py`: redirects the customer to Stripe Checkout.
3. [`stripe_webhook` + `process_paid_checkout`](#3-stripe_webhook--process_paid_checkout--orderswebhookspy) in `orders/webhooks.py`: confirms payment and deducts stock.

The "Final code" sections show the code as it is now, including the docstrings added later in the homework.

Verdict legend: ✅ applied · ⚠️ partially applied · ❌ rejected (with reason).

---

## 1. `order_create` — `orders/views.py`

### Original code

```python
@login_required
def order_create(request):
    cart = Cart(request)

    if not cart.cart:
        messages.error(request, _("Кошик порожній."))
        return redirect("orders:cart_detail")

    if request.method == "POST":
        form = OrderCheckoutForm(request.POST)
    else:
        form = OrderCheckoutForm(initial={"email": request.user.email})

    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                # Only numeric book IDs are allowed.
                book_ids = [int(book_id) for book_id in cart.cart.keys()]

                books = list(
                    Book.objects.select_for_update()
                    .filter(pk__in=book_ids)
                    .order_by("pk")
                )

                if len(books) != len(book_ids):
                    raise ValueError(_("Деякі книги більше недоступні."))

                order_items = []
                total = Decimal("0.00")

                for book in books:
                    quantity = cart.cart[str(book.pk)]

                    if type(quantity) is not int or quantity <= 0 or quantity > 1000:
                        raise ValueError(_("Некоректна кількість товару."))

                    if quantity > book.stock:
                        raise ValueError(_("Недостатньо примірників: %(title)s.") % {"title": book.title})

                    if book.price <= 0:
                        raise ValueError(_("Некоректна ціна книги: %(title)s.") % {"title": book.title})

                    order_items.append(
                        {
                            "book": book,
                            "book_title": book.title,
                            "price": book.price,
                            "quantity": quantity,
                        }
                    )

                    total += book.price * quantity

                order = Order.objects.create(
                    user=request.user,
                    email=form.cleaned_data["email"],
                    total_amount=total,
                )

                OrderItem.objects.bulk_create(
                    [
                        OrderItem(
                            order=order,
                            **item,
                        )
                        for item in order_items
                    ]
                )

                language = get_language()

                def notify_order_created(
                    order_id=order.pk,
                    language=language,
                ):
                    with override(language):
                        send_order_created_email(order_id)

                transaction.on_commit(
                    notify_order_created,
                    robust=True,
                )

        except (ValueError, TypeError) as error:
            messages.error(request, str(error))
        else:
            cart.clear()

            return redirect(
                "orders:order_detail",
                order_id=order.pk,
            )

    return render(
        request,
        "orders/order_create.html",
        {
            "cart": cart,
            "form": form,
        },
    )
```

### AI recommendations

| # | Finding | Severity | Verdict |
|---|---|---|---|
| 1.1 | **Business logic lives in the view ("fat view").** Locking books, validating quantities, calculating the total, creating the order and scheduling the email all happen inside an HTTP handler. This is hard to test without a request and impossible to reuse (e.g. from an API or admin action). Move it to a service function. | Medium | ✅ Applied |
| 1.2 | **Internal error text is shown to the user.** The view catches `ValueError` and `TypeError` and displays `str(error)`. If the cart contains a non-numeric key, `int(book_id)` raises `ValueError("invalid literal for int() with base 10: ...")` and that Python message ends up on the page. `TypeError` usually means a bug and should not be silently converted into a flash message. Use a dedicated exception for user-facing errors. | Medium | ✅ Applied: `OrderCreationError` |
| 1.3 | **Fragile cart key lookup.** IDs are parsed with `int(book_id)`, but quantities are read back with `cart.cart[str(book.pk)]`. A key like `"01"` becomes `1`, and `cart["1"]` raises `KeyError` (HTTP 500). Parse the cart once into `{int_id: quantity}`. | Low | ✅ Applied: `_parse_cart()` |
| 1.4 | **Magic number `1000`.** The maximum quantity is hard-coded in the view and again in `CartAddBookForm`. | Low | ⚠️ Partially: named constant `MAX_QUANTITY_PER_BOOK` in the service; the form still has its own value (changing the form is outside this review) |
| 1.5 | **Duplicated `request.method == "POST"` checks.** The method is checked twice; use one `if/else` block. | Low | ✅ Applied |
| 1.6 | **Reserve stock when the order is created** (decrement `book.stock` here, not in the webhook). | n/a | ❌ Rejected: deliberate design. Stock is deducted only after a confirmed payment; unpaid orders must not block books for other customers. The "paid but out of stock" case is already handled by the `payment_review` status. |
| 1.7 | **Add `MinValueValidator` to `Book.price`** instead of checking `price <= 0` here. | n/a | ❌ Postponed: good idea, but it changes the model and needs a migration; out of scope for a view review. The runtime check stays as a safety net. |

### Final code

`orders/views.py`:

```python
@login_required
def order_create(request):
    """Checkout page: turn the cart into an order.

    GET shows the cart summary and an email form pre-filled with the
    user's email. POST validates the form and calls
    orders.services.create_order_from_cart(), which checks stock and
    prices inside a transaction.

    On success the cart is cleared and the user is redirected to the
    order page; a confirmation email is sent after the transaction
    commits. Expected problems (e.g. not enough stock) are shown as
    error messages on the same page.

    Requires login. An empty cart redirects back to the cart page.
    """
    cart = Cart(request)

    if not cart.cart:
        messages.error(request, _("Кошик порожній."))
        return redirect("orders:cart_detail")

    if request.method == "POST":
        form = OrderCheckoutForm(request.POST)

        if form.is_valid():
            try:
                order = create_order_from_cart(
                    user=request.user,
                    email=form.cleaned_data["email"],
                    cart_data=cart.cart,
                )
            except OrderCreationError as error:
                messages.error(request, str(error))
            else:
                cart.clear()
                return redirect("orders:order_detail", order_id=order.pk)
    else:
        form = OrderCheckoutForm(initial={"email": request.user.email})

    return render(
        request,
        "orders/order_create.html",
        {
            "cart": cart,
            "form": form,
        },
    )
```

New file `orders/services.py`:

```python
from decimal import Decimal

from django.db import transaction
from django.utils.translation import get_language, gettext as _, override

from catalog.models import Book

from .emails import send_order_created_email
from .models import Order, OrderItem

MAX_QUANTITY_PER_BOOK = 1000


class OrderCreationError(Exception):
    """An expected checkout problem whose message is safe to show to the user."""


def create_order_from_cart(*, user, email, cart_data):
    """Create an order with its items from the session cart.

    Locks the books (SELECT ... FOR UPDATE) so stock and prices cannot
    change while the order is being created. The confirmation email is
    sent only after the transaction is committed.

    Raises OrderCreationError when the cart cannot be turned into an order.
    """
    quantities = _parse_cart(cart_data)

    if not quantities:
        raise OrderCreationError(_("Кошик порожній."))

    with transaction.atomic():
        books = list(
            Book.objects.select_for_update()
            .filter(pk__in=quantities)
            .order_by("pk")
        )

        if len(books) != len(quantities):
            raise OrderCreationError(_("Деякі книги більше недоступні."))

        order_items = []
        total = Decimal("0.00")

        for book in books:
            quantity = quantities[book.pk]
            _validate_line(book, quantity)

            order_items.append(
                OrderItem(
                    book=book,
                    book_title=book.title,
                    price=book.price,
                    quantity=quantity,
                )
            )
            total += book.price * quantity

        order = Order.objects.create(
            user=user,
            email=email,
            total_amount=total,
        )

        for item in order_items:
            item.order = order

        OrderItem.objects.bulk_create(order_items)

        _send_confirmation_after_commit(order.pk)

    return order


def _parse_cart(cart_data):
    """Turn {"<book_id>": quantity} from the session into {book_id: quantity}."""
    try:
        return {
            int(book_id): quantity
            for book_id, quantity in cart_data.items()
        }
    except (TypeError, ValueError) as error:
        raise OrderCreationError(_("Деякі книги більше недоступні.")) from error


def _validate_line(book, quantity):
    """Check quantity, stock and price for one cart line."""
    # bool is a subclass of int, so `type(...) is int` also rejects True/False.
    if type(quantity) is not int or not 0 < quantity <= MAX_QUANTITY_PER_BOOK:
        raise OrderCreationError(_("Некоректна кількість товару."))

    if quantity > book.stock:
        raise OrderCreationError(
            _("Недостатньо примірників: %(title)s.") % {"title": book.title}
        )

    if book.price <= 0:
        raise OrderCreationError(
            _("Некоректна ціна книги: %(title)s.") % {"title": book.title}
        )


def _send_confirmation_after_commit(order_id):
    """Send the confirmation email after commit, in the user's current language."""
    language = get_language()

    def notify():
        with override(language):
            send_order_created_email(order_id)

    transaction.on_commit(notify, robust=True)
```

**Tests changed because of this refactor:** two existing tests patched `orders.views.OrderItem...` and `orders.views.send_order_created_email`. The code now lives in `orders.services`, so the patch paths were updated (`orders/tests.py`, `tests/test_user_flows.py`). New tests: `tests/test_order_services.py`.

---

## 2. `create_checkout_session` — `orders/payments.py`

### Original code

```python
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
```

### AI recommendations

| # | Finding | Severity | Verdict |
|---|---|---|---|
| 2.1 | **Expired session blocks payment forever.** If the saved Stripe session has expired (Stripe sessions expire after 24 h), the customer only sees "create a new order" and the existing order can never be paid. For an `expired` session, create a new one for the same order. | Medium | ✅ Applied |
| 2.2 | **Misleading message for a completed session.** A `complete` session means the customer has *already paid* and the webhook has not arrived yet. Telling them to "create a new order" invites a double payment. Show "payment received, refresh in a minute" and never create a second session. | Medium | ✅ Applied (new message added to `locale/en` and `locale/uk`) |
| 2.3 | **`int(item.price * 100)` silently truncates.** For a price like `10.005` it would charge `1000` kopiykas without any error. The webhook converts amounts again with its own logic. Use one shared, strict helper. | Low | ✅ Applied: `orders/money.py::to_minor_units()` |
| 2.4 | **Repeated "error + redirect" block (5 times).** Extract a small helper. | Low | ✅ Applied: `_back_to_order()` |
| 2.5 | **Long inline `params` dict.** Building Stripe parameters inline makes the main flow hard to follow. | Low | ✅ Applied: `_build_session_params()` |
| 2.6 | **HTTP call to Stripe while holding a database row lock.** The request to Stripe happens inside `transaction.atomic()` with `select_for_update()`, so the order row stays locked during a network call. | n/a | ❌ Rejected (documented in a code comment): the lock is what prevents two parallel "Pay" clicks from creating two sessions. For a small shop, a short lock on one order row is an acceptable trade-off. |
| 2.7 | **Pass a custom `idempotency_key` to `sessions.create`.** | n/a | ❌ Rejected: the Stripe SDK (v17) already adds an automatic `Idempotency-Key` header to every POST request, so network retries are safe. A fixed per-order key would actually break 2.1: Stripe would return the old *expired* session for 24 h. |
| 2.8 | **Remove `payment_method_types: ["card"]`** to use Stripe's dynamic payment methods. | n/a | ❌ Rejected: cards only is an explicit choice for this learning project in test mode. |

### Final code

```python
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
```

New file `orders/money.py`:

```python
from decimal import Decimal


def to_minor_units(amount: Decimal) -> int:
    """Convert an amount in hryvnias to kopiykas (Stripe "minor units").

    Stripe expects integer amounts: 450.00 UAH -> 45000.

    Raises ValueError if the amount has more than two decimal places,
    because silently rounding money hides bugs instead of fixing them.
    """
    minor_units = amount * 100

    if minor_units != minor_units.to_integral_value():
        raise ValueError(f"Amount {amount} cannot be expressed in minor units")

    return int(minor_units)
```

New tests: `test_expired_session_is_replaced_with_new_one`, `test_completed_session_is_not_paid_twice`, `test_stripe_error_returns_user_to_order` (`orders/test_checkout.py`) and `tests/test_money.py`.

---

## 3. `stripe_webhook` + `process_paid_checkout` — `orders/webhooks.py`

### Original code

```python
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
```

### AI recommendations

| # | Finding | Severity | Verdict |
|---|---|---|---|
| 3.1 | **`process_paid_checkout` does too much (~110 lines).** It parses the event, validates the payment and fulfills the order in one function. Split it into `_extract_ids()`, `_validate_payment()` and `_fulfill_order()`; the main function then reads like a checklist. | Medium | ✅ Applied |
| 3.2 | **Leftover comments without code.** `stripe_webhook` contains "Convert verified Stripe event and nested objects to dictionaries." but no conversion follows (it actually happens inside `process_paid_checkout`). Comments that lie are worse than no comments. | Low | ✅ Applied: removed |
| 3.3 | **`session.get("metadata", {})` fails on `None`.** If `metadata` is present but `null`, `.get("order_id")` raises `AttributeError`, so the webhook returns 500 and Stripe keeps retrying. Use `session.get("metadata") or {}`. | Low | ✅ Applied |
| 3.4 | **Old import path for the exception.** `stripe.error.SignatureVerificationError` is a legacy alias; the rest of the code already uses top-level names (`stripe.StripeError`). | Low | ✅ Applied: `stripe.SignatureVerificationError` |
| 3.5 | **Duplicated minor-unit conversion** (`order.total_amount * 100` + integrality check). | Low | ✅ Applied: reuses `to_minor_units()` from 2.3 |
| 3.6 | **Store processed Stripe event IDs** in a table to guarantee idempotency. | n/a | ❌ Rejected: idempotency is already guaranteed by the order status (`paid` / `payment_review` → `"already_processed"`) under `select_for_update()`; covered by `test_duplicate_event_does_not_deduct_twice`. |
| 3.7 | **`if item.quantity <= 0` is redundant**: the database already has a `CheckConstraint` (`quantity > 0`). | n/a | ❌ Rejected: cheap defense in depth in payment code; kept. |
| 3.8 | **`except Exception` is too broad.** | n/a | ❌ Rejected: intentional. Any unexpected error must return 500 so that Stripe retries the event later; the error is logged with a traceback. |

### Final code

```python
def process_paid_checkout(session):
    """Mark an order as paid and deduct stock after a successful Checkout.

    Returns one of: "unpaid", "already_processed", "review", "paid".
    Raises InvalidPaymentEvent if the event does not match the order.
    """
    # Stripe Session may be a StripeObject or a dict.
    if hasattr(session, "to_dict"):
        session = session.to_dict()

    session_id, order_id = _extract_ids(session)

    with transaction.atomic():
        try:
            order = Order.objects.select_for_update().get(pk=order_id)
        except Order.DoesNotExist as error:
            raise InvalidPaymentEvent("Order does not exist") from error

        if order.stripe_session_id != session_id:
            raise InvalidPaymentEvent("Checkout Session does not match order")

        if session.get("payment_status") != "paid":
            return "unpaid"

        items = list(order.items.all())

        _validate_payment(session, order, items)

        # These statuses already represent a processed payment.
        if order.status in (
            Order.Status.PAID,
            Order.Status.REVIEW,
        ):
            return "already_processed"

        if order.status != Order.Status.PENDING:
            raise InvalidPaymentEvent("Unexpected order status")

        return _fulfill_order(order, items)


def _extract_ids(session):
    """Return (session_id, order_id) or raise InvalidPaymentEvent."""
    session_id = session.get("id")
    order_id = (session.get("metadata") or {}).get("order_id")

    if not session_id or not order_id:
        raise InvalidPaymentEvent("Missing Checkout Session ID or order ID")

    try:
        return session_id, int(order_id)
    except (TypeError, ValueError) as error:
        raise InvalidPaymentEvent("Invalid order ID") from error


def _validate_payment(session, order, items):
    """Check that Stripe charged exactly what the order says."""
    if session.get("mode") != "payment":
        raise InvalidPaymentEvent("Unexpected Checkout mode")

    if session.get("currency") != settings.STRIPE_CURRENCY:
        raise InvalidPaymentEvent("Payment currency mismatch")

    try:
        expected_amount = to_minor_units(order.total_amount)
    except ValueError as error:
        raise InvalidPaymentEvent("Payment amount mismatch") from error

    if session.get("amount_total") != expected_amount:
        raise InvalidPaymentEvent("Payment amount mismatch")

    if not items:
        raise InvalidPaymentEvent("Order has no items")

    actual_total = sum(
        (item.get_cost() for item in items),
        Decimal("0.00"),
    )

    if actual_total != order.total_amount:
        raise InvalidPaymentEvent("Order items total mismatch")


def _fulfill_order(order, items):
    """Deduct stock and mark the order paid, or send it to manual review."""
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
        # The money is already taken, so we cannot just fail:
        # a manager has to resolve this order by hand.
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
    """Receive payment events from Stripe.

    Verifies the Stripe-Signature header with STRIPE_WEBHOOK_SECRET,
    so only Stripe can call this endpoint (CSRF is disabled on purpose:
    Stripe cannot send a CSRF token).

    Handles "checkout.session.completed" and
    "checkout.session.async_payment_succeeded"; other events are
    acknowledged with 200 and ignored.

    Returns:
        200: Event processed, ignored, or already processed earlier.
        400: Invalid payload, invalid signature, or the payment does
            not match the order. Stripe will not retry.
        500: Unexpected error. Stripe will retry the event later.
        503: The webhook secret is not configured.
    """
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
    except stripe.SignatureVerificationError:
        return HttpResponse(
            "Invalid signature",
            status=400,
        )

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
```

---

## Additional findings (outside the three views)

These came up during the review and were fixed in follow-up changes:

1. **Six English translations were marked `#, fuzzy`** in `locale/en/LC_MESSAGES/django.po`. Django skips fuzzy entries when compiling, so these messages appeared in Ukrainian on the English version of the site. Simply removing the flag would have been wrong: `makemessages` had guessed the translations from similar strings, and most of them were incorrect (e.g. "У замовленні немає товарів." was translated as *"The order has been paid."*). All six were translated again and are now covered by `tests/test_translations.py`.
2. **`pytest.ini` ran only the `tests/` folder.** The test modules in `orders/` and `accounts/` (`tests.py`, `test_checkout.py`, `test_payments.py`) were not collected by a plain `pytest` call, so 35 of the 86 original tests were invisible to the default run and to coverage. Fixed: `python_files = test_*.py tests.py` and `testpaths = tests accounts catalog orders`.

## How the changes were verified

- Full test suite after the review: **103 passed** (86 before the review + 17 new tests). After the rest of the homework (model tests, translation tests) the suite has **136 tests**, all passing.
- `python manage.py check`: no issues.
- `python manage.py makemigrations --check`: no model changes.
- `pyflakes orders/ tests/`: no unused imports or undefined names.
