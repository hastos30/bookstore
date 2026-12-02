from django.contrib import admin

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False

    fields = (
        "book",
        "book_title",
        "price",
        "quantity",
    )

    readonly_fields = fields


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "email",
        "status",
        "total_amount",
        "created_at",
        "paid_at",
    )

    list_filter = (
        "status",
        "created_at",
    )

    search_fields = (
        "id",
        "email",
        "user__username",
        "stripe_session_id",
    )

    readonly_fields = (
        "user",
        "email",
        "status",
        "total_amount",
        "stripe_session_id",
        "created_at",
        "paid_at",
    )

    inlines = [OrderItemInline]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
