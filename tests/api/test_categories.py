import pytest
from django.urls import reverse
from rest_framework import status

from catalog.models import Category
from tests.factories import BookFactory, CategoryFactory

pytestmark = pytest.mark.django_db

LIST_URL = reverse("api:category-list")


def detail_url(category):
    return reverse("api:category-detail", args=[category.pk])


def test_guest_sees_categories_with_book_count(api_client):
    category = CategoryFactory()
    BookFactory.create_batch(2, category=category)

    response = api_client.get(LIST_URL)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["results"][0]["book_count"] == 2


def test_guest_cannot_create_category(api_client):
    response = api_client.post(LIST_URL, {"name": "Poetry", "slug": "poetry"})

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_customer_cannot_create_category(user_client):
    response = user_client.post(LIST_URL, {"name": "Poetry", "slug": "poetry"})

    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_staff_can_create_category(staff_client):
    response = staff_client.post(LIST_URL, {"name": "Поезія", "slug": "поезія"})

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["book_count"] == 0


def test_duplicate_slug_is_rejected(staff_client):
    CategoryFactory(slug="poetry")

    response = staff_client.post(LIST_URL, {"name": "Poetry", "slug": "poetry"})

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "slug" in response.data


def test_staff_can_delete_empty_category(staff_client):
    category = CategoryFactory()

    response = staff_client.delete(detail_url(category))

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not Category.objects.exists()


def test_category_with_books_cannot_be_deleted(staff_client):
    category = BookFactory().category

    response = staff_client.delete(detail_url(category))

    assert response.status_code == status.HTTP_409_CONFLICT
    assert Category.objects.filter(pk=category.pk).exists()
