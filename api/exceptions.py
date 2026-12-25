from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException


class Conflict(APIException):
    """409: the request is valid, but the object's current state forbids it."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = _("Об'єкт використовується, тому його не можна видалити.")
    default_code = "conflict"
