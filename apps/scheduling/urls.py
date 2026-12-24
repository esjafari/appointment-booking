"""URL routes for working hours, day-offs and blocked times."""

from django.urls import path

from .views import (
    BlockedTimeDeleteView,
    BlockedTimeListCreateView,
    DayOffDeleteView,
    DayOffListCreateView,
    WorkingHoursView,
)

urlpatterns = [
    path(
        "businesses/<int:business_pk>/working-hours/",
        WorkingHoursView.as_view(),
        name="working-hours",
    ),
    path(
        "businesses/<int:business_pk>/days-off/",
        DayOffListCreateView.as_view(),
        name="days-off-list",
    ),
    path("days-off/<int:pk>/", DayOffDeleteView.as_view(), name="days-off-delete"),
    path(
        "businesses/<int:business_pk>/blocked-times/",
        BlockedTimeListCreateView.as_view(),
        name="blocked-times-list",
    ),
    path(
        "blocked-times/<int:pk>/",
        BlockedTimeDeleteView.as_view(),
        name="blocked-times-delete",
    ),
]