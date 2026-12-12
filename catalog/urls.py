from django.urls import path

from .views import (
    BookListView,
    BookDetailView,
    BookCreateView,
    BookUpdateView,
    BookDeleteView,
)

from .async_views import (
    async_book_list,
    async_book_detail,
    async_category_stats,
)

app_name = "catalog"

urlpatterns = [
    path("api/async/books/", async_book_list, name="async_book_list"),
    path("api/async/books/<int:pk>/", async_book_detail, name="async_book_detail"),
    path("api/async/categories/stats/", async_category_stats, name="async_category_stats"),
    path("", BookListView.as_view(), name="book_list"),
    path("book/create/", BookCreateView.as_view(), name="book_create"),
    path("book/<int:pk>/", BookDetailView.as_view(), name="book_detail"),
    path("book/<int:pk>/edit/", BookUpdateView.as_view(), name="book_update"),
    path("book/<int:pk>/delete/", BookDeleteView.as_view(), name="book_delete"),
]
