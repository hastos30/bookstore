from django import forms


class CartAddBookForm(forms.Form):
    quantity = forms.IntegerField(
        min_value=1,
        max_value=1000,
        initial=1,
        label="Кількість",
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "min": 1,
                "max": 1000,
            }
        ),
    )

    override = forms.BooleanField(
        required=False,
        initial=False,
        widget=forms.HiddenInput,
    )


class OrderCheckoutForm(forms.Form):
    email = forms.EmailField(
        label="Email для підтвердження замовлення",
        widget=forms.EmailInput(
            attrs={
                "class": "form-control",
                "autocomplete": "email",
                "placeholder": "name@example.com",
            }
        ),
    )
