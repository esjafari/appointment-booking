"""Permission classes for the services app."""

from rest_framework.permissions import BasePermission

from apps.common.messages import PERMISSION_DENIED


class IsServiceOwnerOrAdmin(BasePermission):
    message = PERMISSION_DENIED

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(user and getattr(user, "is_authenticated", False))

    def has_object_permission(self, request, view, obj):
        user = getattr(request, "user", None)
        if not (user and getattr(user, "is_authenticated", False)):
            return False
        owner = getattr(getattr(obj, "business", None), "owner", None)
        return bool(getattr(user, "is_staff", False) or owner == user)