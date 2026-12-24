"""Permission classes for the businesses app."""

from rest_framework.permissions import BasePermission

from apps.common.messages import PERMISSION_DENIED


class IsBusinessOwnerOrAdmin(BasePermission):
    message = PERMISSION_DENIED

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(user and getattr(user, "is_authenticated", False))

    def has_object_permission(self, request, view, obj):
        user = getattr(request, "user", None)
        if not (user and getattr(user, "is_authenticated", False)):
            return False
        return bool(getattr(user, "is_staff", False) or getattr(obj, "owner", None) == user)