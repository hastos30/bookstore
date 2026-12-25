from django_filters import rest_framework as filters
from rest_framework.filters import OrderingFilter

from catalog.models import Book
from orders.models import Order


class StableOrderingFilter(OrderingFilter):
    """OrderingFilter that always adds "pk" as the last sorting field.

    Many books may share one price. Without a unique last field the database
    is free to order them differently for every query, so a book could
    appear on two pages or on none of them.
    """

    def get_ordering(self, request, queryset, view):
        ordering = super().get_ordering(request, queryset, view)

        return [*(ordering or []), "pk"]


class BookFilter(filters.FilterSet):
    category = filters.CharFilter(
        field_name="category__slug",
        help_text="Category slug.",
    )
    author = filters.CharFilter(lookup_expr="icontains")
    min_price = filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = filters.NumberFilter(field_name="price", lookup_expr="lte")
    in_stock = filters.BooleanFilter(
        method="filter_in_stock",
        help_text="true: only books in stock, false: only sold out books.",
    )

    class Meta:
        model = Book
        fields = ["category", "author", "min_price", "max_price", "in_stock"]

    def filter_in_stock(self, queryset, name, value):
        return queryset.filter(stock__gt=0) if value else queryset.filter(stock=0)


class OrderFilter(filters.FilterSet):
    created_after = filters.DateFilter(
        field_name="created_at", lookup_expr="date__gte"
    )
    created_before = filters.DateFilter(
        field_name="created_at", lookup_expr="date__lte"
    )

    class Meta:
        model = Order
        fields = ["status", "created_after", "created_before"]
