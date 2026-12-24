"""URL routes for the businesses app."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import AdminBusinessViewSet, BusinessViewSet, CategoryViewSet

router = DefaultRouter()
router.register(r"businesses", BusinessViewSet, basename="business")
router.register(r"categories", CategoryViewSet, basename="category")
router.register(r"admin/businesses", AdminBusinessViewSet, basename="admin-business")

urlpatterns = [
    path("", include(router.urls)),
]