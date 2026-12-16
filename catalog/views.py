from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,
)
from django.db.models import Q
from django.urls import reverse_lazy
from django.views.generic import (
    ListView,
    DetailView,
    CreateView,
    UpdateView,
    DeleteView,
)

from .models import Book, Category


class BookListView(ListView):
    """Public book catalogue with search, filters and pagination.

    GET parameters:
        search: Case-insensitive match against the title or the author.
        category: Category slug to filter by.
        availability: "in_stock" shows only books with stock > 0.

    Shows 6 books per page. Available to everyone, including guests.
    """

    model = Book
    template_name = "catalog/book_list.html"
    context_object_name = "books"
    paginate_by = 6

    def get_queryset(self):
        """Return books filtered by the GET parameters, sorted by title.

        Uses select_related("category") so the template does not run
        one extra query per book.
        """
        queryset = Book.objects.select_related("category")

        search = self.request.GET.get("search", "").strip()
        category = self.request.GET.get("category", "").strip()
        availability = self.request.GET.get("availability", "")

        if search:
            queryset = queryset.filter(
                Q(title__icontains=search) | Q(author__icontains=search)
            )

        if category:
            queryset = queryset.filter(category__slug=category)

        if availability == "in_stock":
            queryset = queryset.filter(stock__gt=0)

        return queryset.order_by("title")

    def get_context_data(self, **kwargs):
        """Add the category list and the current filter values.

        The template uses them to render the filter form and to keep
        the selected values when moving between pages.
        """
        context = super().get_context_data(**kwargs)

        context["categories"] = Category.objects.all()
        context["search"] = self.request.GET.get("search", "")
        context["selected_category"] = self.request.GET.get("category", "")
        context["selected_availability"] = self.request.GET.get("availability", "")

        return context


class BookDetailView(DetailView):
    """Page with the full information about one book.

    Returns 404 if the book does not exist. Available to everyone.
    """

    model = Book
    template_name = "catalog/book_detail.html"
    context_object_name = "book"

    def get_queryset(self):
        """Load the book together with its category in one query."""
        return Book.objects.select_related("category")


class BookCreateView(
    LoginRequiredMixin,
    PermissionRequiredMixin,
    CreateView,
):
    """Form for adding a new book to the catalogue.

    Requires login and the "catalog.add_book" permission
    (Managers and Administrators). Redirects to the catalogue on success.
    """

    model = Book
    template_name = "catalog/book_form.html"
    fields = [
        "title",
        "author",
        "price",
        "description",
        "stock",
        "category",
    ]

    permission_required = "catalog.add_book"
    success_url = reverse_lazy("catalog:book_list")


class BookUpdateView(
    LoginRequiredMixin,
    PermissionRequiredMixin,
    UpdateView,
):
    """Form for editing an existing book.

    Requires login and the "catalog.change_book" permission
    (Managers and Administrators). Redirects to the catalogue on success.
    """

    model = Book
    template_name = "catalog/book_form.html"
    fields = [
        "title",
        "author",
        "price",
        "description",
        "stock",
        "category",
    ]

    permission_required = "catalog.change_book"
    success_url = reverse_lazy("catalog:book_list")


class BookDeleteView(
    LoginRequiredMixin,
    PermissionRequiredMixin,
    DeleteView,
):
    """Confirmation page for deleting a book.

    GET shows the confirmation, POST deletes the book.
    Requires login and the "catalog.delete_book" permission
    (Administrators only).
    """

    model = Book
    template_name = "catalog/book_confirm_delete.html"

    permission_required = "catalog.delete_book"
    success_url = reverse_lazy("catalog:book_list")
