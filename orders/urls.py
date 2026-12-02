from django.urls import path

from . import payments, views, webhooks

app_name = "orders"

urlpatterns = [
    path(
        "cart/",
        views.cart_detail,
        name="cart_detail",
    ),
    path(
        "cart/add/<int:book_id>/",
        views.cart_add,
        name="cart_add",
    ),
    path(
        "cart/remove/<int:book_id>/",
        views.cart_remove,
        name="cart_remove",
    ),
    path(
        "cart/clear/",
        views.cart_clear,
        name="cart_clear",
    ),
    path(
        "checkout/",
        views.order_create,
        name="order_create",
    ),
    path(
        "stripe/webhook/",
        webhooks.stripe_webhook,
        name="stripe_webhook",
    ),
    path(
        "<int:order_id>/pay/",
        payments.create_checkout_session,
        name="order_pay",
    ),
    path(
        "<int:order_id>/",
        views.order_detail,
        name="order_detail",
    ),
]
