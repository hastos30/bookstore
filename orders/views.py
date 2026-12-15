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
    cart = Cart(request)

    return render(
        request,
        "orders/cart_detail.html",
        {"cart": cart},
    )


@require_POST
def cart_add(request, book_id):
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
    Cart(request).clear()

    messages.success(
        request,
        _("Кошик очищено."),
    )

    return redirect("orders:cart_detail")


@login_required
def order_create(request):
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
