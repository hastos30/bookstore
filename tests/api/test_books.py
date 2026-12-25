from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from catalog.models import Book
from tests.factories import BookFactory, CategoryFactory, OrderItemFactory

pytestmark = pytest.mark.django_db

LIST_URL = reverse("api:book-list")


def detail_url(book):
    return reverse("api:book-detail", args=[book.pk])


def titles(response):
    return [book["title"] for book in response.data["results"]]


@pytest.fixture
def book_data():
    return {
        "title": "Kobzar",
        "author": "Taras Shevchenko",
        "price": "450.00",
        "description": "Poems",
        "stock": 3,
        "category_id": CategoryFactory().pk,
    }


# Reading


def test_guest_sees_books_with_nested_category(api_client):
    book = BookFactory()

    response = api_client.get(LIST_URL)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["results"][0]["category"] == {
        "id": book.category.pk,
        "name": book.category.name,
        "slug": book.category.slug,
    }


def test_list_is_split_into_pages_of_20(api_client):
    BookFactory.create_batch(21)

    first = api_client.get(LIST_URL)
    second = api_client.get(LIST_URL, {"page": 2})

    assert first.data["count"] == 21
    assert len(first.data["results"]) == 20
    assert len(second.data["results"]) == 1


def test_list_uses_constant_number_of_queries(
    api_client, django_assert_num_queries
):
    BookFactory.create_batch(5)

    # One query counts the books, one loads them together with categories.
    with django_assert_num_queries(2):
        api_client.get(LIST_URL)


def test_unknown_book_returns_404(api_client):
    response = api_client.get(reverse("api:book-detail", args=[999]))

    assert response.status_code == status.HTTP_404_NOT_FOUND


# Filtering


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"category": "poetry"}, ["Kobzar"]),
        ({"author": "orwell"}, ["1984"]),
        ({"min_price": "200"}, ["Kobzar"]),
        ({"max_price": "200"}, ["1984"]),
        ({"in_stock": "true"}, ["Kobzar"]),
        ({"in_stock": "false"}, ["1984"]),
        ({"search": "kob"}, ["Kobzar"]),
        ({"ordering": "-price"}, ["Kobzar", "1984"]),
        ({"category": "poetry", "max_price": "200"}, []),
    ],
    ids=lambda value: str(value),
)
def test_filters_search_and_ordering(api_client, params, expected):
    BookFactory(
        title="Kobzar",
        author="Shevchenko",
        price=Decimal("450"),
        stock=2,
        category=CategoryFactory(slug="poetry"),
    )
    BookFactory(title="1984", author="Orwell", price=Decimal("150"), stock=0)

    response = api_client.get(LIST_URL, params)

    assert titles(response) == expected


def test_invalid_filter_value_returns_400(api_client):
    response = api_client.get(LIST_URL, {"min_price": "cheap"})

    assert response.status_code == status.HTTP_400_BAD_REQUEST


# Writing


def test_guest_cannot_create_book(api_client, book_data):
    response = api_client.post(LIST_URL, book_data)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert not Book.objects.exists()


def test_customer_cannot_create_book(user_client, book_data):
    response = user_client.post(LIST_URL, book_data)

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert not Book.objects.exists()


def test_manager_can_create_book(manager_client, book_data):
    response = manager_client.post(LIST_URL, book_data)

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["category"]["id"] == book_data["category_id"]
    assert Book.objects.get().title == "Kobzar"


def test_manager_can_update_price(manager_client):
    book = BookFactory()

    response = manager_client.patch(detail_url(book), {"price": "99.50"})

    book.refresh_from_db()
    assert response.status_code == status.HTTP_200_OK
    assert book.price == Decimal("99.50")


@pytest.mark.parametrize(
    ("field", "value"),
    [("price", "0"), ("price", "-5"), ("stock", -1), ("category_id", 999)],
)
def test_invalid_book_data_is_rejected(manager_client, book_data, field, value):
    response = manager_client.post(LIST_URL, {**book_data, field: value})

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert field in response.data


def test_manager_cannot_delete_book(manager_client):
    book = BookFactory()

    response = manager_client.delete(detail_url(book))

    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_administrator_can_delete_book(administrator_client):
    book = BookFactory()

    response = administrator_client.delete(detail_url(book))

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not Book.objects.exists()


def test_ordered_book_cannot_be_deleted(administrator_client):
    book = OrderItemFactory().book

    response = administrator_client.delete(detail_url(book))

    assert response.status_code == status.HTTP_409_CONFLICT
    assert Book.objects.filter(pk=book.pk).exists()
