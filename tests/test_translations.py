import pytest
from django.utils.translation import gettext, override


# Generated with AI (translation fix follow-up, see AI_REVIEW.md)
@pytest.mark.parametrize(
    ("ukrainian", "english"),
    [
        ("Кошик порожній.", "Your cart is empty."),
        ("Кошик очищено.", "Your cart has been cleared."),
        ("Недостатньо книг на складі.", "Not enough copies in stock."),
        ("У замовленні немає товарів.", "The order has no items."),
        ("Сума замовлення не збігається.", "The order total does not match."),
    ],
)
def test_cart_and_order_messages_are_translated_to_english(ukrainian, english):
    with override("en"):
        assert gettext(ukrainian) == english


# Generated with AI (translation fix follow-up, see AI_REVIEW.md)
def test_added_to_cart_message_keeps_title_placeholder():
    with override("en"):
        message = gettext("Книгу «%(title)s» додано до кошика.") % {"title": "Kobzar"}

    assert message == "“Kobzar” has been added to your cart."
