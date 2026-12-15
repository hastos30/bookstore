from django.db.models import Count, Q
from django.http import Http404, JsonResponse

from .models import Book, Category


async def async_book_list(request):
    """Return up to 50 books as JSON, with the same filters as the catalogue.

    GET parameters:
        search: Case-insensitive match against the title or the author.
        category: Category slug to filter by.
        availability: "in_stock" shows only books with stock > 0.

    Returns:
        JsonResponse: {"books": [{"id", "title", "author", "price",
        "stock", "category"}, ...]}. Prices are strings ("450.00") so
        that no precision is lost in JSON.
    """
    search = request.GET.get("search", "").strip()
    category = request.GET.get("category", "").strip()
    availability = request.GET.get("availability", "")

    queryset = Book.objects.all()

    if search:
        queryset = queryset.filter(
            Q(title__icontains=search)
            | Q(author__icontains=search)
        )

    if category:
        queryset = queryset.filter(category__slug=category)

    if availability == "in_stock":
        queryset = queryset.filter(stock__gt=0)

    queryset = (
        queryset.order_by("title", "pk")
        .values(
            "id",
            "title",
            "author",
            "price",
            "stock",
            "category__name",
        )[:50]
    )

    books = []

    async for book in queryset:
        books.append({
            "id": book["id"],
            "title": book["title"],
            "author": book["author"],
            "price": str(book["price"]),
            "stock": book["stock"],
            "category": book["category__name"],
        })

    return JsonResponse({"books": books})


async def async_book_detail(request, pk):
    """Return one book as JSON using an asynchronous database query.

    Args:
        pk: Primary key of the book.

    Returns:
        JsonResponse with the book fields, including "description".

    Raises:
        Http404: If the book does not exist.
    """
    try:
        book = await Book.objects.values(
            "id",
            "title",
            "author",
            "price",
            "description",
            "stock",
            "category__name",
        ).aget(pk=pk)
    except Book.DoesNotExist:
        raise Http404("Book not found")

    return JsonResponse({
        "id": book["id"],
        "title": book["title"],
        "author": book["author"],
        "price": str(book["price"]),
        "description": book["description"],
        "stock": book["stock"],
        "category": book["category__name"],
    })


async def async_category_stats(request):
    """Return every category with the number of its books as JSON.

    The count is calculated in the database with annotate(Count(...)),
    so categories without books are included with book_count = 0.

    Returns:
        JsonResponse: {"categories": [{"id", "name", "slug", "book_count"}, ...]}
    """
    queryset = (
        Category.objects
        .annotate(book_count=Count("books"))
        .values("id", "name", "slug", "book_count")
        .order_by("name")
    )

    categories = []

    async for category in queryset:
        categories.append(category)

    return JsonResponse({"categories": categories})
