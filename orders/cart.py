from decimal import Decimal

from django.utils.translation import gettext as _

from catalog.models import Book

CART_SESSION_ID = "cart"


class Cart:
    def __init__(self, request):
        self.session = request.session
        self.cart = self.session.get(CART_SESSION_ID)

        if self.cart is None:
            self.cart = {}
            self.session[CART_SESSION_ID] = self.cart

    def save(self):
        self.session[CART_SESSION_ID] = self.cart
        self.session.modified = True

    def add(self, book, quantity=1, override_quantity=False):
        if not isinstance(quantity, int) or quantity <= 0:
            raise ValueError(_("Кількість повинна бути додатним цілим числом."))

        book_id = str(book.pk)

        current_quantity = self.cart.get(book_id, 0)

        if override_quantity:
            new_quantity = quantity
        else:
            new_quantity = current_quantity + quantity

        if new_quantity > book.stock:
            raise ValueError(_("Недостатньо книг на складі."))

        self.cart[book_id] = new_quantity
        self.save()

    def remove(self, book):
        book_id = str(book.pk)

        if book_id in self.cart:
            del self.cart[book_id]
            self.save()

    def clear(self):
        self.cart = {}
        self.save()

    def __len__(self):
        return sum(self.cart.values())

    def __iter__(self):
        books = Book.objects.filter(pk__in=self.cart.keys())

        for book in books:
            quantity = self.cart[str(book.pk)]

            price = Decimal(book.price)
            total_price = price * quantity

            yield {
                "book": book,
                "quantity": quantity,
                "price": price,
                "total_price": total_price,
            }

    def get_total_price(self):
        return sum(
            (item["total_price"] for item in self),
            Decimal("0.00"),
        )
