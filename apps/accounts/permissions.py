"""Role-based permission classes for the accounts app."""

from rest_framework.permissions import BasePermission

from apps.common.messages import PERMISSION_DENIED


class IsAdmin(BasePermission):
    message = PERMISSION_DENIED

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(user and getattr(user, "is_authenticated", False) and getattr(user, "is_staff", False))


class IsOwner(BasePermission):
    message = PERMISSION_DENIED

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(
            user
            and getattr(user, "is_authenticated", False)
            and getattr(user, "role", None) == "owner"
        )


class IsCustomer(BasePermission):
    message = PERMISSION_DENIED

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        return bool(
            user
            and getattr(user, "is_authenticated", False)
            and getattr(user, "role", None) == "customer"
        )


class IsOwnerOrAdmin(BasePermission):
    message = PERMISSION_DENIED

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if not (user and getattr(user, "is_authenticated", False)):
            return False
        return getattr(user, "role", None) == "owner" or getattr(user, "is_staff", False)