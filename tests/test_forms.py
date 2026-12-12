import pytest

from accounts.forms import CustomUserCreationForm
from orders.forms import CartAddBookForm, OrderCheckoutForm
from tests.factories import UserFactory


def registration_data(**overrides):
    """Return a valid registration payload."""
    data = {
        "username": "new_user",
        "email": "new@example.com",
        "password1": "StrongTestPassword123!",
        "password2": "StrongTestPassword123!",
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
def test_registration_form_valid():
    form = CustomUserCreationForm(data=registration_data())

    assert form.is_valid(), form.errors


@pytest.mark.django_db
def test_registration_normalizes_email():
    form = CustomUserCreationForm(
        data=registration_data(email="  TEST@EXAMPLE.COM  ")
    )

    assert form.is_valid(), form.errors
    assert form.cleaned_data["email"] == "test@example.com"


@pytest.mark.django_db
def test_registration_duplicate_email():
    UserFactory(email="existing@example.com")

    form = CustomUserCreationForm(
        data=registration_data(email="existing@example.com")
    )

    assert not form.is_valid()
    assert "email" in form.errors


@pytest.mark.django_db
def test_registration_duplicate_email_case_insensitive():
    UserFactory(email="existing@example.com")

    form = CustomUserCreationForm(
        data=registration_data(email="EXISTING@EXAMPLE.COM")
    )

    assert not form.is_valid()
    assert "email" in form.errors


@pytest.mark.django_db
def test_registration_invalid_email():
    form = CustomUserCreationForm(
        data=registration_data(email="not-an-email")
    )

    assert not form.is_valid()
    assert "email" in form.errors


@pytest.mark.django_db
def test_registration_missing_email():
    form = CustomUserCreationForm(
        data=registration_data(email="")
    )

    assert not form.is_valid()
    assert "email" in form.errors


@pytest.mark.django_db
def test_registration_password_mismatch():
    form = CustomUserCreationForm(
        data=registration_data(password2="DifferentPassword123!")
    )

    assert not form.is_valid()
    assert "password2" in form.errors


@pytest.mark.django_db
def test_registration_duplicate_username():
    UserFactory(username="new_user")

    form = CustomUserCreationForm(data=registration_data())

    assert not form.is_valid()
    assert "username" in form.errors


def test_cart_quantity_one_is_valid():
    form = CartAddBookForm(data={"quantity": 1})

    assert form.is_valid(), form.errors
    assert form.cleaned_data["quantity"] == 1


def test_cart_quantity_zero_is_invalid():
    form = CartAddBookForm(data={"quantity": 0})

    assert not form.is_valid()
    assert "quantity" in form.errors


def test_cart_quantity_negative_is_invalid():
    form = CartAddBookForm(data={"quantity": -5})

    assert not form.is_valid()
    assert "quantity" in form.errors


def test_cart_quantity_maximum_is_valid():
    form = CartAddBookForm(data={"quantity": 1000})

    assert form.is_valid(), form.errors


def test_cart_quantity_above_maximum_is_invalid():
    form = CartAddBookForm(data={"quantity": 1001})

    assert not form.is_valid()
    assert "quantity" in form.errors


def test_cart_override_enabled():
    form = CartAddBookForm(
        data={"quantity": 3, "override": "on"}
    )

    assert form.is_valid(), form.errors
    assert form.cleaned_data["override"] is True


def test_cart_override_defaults_to_false():
    form = CartAddBookForm(data={"quantity": 3})

    assert form.is_valid(), form.errors
    assert form.cleaned_data["override"] is False


def test_checkout_valid_email():
    form = OrderCheckoutForm(
        data={"email": "customer@example.com"}
    )

    assert form.is_valid(), form.errors


def test_checkout_invalid_email():
    form = OrderCheckoutForm(
        data={"email": "wrong-email"}
    )

    assert not form.is_valid()
    assert "email" in form.errors


def test_checkout_missing_email():
    form = OrderCheckoutForm(data={"email": ""})

    assert not form.is_valid()
    assert "email" in form.errors
