from django.db.models import Count, ProtectedError
from django.utils.translation import gettext as _
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.helpers import forced_singular_serializer
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.filters import SearchFilter
from rest_framework.permissions import (
    AllowAny,
    DjangoModelPermissionsOrAnonReadOnly,
    IsAdminUser,
    IsAuthenticated,
)
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.views import TokenObtainPairView

from catalog.models import Book, Category
from orders.models import Cart, CartItem, Order
from orders.services import (
    CartError,
    OrderCancelError,
    OrderCreationError,
    add_book_to_cart,
    cancel_order,
    create_order_from_user_cart,
    set_cart_item_quantity,
)

from .exceptions import Conflict
from .filters import BookFilter, OrderFilter, StableOrderingFilter
from .permissions import IsOwnerOrReadOnly
from .serializers import (
    BookSerializer,
    CartItemAddSerializer,
    CartItemSerializer,
    CartItemUpdateSerializer,
    CartSerializer,
    CategoryDetailSerializer,
    OrderCreateSerializer,
    OrderSerializer,
)


class LoginView(TokenObtainPairView):
    """Exchange a username and password for an access and a refresh token.

    Limited to 5 attempts per minute from one IP to slow down password guessing.
    """

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class ProtectedDestroyMixin:
    """Return 409 instead of 500 when other objects still use this one."""

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError as error:
            raise Conflict() from error


class BookViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    """Books of the catalogue.

    Everyone can read. Writing requires the same permissions as on the
    website: Managers can add and change books, Administrators can also
    delete them.
    """

    queryset = Book.objects.select_related("category")
    serializer_class = BookSerializer
    permission_classes = [DjangoModelPermissionsOrAnonReadOnly]
    filter_backends = [DjangoFilterBackend, SearchFilter, StableOrderingFilter]
    filterset_class = BookFilter
    search_fields = ["title", "author"]
    ordering_fields = ["title", "author", "price"]
    ordering = ["title"]


class CategoryViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    """Book categories. Everyone can read, only staff users can write."""

    queryset = Category.objects.annotate(book_count=Count("books")).order_by("name")
    serializer_class = CategoryDetailSerializer
    filter_backends = [SearchFilter]
    search_fields = ["name"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]

        return [IsAdminUser()]


@extend_schema_view(
    create=extend_schema(
        request=OrderCreateSerializer, responses={201: OrderSerializer}
    ),
)
class OrderViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Orders of the current user.

    Staff users can read the orders of all customers, but only the owner
    can cancel an order. Orders have no update or delete: they are financial
    documents, and "paid" is set only by the Stripe webhook.
    """

    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated, IsOwnerOrReadOnly]
    filterset_class = OrderFilter

    def get_queryset(self):
        # The schema generator calls this method without a real user.
        if getattr(self, "swagger_fake_view", False):
            return Order.objects.none()

        queryset = (
            Order.objects.select_related("user")
            .prefetch_related("items")
            .order_by("-created_at", "-pk")
        )

        if self.request.user.is_staff:
            return queryset

        # Orders of other customers return 404, so their IDs are not revealed.
        return queryset.filter(user=self.request.user)

    def create(self, request):
        """Turn the cart into an order and empty the cart."""
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data.get("email") or request.user.email

        if not email:
            raise ValidationError({"email": [_("Вкажіть email для замовлення.")]})

        try:
            order = create_order_from_user_cart(user=request.user, email=email)
        except OrderCreationError as error:
            raise ValidationError({"detail": str(error)}) from error

        return Response(
            self.get_serializer(order).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        """Cancel a pending order whose payment has not been started."""
        order = self.get_object()

        try:
            order = cancel_order(order_id=order.pk)
        except OrderCancelError as error:
            raise Conflict(str(error)) from error

        return Response(self.get_serializer(order).data)


class CartViewSet(viewsets.GenericViewSet):
    """The cart of the current user. Every user has exactly one cart."""

    serializer_class = CartSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None
    filter_backends = []

    @extend_schema(responses=forced_singular_serializer(CartSerializer))
    def list(self, request):
        """Return the cart with its items and total price."""
        cart, _created = Cart.objects.prefetch_related("items__book").get_or_create(
            user=request.user
        )

        return Response(self.get_serializer(cart).data)

    @extend_schema(responses={204: None})
    @action(detail=False, methods=["delete"])
    def clear(self, request):
        """Remove all items from the cart."""
        CartItem.objects.filter(cart__user=request.user).delete()

        return Response(status=status.HTTP_204_NO_CONTENT)


class CartItemViewSet(mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Items in the cart of the current user. Read them with GET /api/cart/."""

    serializer_class = CartItemSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = []

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return CartItem.objects.none()

        return CartItem.objects.filter(cart__user=self.request.user).select_related(
            "book"
        )

    @extend_schema(
        request=CartItemAddSerializer,
        responses={200: CartItemSerializer, 201: CartItemSerializer},
    )
    def create(self, request):
        """Add a book to the cart.

        Returns 201 for a new item. If the book is already in the cart,
        increases its quantity and returns 200.
        """
        serializer = CartItemAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            item, created = add_book_to_cart(
                user=request.user, **serializer.validated_data
            )
        except CartError as error:
            raise ValidationError({"quantity": [str(error)]}) from error

        return Response(
            self.get_serializer(item).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    @extend_schema(request=CartItemUpdateSerializer, responses=CartItemSerializer)
    def partial_update(self, request, pk=None):
        """Replace the quantity of an item."""
        item = self.get_object()
        serializer = CartItemUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            set_cart_item_quantity(item=item, **serializer.validated_data)
        except CartError as error:
            raise ValidationError({"quantity": [str(error)]}) from error

        return Response(self.get_serializer(item).data)
