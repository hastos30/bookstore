import pytest
from django.urls import reverse

from tests.factories import BookFactory, CategoryFactory


pytestmark = pytest.mark.django_db


def test_async_book_list_returns_books(client):
    book = BookFactory(title="Python Basics")

    response = client.get(reverse("catalog:async_book_list"))

    assert response.status_code == 200
    assert response.json()["books"][0]["title"] == book.title


def test_async_book_list_empty(client):
    response = client.get(reverse("catalog:async_book_list"))

    assert response.status_code == 200
    assert response.json() == {"books": []}


def test_async_book_list_search_by_title(client):
    BookFactory(title="Learning Django")
    BookFactory(title="Advanced Python")

    response = client.get(
        reverse("catalog:async_book_list"),
        {"search": "django"},
    )

    titles = [book["title"] for book in response.json()["books"]]

    assert titles == ["Learning Django"]


def test_async_book_list_search_by_author(client):
    BookFactory(title="Book A", author="Alice")
    BookFactory(title="Book B", author="Bob")

    response = client.get(
        reverse("catalog:async_book_list"),
        {"search": "alice"},
    )

    assert len(response.json()["books"]) == 1
    assert response.json()["books"][0]["author"] == "Alice"


def test_async_book_list_filter_by_category(client):
    fiction = CategoryFactory(slug="fiction")
    science = CategoryFactory(slug="science")

    BookFactory(title="Novel", category=fiction)
    BookFactory(title="Physics", category=science)

    response = client.get(
        reverse("catalog:async_book_list"),
        {"category": "science"},
    )

    books = response.json()["books"]

    assert len(books) == 1
    assert books[0]["title"] == "Physics"


def test_async_book_list_in_stock(client):
    BookFactory(title="Available", stock=3)
    BookFactory(title="Unavailable", stock=0)

    response = client.get(
        reverse("catalog:async_book_list"),
        {"availability": "in_stock"},
    )

    books = response.json()["books"]

    assert len(books) == 1
    assert books[0]["title"] == "Available"


def test_async_book_list_limit(client):
    BookFactory.create_batch(55)

    response = client.get(reverse("catalog:async_book_list"))

    assert response.status_code == 200
    assert len(response.json()["books"]) == 50


def test_async_book_detail_returns_data(client):
    book = BookFactory(
        title="Django Guide",
        stock=7,
    )

    response = client.get(
        reverse(
            "catalog:async_book_detail",
            kwargs={"pk": book.pk},
        )
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == book.pk
    assert data["title"] == "Django Guide"
    assert data["stock"] == 7
    assert data["price"] == "19.90"
    assert data["category"] == book.category.name


def test_async_book_detail_not_found(client):
    response = client.get(
        reverse(
            "catalog:async_book_detail",
            kwargs={"pk": 999999},
        )
    )

    assert response.status_code == 404


def test_async_category_stats(client):
    category = CategoryFactory(name="Programming")
    BookFactory.create_batch(3, category=category)

    response = client.get(
        reverse("catalog:async_category_stats")
    )

    assert response.status_code == 200

    categories = response.json()["categories"]

    assert len(categories) == 1
    assert categories[0]["name"] == "Programming"
    assert categories[0]["book_count"] == 3
