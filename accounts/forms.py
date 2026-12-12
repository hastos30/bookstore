from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User
from django.utils.translation import gettext_lazy as _


class CustomUserCreationForm(UserCreationForm):
    email = forms.EmailField(
        required=True,
        label=_("Електронна пошта"),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "password1", "password2")

        labels = {
            "username": _("Ім'я користувача"),
        }

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                _("Користувач із такою електронною поштою вже існує.")
            )

        return email
