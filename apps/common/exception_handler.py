"""Custom DRF exception handler for Persian messages."""

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.common.messages import THROTTLED


def custom_exception_handler(exc, context):
    from rest_framework.exceptions import Throttled

    if isinstance(exc, Throttled):
        return Response({"detail": THROTTLED}, status=status.HTTP_429_TOO_MANY_REQUESTS)
    return exception_handler(exc, context)