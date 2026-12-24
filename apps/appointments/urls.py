'''URL routes for appointment slots and appointments.'''

from django.urls import path

from .views import (
    AdminAppointmentListView,
    AdminStatsView,
    AppointmentCancelView,
    AppointmentCompleteView,
    AppointmentConfirmView,
    AppointmentDetailView,
    AppointmentListCreateView,
    AppointmentNoShowView,
    AppointmentPayView,
    AppointmentRejectView,
    ServiceSlotsView,
)

urlpatterns = [
    path(
        "services/<int:id>/slots/",
        ServiceSlotsView.as_view(),
        name="service-slots",
    ),
    path(
        "appointments/",
        AppointmentListCreateView.as_view(),
        name="appointment-list",
    ),
    path(
        "appointments/<int:pk>/",
        AppointmentDetailView.as_view(),
        name="appointment-detail",
    ),
    path(
        "appointments/<int:pk>/pay/",
        AppointmentPayView.as_view(),
        name="appointment-pay",
    ),
    path(
        "appointments/<int:pk>/cancel/",
        AppointmentCancelView.as_view(),
        name="appointment-cancel",
    ),
    path(
        "appointments/<int:pk>/confirm/",
        AppointmentConfirmView.as_view(),
        name="appointment-confirm",
    ),
    path(
        "appointments/<int:pk>/reject/",
        AppointmentRejectView.as_view(),
        name="appointment-reject",
    ),
    path(
        "appointments/<int:pk>/complete/",
        AppointmentCompleteView.as_view(),
        name="appointment-complete",
    ),
    path(
        "appointments/<int:pk>/no-show/",
        AppointmentNoShowView.as_view(),
        name="appointment-no-show",
    ),
    path(
        "admin/appointments/",
        AdminAppointmentListView.as_view(),
        name="admin-appointment-list",
    ),
    path(
        "admin/stats/",
        AdminStatsView.as_view(),
        name="admin-stats",
    ),
]
