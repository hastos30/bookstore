import pytest
from django.db import IntegrityError
from django.utils.translation import override

from orders.models import Cart, CartItem
from tests.factories import BookFactory, UserFactory

pytestmark = pytest.mark.django_db


def test_cart_str_in_ukrainian_and_english():
    cart = Cart.objects.create(user=UserFactory(username="olena"))

    with override("uk"):
        assert str(cart) == "Кошик користувача olena"
    with override("en"):
        assert str(cart) == "Cart of olena"


def test_cart_item_str_contains_book_and_quantity():
    item = CartItem(book=BookFactory(title="Kobzar"), quantity=2)

    assert str(item) == "Kobzar × 2"


def test_cart_cannot_contain_same_book_twice():
    cart = Cart.objects.create(user=UserFactory())
    book = BookFactory()
    cart.items.create(book=book, quantity=1)

    with pytest.raises(IntegrityError):
        cart.items.create(book=book, quantity=1)
