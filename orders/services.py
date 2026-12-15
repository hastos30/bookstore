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
