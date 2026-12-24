"""Class-based views for businesses, categories and admin business management."""

from django.core.cache import cache
from django.db import transaction
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from apps.accounts.permissions import IsAdmin, IsOwner, IsOwnerOrAdmin
from apps.businesses.models import Business, Category
from apps.businesses.permissions import IsBusinessOwnerOrAdmin
from apps.businesses.serializers import BusinessSerializer, CategorySerializer
from apps.common.messages import (
    ADMIN_SUMMARY,
    ADMIN_DESCRIPTION,
    BUSINESS_SUMMARY,
    BUSINESS_DESCRIPTION,
    BUSINESS_NOT_FOUND,
    CATEGORY_NOT_FOUND,
)

from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
)

BUSINESS_LIST_CACHE_KEY = "businesses:list"


@extend_schema_view(
    list=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, parameters=[
        OpenApiParameter(name="category", location=OpenApiParameter.QUERY, required=False, type=int),
        OpenApiParameter(name="kind", location=OpenApiParameter.QUERY, required=False, type=str),
        OpenApiParameter(name="search", location=OpenApiParameter.QUERY, required=False, type=str),
        OpenApiParameter(name="ordering", location=OpenApiParameter.QUERY, required=False, type=str),
    ], responses={200: BusinessSerializer}),
    retrieve=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, responses={200: BusinessSerializer}),
    create=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, request=BusinessSerializer, responses={201: BusinessSerializer}),
    update=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, request=BusinessSerializer, responses={200: BusinessSerializer}),
    partial_update=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, request=BusinessSerializer, responses={200: BusinessSerializer}),
    destroy=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, responses={204: None}),
)
class BusinessViewSet(viewsets.ModelViewSet):
    serializer_class = BusinessSerializer
    queryset = Business.objects.all()
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["category", "kind"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]
        if self.action == "create":
            return [IsAuthenticated(), IsOwnerOrAdmin()]
        if self.action in ("update", "partial_update", "destroy"):
            return [IsAuthenticated(), IsBusinessOwnerOrAdmin()]
        if self.action == "mine":
            return [IsAuthenticated(), IsOwner()]
        return [IsAuthenticated()]

    def get_queryset(self):
        if self.action == "mine":
            return Business.objects.filter(owner=self.request.user)
        if self.action == "list":
            return Business.objects.filter(status=Business.Status.APPROVED)
        return Business.objects.all()

    def get_object(self):
        try:
            obj = super().get_object()
        except NotFound:
            raise NotFound(detail=BUSINESS_NOT_FOUND)
        if self.action == "retrieve":
            user = self.request.user
            is_owner_or_admin = bool(
                user.is_authenticated and (obj.owner == user or getattr(user, "is_staff", False))
            )
            if obj.status != Business.Status.APPROVED and not is_owner_or_admin:
                raise NotFound(detail=BUSINESS_NOT_FOUND)
        return obj

    def _is_cacheable(self, request):
        if request.query_params.get("search"):
            return False
        if request.query_params.get("category"):
            return False
        if request.query_params.get("kind"):
            return False
        if request.query_params.get("ordering"):
            return False
        page = request.query_params.get("page", "1")
        if page != "1":
            return False
        return True

    def list(self, request, *args, **kwargs):
        cacheable = self._is_cacheable(request)
        if cacheable:
            cached = cache.get(BUSINESS_LIST_CACHE_KEY)
            if cached is not None:
                return Response(cached)
        response = super().list(request, *args, **kwargs)
        if cacheable and getattr(response, "status_code", None) == 200:
            cache.set(BUSINESS_LIST_CACHE_KEY, response.data, 300)
        return response

    def perform_create(self, serializer):
        with transaction.atomic():
            serializer.save(owner=self.request.user, status=Business.Status.PENDING)
            transaction.on_commit(lambda: cache.delete(BUSINESS_LIST_CACHE_KEY))

    def perform_update(self, serializer):
        with transaction.atomic():
            serializer.save()
            transaction.on_commit(lambda: cache.delete(BUSINESS_LIST_CACHE_KEY))

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        with transaction.atomic():
            instance.status = Business.Status.INACTIVE
            instance.save(update_fields=["status", "updated_at"])
            transaction.on_commit(lambda: cache.delete(BUSINESS_LIST_CACHE_KEY))
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, responses={200: BusinessSerializer})
    @action(detail=False, methods=["get"], url_path="mine")
    def mine(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


@extend_schema_view(
    list=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, responses={200: CategorySerializer}),
    retrieve=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, responses={200: CategorySerializer}),
    create=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, request=CategorySerializer, responses={201: CategorySerializer}),
    update=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, request=CategorySerializer, responses={200: CategorySerializer}),
    partial_update=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, request=CategorySerializer, responses={200: CategorySerializer}),
    destroy=extend_schema(tags=["Business"], summary=BUSINESS_SUMMARY, description=BUSINESS_DESCRIPTION, responses={204: None}),
)
class CategoryViewSet(viewsets.ModelViewSet):
    serializer_class = CategorySerializer
    queryset = Category.objects.all()

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [AllowAny()]
        return [IsAuthenticated(), IsAdmin()]

    def get_queryset(self):
        if self.action == "list":
            return Category.objects.filter(is_active=True)
        return Category.objects.all()

    def get_object(self):
        try:
            return super().get_object()
        except NotFound:
            raise NotFound(detail=CATEGORY_NOT_FOUND)


