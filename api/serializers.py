from decimal import Decimal

from rest_framework import serializers

from catalog.models import Book, Category
from orders.models import Cart, CartItem, Order, OrderItem
from orders.services import MAX_QUANTITY_PER_BOOK


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug"]


class CategoryDetailSerializer(CategorySerializer):
    """Category with the number of its books, annotated by the view."""

    book_count = serializers.IntegerField(read_only=True, default=0)

    class Meta(CategorySerializer.Meta):
        fields = [*CategorySerializer.Meta.fields, "book_count"]


class BookSerializer(serializers.ModelSerializer):
    """Reads the category as a nested object, writes it as "category_id"."""

    category = CategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.all(),
        source="category",
        write_only=True,
    )

    class Meta:
        model = Book
        fields = [
            "id",
            "title",
            "author",
            "price",
            "description",
            "stock",
            "category",
            "category_id",
        ]
        # Checkout rejects books with a zero price, so the API does not
        # let them into the catalogue.
        extra_kwargs = {"price": {"min_value": Decimal("0.01")}}


class BookShortSerializer(serializers.ModelSerializer):
    class Meta:
        model = Book
        fields = ["id", "title", "author", "price", "stock"]


class CartItemSerializer(serializers.ModelSerializer):
    book = BookShortSerializer(read_only=True)
    cost = serializers.DecimalField(
        source="get_cost", max_digits=12, decimal_places=2, read_only=True
    )

    class Meta:
        model = CartItem
        fields = ["id", "book", "quantity", "cost"]


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total_quantity = serializers.IntegerField(
        source="get_total_quantity", read_only=True
    )
    total_price = serializers.DecimalField(
        source="get_total_price", max_digits=12, decimal_places=2, read_only=True
    )

    class Meta:
        model = Cart
        fields = ["items", "total_quantity", "total_price"]


class CartItemUpdateSerializer(serializers.Serializer):
    quantity = serializers.IntegerField(
        min_value=1, max_value=MAX_QUANTITY_PER_BOOK
    )


class CartItemAddSerializer(serializers.Serializer):
    book_id = serializers.PrimaryKeyRelatedField(
        queryset=Book.objects.all(), source="book"
    )
    quantity = serializers.IntegerField(
        min_value=1, max_value=MAX_QUANTITY_PER_BOOK, default=1
    )


class OrderItemSerializer(serializers.ModelSerializer):
    """Title and price are the values saved at the moment of purchase."""

    cost = serializers.DecimalField(
        source="get_cost", max_digits=12, decimal_places=2, read_only=True
    )

    class Meta:
        model = OrderItem
        fields = ["id", "book", "book_title", "price", "quantity", "cost"]


class OrderSerializer(serializers.ModelSerializer):
    user = serializers.CharField(source="user.username", read_only=True)
    items = OrderItemSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "user",
            "email",
            "status",
            "total_amount",
            "created_at",
            "paid_at",
            "items",
        ]


class OrderCreateSerializer(serializers.Serializer):
    email = serializers.EmailField(
        required=False,
        help_text="Email for the confirmation. Default: the user's email.",
    )
