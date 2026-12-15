from django.contrib.auth import login
from django.contrib.auth.models import Group
from django.db import transaction
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.views.generic import CreateView

from .forms import CustomUserCreationForm


class RegisterView(CreateView):
    """Sign-up page for new customers.

    After a successful registration the user is added to the
    "Customers" group and logged in automatically. Logged-in users
    are redirected to the catalogue instead of seeing the form.
    """

    form_class = CustomUserCreationForm
    template_name = "accounts/register.html"
    success_url = reverse_lazy("catalog:book_list")

    def dispatch(self, request, *args, **kwargs):
        """Redirect users who are already logged in to the catalogue."""
        if request.user.is_authenticated:
            return redirect("catalog:book_list")

        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        """Create the user, add them to "Customers" and log them in.

        User creation and the group assignment run in one transaction,
        so a user never ends up without a group.
        """
        with transaction.atomic():
            response = super().form_valid(form)

            customers_group, _ = Group.objects.get_or_create(name="Customers")

            self.object.groups.add(customers_group)

        login(
            self.request,
            self.object,
            backend="django.contrib.auth.backends.ModelBackend",
        )

        return response