@extend_schema_view(
    list=extend_schema(tags=["Admin"], summary=ADMIN_SUMMARY, description=ADMIN_DESCRIPTION, parameters=[
        OpenApiParameter(name="status", location=OpenApiParameter.QUERY, required=False, type=str),
        OpenApiParameter(name="category", location=OpenApiParameter.QUERY, required=False, type=int),
        OpenApiParameter(name="kind", location=OpenApiParameter.QUERY, required=False, type=str),
        OpenApiParameter(name="search", location=OpenApiParameter.QUERY, required=False, type=str),
        OpenApiParameter(name="ordering", location=OpenApiParameter.QUERY, required=False, type=str),
    ], responses={200: BusinessSerializer}),
    retrieve=extend_schema(tags=["Admin"], summary=ADMIN_SUMMARY, description=ADMIN_DESCRIPTION, responses={200: BusinessSerializer}),
)
class AdminBusinessViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = BusinessSerializer
    queryset = Business.objects.all()
    permission_classes = [IsAuthenticated, IsAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "category", "kind"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]
    ordering = ["name"]

    def get_object(self):
        try:
            return super().get_object()
        except NotFound:
            raise NotFound(detail=BUSINESS_NOT_FOUND)

    @extend_schema(tags=["Admin"], summary=ADMIN_SUMMARY, description=ADMIN_DESCRIPTION, responses={200: BusinessSerializer})
    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        obj = self.get_object()
        with transaction.atomic():
            obj.status = Business.Status.APPROVED
            obj.save(update_fields=["status", "updated_at"])
            transaction.on_commit(lambda: cache.delete(BUSINESS_LIST_CACHE_KEY))
        return Response(BusinessSerializer(obj).data, status=status.HTTP_200_OK)

    @extend_schema(tags=["Admin"], summary=ADMIN_SUMMARY, description=ADMIN_DESCRIPTION, responses={200: BusinessSerializer})
    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, pk=None):
        obj = self.get_object()
        with transaction.atomic():
            obj.status = Business.Status.REJECTED
            obj.save(update_fields=["status", "updated_at"])
            transaction.on_commit(lambda: cache.delete(BUSINESS_LIST_CACHE_KEY))
        return Response(BusinessSerializer(obj).data, status=status.HTTP_200_OK)

    @extend_schema(tags=["Admin"], summary=ADMIN_SUMMARY, description=ADMIN_DESCRIPTION, responses={200: BusinessSerializer})
    @action(detail=True, methods=["post"], url_path="deactivate")
    def deactivate(self, request, pk=None):
        obj = self.get_object()
        with transaction.atomic():
            obj.status = Business.Status.INACTIVE
            obj.save(update_fields=["status", "updated_at"])
            transaction.on_commit(lambda: cache.delete(BUSINESS_LIST_CACHE_KEY))
        return Response(BusinessSerializer(obj).data, status=status.HTTP_200_OK)