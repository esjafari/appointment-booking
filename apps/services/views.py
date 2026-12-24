"""Class-based views for services."""

from django.core.cache import cache
from django.db import transaction
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsOwnerOrAdmin
from apps.businesses.models import Business
from apps.services.models import Service
from apps.services.permissions import IsServiceOwnerOrAdmin
from apps.services.serializers import ServiceSerializer
from apps.common.messages import (
    PERMISSION_DENIED,
    SERVICE_NOT_FOUND,
    SERVICE_SUMMARY,
    SERVICE_DESCRIPTION,
)

from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
)


@extend_schema_view(
    list=extend_schema(tags=["Service"], summary=SERVICE_SUMMARY, description=SERVICE_DESCRIPTION, parameters=[
        OpenApiParameter(name="business", location=OpenApiParameter.QUERY, required=False, type=int),
        OpenApiParameter(name="include_inactive", location=OpenApiParameter.QUERY, required=False, type=bool),
        OpenApiParameter(name="ordering", location=OpenApiParameter.QUERY, required=False, type=str),
    ], responses={200: ServiceSerializer}),
    retrieve=extend_schema(tags=["Service"], summary=SERVICE_SUMMARY, description=SERVICE_DESCRIPTION, responses={200: ServiceSerializer}),
    create=extend_schema(tags=["Service"], summary=SERVICE_SUMMARY, description=SERVICE_DESCRIPTION, request=ServiceSerializer, responses={201: ServiceSerializer}),
    update=extend_schema(tags=["Service"], summary=SERVICE_SUMMARY, description=SERVICE_DESCRIPTION, request=ServiceSerializer, responses={200: ServiceSerializer}),
    partial_update=extend_schema(tags=["Service"], summary=SERVICE_SUMMARY, description=SERVICE_DESCRIPTION, request=ServiceSerializer, responses={200: ServiceSerializer}),
    destroy=extend_schema(tags=["Service"], summary=SERVICE_SUMMARY, description=SERVICE_DESCRIPTION, responses={204: None}),
)
class ServiceViewSet(viewsets.ModelViewSet):
    serializer_class = ServiceSerializer
    queryset = Service.objects.all()
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ["business"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]
        if self.action == "create":
            return [IsAuthenticated(), IsOwnerOrAdmin()]
        if self.action in ("update", "partial_update", "destroy"):
            return [IsAuthenticated(), IsServiceOwnerOrAdmin()]
        return [IsAuthenticated()]

    def get_queryset(self):
        qs = Service.objects.all()
        if self.action != "list":
            return qs
        business_id = self.request.query_params.get("business")
        include_inactive = self.request.query_params.get("include_inactive") == "true"
        if business_id:
            qs = qs.filter(business_id=business_id)
        can_include_inactive = False
        if include_inactive and business_id:
            try:
                business = Business.objects.get(pk=business_id)
            except (Business.DoesNotExist, ValueError):
                business = None
            if business is not None:
                user = self.request.user
                if user.is_authenticated and (
                    getattr(user, "is_staff", False) or business.owner == user
                ):
                    can_include_inactive = True
        if not can_include_inactive:
            qs = qs.filter(is_active=True)
        return qs

    def get_object(self):
        try:
            obj = super().get_object()
        except NotFound:
            raise NotFound(detail=SERVICE_NOT_FOUND)
        if self.action == "retrieve":
            user = self.request.user
            is_owner_or_admin = bool(
                user.is_authenticated
                and (
                    getattr(user, "is_staff", False)
                    or getattr(obj.business, "owner", None) == user
                )
            )
            if not obj.is_active and not is_owner_or_admin:
                raise NotFound(detail=SERVICE_NOT_FOUND)
        return obj

    def _is_cacheable(self, request):
        business_id = request.query_params.get("business")
        if not business_id:
            return False
        if request.query_params.get("include_inactive") == "true":
            return False
        if request.query_params.get("ordering"):
            return False
        page = request.query_params.get("page", "1")
        if page != "1":
            return False
        return True

    def list(self, request, *args, **kwargs):
        cacheable = self._is_cacheable(request)
        business_id = request.query_params.get("business")
        cache_key = f"services:list:{business_id}" if business_id else None
        if cacheable and cache_key:
            cached = cache.get(cache_key)
            if cached is not None:
                return Response(cached)
        response = super().list(request, *args, **kwargs)
        if cacheable and cache_key and getattr(response, "status_code", None) == 200:
            cache.set(cache_key, response.data, 300)
        return response

    def perform_create(self, serializer):
        business = serializer.validated_data["business"]
        user = self.request.user
        if not (getattr(user, "is_staff", False) or business.owner == user):
            raise PermissionDenied(detail=PERMISSION_DENIED)
        with transaction.atomic():
            serializer.save()
            transaction.on_commit(
                lambda: cache.delete(f"services:list:{business.pk}")
            )

    def perform_update(self, serializer):
        instance = serializer.instance
        business = instance.business
        with transaction.atomic():
            serializer.save()
            transaction.on_commit(
                lambda: cache.delete(f"services:list:{business.pk}")
            )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        business = instance.business
        with transaction.atomic():
            instance.is_active = False
            instance.save(update_fields=["is_active", "updated_at"])
            transaction.on_commit(
                lambda: cache.delete(f"services:list:{business.pk}")
            )
        return Response(status=status.HTTP_204_NO_CONTENT)