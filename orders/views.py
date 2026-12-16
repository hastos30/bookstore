from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils.translation import gettext as _

from catalog.models import Book

from .cart import Cart
from .forms import CartAddBookForm, OrderCheckoutForm
from .models import Order
from .services import OrderCreationError, create_order_from_cart


def cart_detail(request):
    """Show the shopping cart stored in the session.

    Works for guests too: the cart lives in the session, not in the database.
    """
    cart = Cart(request)

    return render(
        request,
        "orders/cart_detail.html",
        {"cart": cart},
    )


@require_POST
def cart_add(request, book_id):
    """Add a book to the cart or set its quantity (POST only).

    POST fields:
        quantity: Number of copies, from 1 to 1000.
        override: If true, replace the quantity instead of adding to it.

    Shows an error message if the quantity is invalid or larger than
    the stock, then redirects to the cart. Returns 404 for an unknown book.
    """
    cart = Cart(request)
    book = get_object_or_404(Book, pk=book_id)
    form = CartAddBookForm(request.POST)

    if not form.is_valid():
        messages.error(
            request,
            _("Вкажіть коректну кількість книг."),
        )
        return redirect("orders:cart_detail")

    try:
        cart.add(
            book=book,
            quantity=form.cleaned_data["quantity"],
            override_quantity=form.cleaned_data["override"],
        )
    except ValueError as error:
        messages.error(request, str(error))
    else:
        messages.success(
            request,
            _("Книгу «%(title)s» додано до кошика.") % {"title": book.title},
        )

    return redirect("orders:cart_detail")


@require_POST
def cart_remove(request, book_id):
    """Remove a book from the cart completely (POST only).

    Returns 404 for an unknown book, then redirects to the cart.
    """
    cart = Cart(request)
    book = get_object_or_404(Book, pk=book_id)

    cart.remove(book)

    messages.success(
        request,
        _("Книгу «%(title)s» видалено з кошика.") % {"title": book.title},
    )

    return redirect("orders:cart_detail")


@require_POST
def cart_clear(request):
    """Remove all books from the cart (POST only) and redirect to the cart."""
    Cart(request).clear()

    messages.success(
        request,
        _("Кошик очищено."),
    )

    return redirect("orders:cart_detail")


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


@login_required
def order_detail(request, order_id):
    """Show one order with its items.

    Users can see only their own orders: another user's order returns
    404, so the order IDs of other customers are not revealed.
    """
    order = get_object_or_404(
        Order.objects.prefetch_related("items"),
        pk=order_id,
        user=request.user,
    )

    return render(
        request,
        "orders/order_detail.html",
        {"order": order},
    )
