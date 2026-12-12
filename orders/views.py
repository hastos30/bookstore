from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils.translation import get_language, gettext as _, override

from catalog.models import Book

from .cart import Cart
from .emails import send_order_created_email
from .forms import CartAddBookForm, OrderCheckoutForm
from .models import Order, OrderItem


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
