from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError

from catalog.models import Book, Category
from tests.factories import BookFactory, CategoryFactory


pytestmark = pytest.mark.django_db


def test_category_string_representation():
    category = CategoryFactory(name="Programming")

    assert str(category) == "Programming"


def test_book_string_representation():
    book = BookFactory(title="Learning Django")

    assert str(book) == "Learning Django"


def test_book_default_stock():
    category = CategoryFactory()

    book = Book.objects.create(
        title="New Book",
        author="Author",
        price=Decimal("20.00"),
        category=category,
    )

    assert book.stock == 0


def test_book_price_preserves_decimal():
    book = BookFactory(price=Decimal("125.75"))

    book.refresh_from_db()

    assert book.price == Decimal("125.75")


def test_book_can_have_empty_description():
    book = BookFactory(description="")

    book.full_clean()

    assert book.description == ""


def test_category_has_related_books():
    category = CategoryFactory()
    first = BookFactory(category=category)
    second = BookFactory(category=category)

    book_ids = set(
        category.books.values_list("id", flat=True)
    )

    assert book_ids == {first.id, second.id}


def test_category_protected_from_deletion():
    category = CategoryFactory()
    BookFactory(category=category)

    with pytest.raises(ProtectedError):
        category.delete()

    assert Category.objects.filter(
        pk=category.pk
    ).exists()


def test_book_ordering_by_title():
    BookFactory(title="Zebra")
    BookFactory(title="Alpha")

    titles = list(
        Book.objects.values_list("title", flat=True)
    )

    assert titles == ["Alpha", "Zebra"]


def test_category_ordering_by_name():
    CategoryFactory(name="Science")
    CategoryFactory(name="Art")

    names = list(
        Category.objects.values_list("name", flat=True)
    )

    assert names == ["Art", "Science"]


def test_negative_stock_is_invalid():
    book = BookFactory.build(stock=-1)

    with pytest.raises(ValidationError):
        book.full_clean()


def test_duplicate_category_name_is_invalid():
    CategoryFactory(name="Fantasy")
    duplicate = CategoryFactory.build(
        name="Fantasy",
        slug="different-slug",
    )

    with pytest.raises(ValidationError):
        duplicate.full_clean()


def test_unicode_category_slug():
    category = CategoryFactory(
        slug="українські-книги"
    )

    category.full_clean()

    assert category.slug == "українські-книги"
