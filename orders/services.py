from decimal import Decimal

from django.db import transaction
from django.utils.translation import get_language, gettext as _, override

from catalog.models import Book

from .emails import send_order_created_email
from .models import Cart, Order, OrderItem

MAX_QUANTITY_PER_BOOK = 1000


class OrderCreationError(Exception):
    """An expected checkout problem whose message is safe to show to the user."""


class CartError(Exception):
    """The cart cannot be changed as requested; the message is safe to show."""


class OrderCancelError(Exception):
    """The order cannot be canceled; the message is safe to show to the user."""


def add_book_to_cart(*, user, book, quantity):
    """Add copies of a book to the user's database cart.

    If the book is already in the cart, the quantities are summed up.
    Returns (item, created). Raises CartError if there is not enough stock.
    """
    with transaction.atomic():
        # The cart row is locked, so two parallel requests cannot both read
        # the old quantity and overwrite each other's result.
        cart, _created = Cart.objects.select_for_update().get_or_create(user=user)
        item = cart.items.filter(book=book).first()

        if item is None:
            _validate_cart_quantity(book, quantity)
            return cart.items.create(book=book, quantity=quantity), True

        _validate_cart_quantity(book, item.quantity + quantity)
        item.quantity += quantity
        item.save(update_fields=["quantity"])

    return item, False


def set_cart_item_quantity(*, item, quantity):
    """Replace the quantity of a cart item. Raises CartError if it is too large."""
    _validate_cart_quantity(item.book, quantity)
    item.quantity = quantity
    item.save(update_fields=["quantity"])

    return item


def create_order_from_user_cart(*, user, email):
    """Create an order from the user's database cart and empty the cart.

    Both steps run in one transaction: either the order exists and the cart
    is empty, or nothing has changed.
    """
    with transaction.atomic():
        # Locking the cart prevents a double click from creating two orders.
        cart = Cart.objects.select_for_update().filter(user=user).first()
        cart_data = (
            dict(cart.items.values_list("book_id", "quantity")) if cart else {}
        )

        order = create_order_from_cart(user=user, email=email, cart_data=cart_data)
        cart.items.all().delete()

    return order


def cancel_order(*, order_id):
    """Cancel a pending order whose payment has not been started.

    An order with a Stripe session is not canceled: the customer could still
    pay on the Stripe page, and the webhook would then reject the payment
    after the money has already been taken.
    """
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)

        if order.status != Order.Status.PENDING:
            raise OrderCancelError(_("Це замовлення вже не можна скасувати."))

        if order.stripe_session_id:
            raise OrderCancelError(
                _("Оплату вже розпочато, тому замовлення не можна скасувати.")
            )

        order.status = Order.Status.CANCELED
        order.save(update_fields=["status"])

    return order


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


def _validate_cart_quantity(book, quantity):
    if quantity > MAX_QUANTITY_PER_BOOK:
        raise CartError(_("Некоректна кількість товару."))

    if quantity > book.stock:
        raise CartError(_("Недостатньо книг на складі."))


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
