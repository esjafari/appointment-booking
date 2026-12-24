'''Class-based views for appointment slots and appointments.'''

import datetime

from django.core.cache import cache
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiResponse,
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
)

from apps.accounts.permissions import IsAdmin
from apps.businesses.models import Business
from apps.common.jalali import TEHRAN, parse_jalali_date
from apps.common.messages import (
    APPOINTMENT_BOOKING_REQUEST_EXAMPLE,
    APPOINTMENT_BOOKING_RESPONSE_EXAMPLE,
    APPOINTMENT_NOT_FOUND,
    APPOINTMENT_SLOT_NOT_AVAILABLE,
    APPOINTMENT_SUMMARY,
    APPOINTMENT_DESCRIPTION,
    AVAILABILITY_SUMMARY,
    AVAILABILITY_DESCRIPTION,
    ADMIN_SUMMARY,
    SLOT_BEING_BOOKED,
    ADMIN_DESCRIPTION,
    INVALID_JALALI_DATE,
    PERMISSION_DENIED,
    SERVICE_NOT_FOUND,
)
from apps.services.models import Service
from .models import Appointment
from .serializers import (
    AppointmentCreateSerializer,
    AdminStatsSerializer,
    AppointmentSerializer,
    SlotSerializer,
)
from .services import (
    AppointmentSlotNotAvailableError,
    AppointmentStartInPastError,
    book_appointment,
    cancel_appointment,
    complete_appointment,
    confirm_appointment,
    get_appointment_or_404,
    no_show_appointment,
    pay_appointment,
    reject_appointment,
    ServiceNotFoundError,
    SlotBeingBookedError,
    compute_slots,
)


@extend_schema(
    tags=["Availability"],
    summary=AVAILABILITY_SUMMARY,
    description=AVAILABILITY_DESCRIPTION,
    parameters=[
        OpenApiParameter(
            name="date", location=OpenApiParameter.QUERY, required=True, type=str
        ),
    ],
    responses={200: SlotSerializer},
)
class ServiceSlotsView(APIView):
    permission_classes = [AllowAny]
    serializer_class = SlotSerializer

    def get(self, request, id):
        service_pk = id
        date_value = request.query_params.get("date")
        try:
            gregorian_date = parse_jalali_date(date_value)
        except (ValueError, TypeError):
            return Response(
                {"detail": INVALID_JALALI_DATE}, status=status.HTTP_400_BAD_REQUEST
            )

        try:
            service = Service.objects.select_related("business").get(pk=service_pk)
        except (Service.DoesNotExist, ValueError):
            raise NotFound(detail=SERVICE_NOT_FOUND)

        if not service.is_active or service.business.status != Business.Status.APPROVED:
            raise NotFound(detail=SERVICE_NOT_FOUND)

        cache_key = "slots:{}:{}".format(service_pk, gregorian_date.isoformat())
        cached = cache.get(cache_key)
        if cached is not None:
            return Response(cached)

        slots = compute_slots(service, date_value)
        serializer = SlotSerializer(slots, many=True)
        payload = {
            "service_id": service.pk,
            "date": gregorian_date.isoformat(),
            "date_jalali": date_value,
            "slots": serializer.data,
        }
        cache.set(cache_key, payload, 60)
        return Response(payload)


def _resolve_service(service_id):
    try:
        service = Service.objects.select_related("business").get(pk=service_id)
    except (Service.DoesNotExist, ValueError):
        raise NotFound(detail=SERVICE_NOT_FOUND)
    if not service.is_active or service.business.status != Business.Status.APPROVED:
        raise NotFound(detail=SERVICE_NOT_FOUND)
    return service


def _handle_booking_exceptions(exc):
    # Returns (detail, status_code) or None
    from rest_framework.exceptions import APIException

    if isinstance(exc, ServiceNotFoundError):
        return SERVICE_NOT_FOUND, status.HTTP_404_NOT_FOUND
    if isinstance(exc, SlotBeingBookedError):
        return exc.detail, status.HTTP_409_CONFLICT
    if isinstance(exc, (AppointmentSlotNotAvailableError, AppointmentStartInPastError)):
        return exc.detail, status.HTTP_400_BAD_REQUEST
    if isinstance(exc, APIException):
        return exc.detail, exc.status_code
    return None


class AppointmentListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AppointmentSerializer

    @extend_schema(
        operation_id="list_appointments",
        tags=["Appointment"],
        summary=APPOINTMENT_SUMMARY,
        description=APPOINTMENT_DESCRIPTION,
        parameters=[
            OpenApiParameter(name="status", location=OpenApiParameter.QUERY, required=False, type=str),
            OpenApiParameter(name="service", location=OpenApiParameter.QUERY, required=False, type=int),
            OpenApiParameter(name="date", location=OpenApiParameter.QUERY, required=False, type=str),
        ],
        responses={200: AppointmentSerializer},
    )
    def get(self, request):
        user = request.user
        qs = Appointment.objects.select_related("user", "business", "service").all()

        if getattr(user, "is_staff", False):
            pass
        elif getattr(user, "role", None) == "owner":
            qs = qs.filter(business__owner=user)
        else:
            qs = qs.filter(user=user)

        # filters
        status_filter = request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)

        service_filter = request.query_params.get("service")
        if service_filter:
            try:
                qs = qs.filter(service_id=int(service_filter))
            except (ValueError, TypeError):
                pass

        date_filter = request.query_params.get("date")
        if date_filter:
            try:
                gregorian_date = parse_jalali_date(date_filter)
            except (ValueError, TypeError):
                return Response(
                    {"detail": INVALID_JALALI_DATE},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            day_start = datetime.datetime.combine(
                gregorian_date, datetime.time.min, tzinfo=TEHRAN
            )
            day_end = day_start + datetime.timedelta(days=1)
            qs = qs.filter(start_time__gte=day_start, start_time__lt=day_end)

        qs = qs.order_by("-start_time")

        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = AppointmentSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        tags=["Appointment"],
        summary=APPOINTMENT_SUMMARY,
        description=APPOINTMENT_DESCRIPTION,
        request=AppointmentCreateSerializer,
        responses={201: AppointmentSerializer, 400: OpenApiResponse(description=APPOINTMENT_SLOT_NOT_AVAILABLE), 404: OpenApiResponse(description=SERVICE_NOT_FOUND), 409: OpenApiResponse(description=SLOT_BEING_BOOKED)},
        examples=[
            OpenApiExample(
                APPOINTMENT_BOOKING_REQUEST_EXAMPLE,
                value={"service": 5, "start_time": "2026-12-22T09:00:00+03:30", "note": "hi"},
                request_only=True,
            ),
            OpenApiExample(
                APPOINTMENT_BOOKING_RESPONSE_EXAMPLE,
                value={
                    "id": 12,
                    "user": 1,
                    "business": 2,
                    "service": 5,
                    "status": "PENDING",
                    "price": 250000,
                    "duration_minutes": 30,
                    "start_time": "2026-12-22T09:00:00+03:30",
                    "end_time": "2026-12-22T09:30:00+03:30",
                    "start_time_jalali": "1405-10-01 09:00",
                    "end_time_jalali": "1405-10-01 09:30",
                    "date_jalali": "1405-10-01",
                    "payment_deadline": "2026-12-22T09:15:00+03:30",
                    "note": "hi",
                    "cancel_reason": "",
                    "reminder_sent_at": None,
                    "created_at": "2026-12-22T09:00:00+03:30",
                    "updated_at": "2026-12-22T09:00:00+03:30",
                },
                response_only=True,
            ),
        ],
    )
    def post(self, request):
        serializer = AppointmentCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        validated = serializer.validated_data
        service_id = validated["service"]
        start_time = validated["start_time"]
        note = validated.get("note", "") or ""

        try:
            service = _resolve_service(service_id)
        except NotFound:
            raise

        try:
            appointment = book_appointment(
                user=request.user, service=service, start_time=start_time, note=note
            )
        except Exception as exc:  # noqa: BLE001
            mapped = _handle_booking_exceptions(exc)
            if mapped is not None:
                detail, code = mapped
                return Response({"detail": detail}, status=code)
            raise

        out = AppointmentSerializer(appointment).data
        return Response(out, status=status.HTTP_201_CREATED)


class AppointmentDetailView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AppointmentSerializer

    @extend_schema(
        operation_id="retrieve_appointment",
        tags=["Appointment"],
        summary=APPOINTMENT_SUMMARY,
        description=APPOINTMENT_DESCRIPTION,
        responses={200: AppointmentSerializer, 403: OpenApiResponse(description=PERMISSION_DENIED), 404: OpenApiResponse(description=APPOINTMENT_NOT_FOUND)},
    )
    def get(self, request, pk):
        appointment = get_appointment_or_404(pk)
        user = request.user
        allowed = False
        if getattr(user, "is_staff", False):
            allowed = True
        elif appointment.user_id == user.pk:
            allowed = True
        elif appointment.business.owner_id == user.pk:
            allowed = True
        if not allowed:
            raise PermissionDenied(detail=PERMISSION_DENIED)
        return Response(AppointmentSerializer(appointment).data)


class AppointmentPayView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AppointmentSerializer

    @extend_schema(
        tags=["Appointment"],
        summary=APPOINTMENT_SUMMARY,
        description=APPOINTMENT_DESCRIPTION,
        responses={200: AppointmentSerializer},
    )
    def post(self, request, pk):
        appointment = get_appointment_or_404(pk)
        try:
            updated = pay_appointment(appointment, request.user)
        except Exception as exc:  # noqa: BLE001
            mapped = _map_exception(exc)
            if mapped is not None:
                detail, code = mapped
                return Response({"detail": detail}, status=code)
            raise
        return Response(AppointmentSerializer(updated).data, status=status.HTTP_200_OK)


class AppointmentCancelView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AppointmentSerializer

    @extend_schema(
        tags=["Appointment"],
        summary=APPOINTMENT_SUMMARY,
        description=APPOINTMENT_DESCRIPTION,
        responses={200: AppointmentSerializer},
    )
    def post(self, request, pk):
        appointment = get_appointment_or_404(pk)
        cancel_reason = ""
        if isinstance(request.data, dict):
            cancel_reason = request.data.get("cancel_reason", "") or ""
        try:
            updated = cancel_appointment(appointment, request.user, cancel_reason)
        except Exception as exc:  # noqa: BLE001
            mapped = _map_exception(exc)
            if mapped is not None:
                detail, code = mapped
                return Response({"detail": detail}, status=code)
            raise
        return Response(AppointmentSerializer(updated).data, status=status.HTTP_200_OK)


class AppointmentConfirmView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AppointmentSerializer

    @extend_schema(
        tags=["Appointment"],
        summary=APPOINTMENT_SUMMARY,
        description=APPOINTMENT_DESCRIPTION,
        responses={200: AppointmentSerializer},
    )
    def post(self, request, pk):
        appointment = get_appointment_or_404(pk)
        try:
            updated = confirm_appointment(appointment, request.user)
        except Exception as exc:  # noqa: BLE001
            mapped = _map_exception(exc)
            if mapped is not None:
                detail, code = mapped
                return Response({"detail": detail}, status=code)
            raise
        return Response(AppointmentSerializer(updated).data, status=status.HTTP_200_OK)


class AppointmentRejectView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AppointmentSerializer

    @extend_schema(
        tags=["Appointment"],
        summary=APPOINTMENT_SUMMARY,
        description=APPOINTMENT_DESCRIPTION,
        responses={200: AppointmentSerializer},
    )
    def post(self, request, pk):
        appointment = get_appointment_or_404(pk)
        reason = ""
        if isinstance(request.data, dict):
            reason = request.data.get("reason", "") or ""
        try:
            updated = reject_appointment(appointment, request.user, reason)
        except Exception as exc:  # noqa: BLE001
            mapped = _map_exception(exc)
            if mapped is not None:
                detail, code = mapped
                return Response({"detail": detail}, status=code)
            raise
        return Response(AppointmentSerializer(updated).data, status=status.HTTP_200_OK)


class AppointmentCompleteView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AppointmentSerializer

    @extend_schema(
        tags=["Appointment"],
        summary=APPOINTMENT_SUMMARY,
        description=APPOINTMENT_DESCRIPTION,
        responses={200: AppointmentSerializer},
    )
    def post(self, request, pk):
        appointment = get_appointment_or_404(pk)
        try:
            updated = complete_appointment(appointment, request.user)
        except Exception as exc:  # noqa: BLE001
            mapped = _map_exception(exc)
            if mapped is not None:
                detail, code = mapped
                return Response({"detail": detail}, status=code)
            raise
        return Response(AppointmentSerializer(updated).data, status=status.HTTP_200_OK)


class AppointmentNoShowView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AppointmentSerializer

    @extend_schema(
        tags=["Appointment"],
        summary=APPOINTMENT_SUMMARY,
        description=APPOINTMENT_DESCRIPTION,
        responses={200: AppointmentSerializer},
    )
    def post(self, request, pk):
        appointment = get_appointment_or_404(pk)
        try:
            updated = no_show_appointment(appointment, request.user)
        except Exception as exc:  # noqa: BLE001
            mapped = _map_exception(exc)
            if mapped is not None:
                detail, code = mapped
                return Response({"detail": detail}, status=code)
            raise
        return Response(AppointmentSerializer(updated).data, status=status.HTTP_200_OK)


def _map_exception(exc):
    from rest_framework.exceptions import APIException

    if isinstance(exc, PermissionDenied):
        return PERMISSION_DENIED, status.HTTP_403_FORBIDDEN
    # our custom and DRF exceptions
    if isinstance(exc, ServiceNotFoundError):
        return SERVICE_NOT_FOUND, status.HTTP_404_NOT_FOUND
    if isinstance(exc, SlotBeingBookedError):
        return str(exc.detail), status.HTTP_409_CONFLICT
    # generic APIException handling
    if isinstance(exc, APIException):
        code = getattr(exc, "status_code", 400)
        return str(exc.detail), code
    return None


class AdminAppointmentListView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]
    serializer_class = AppointmentSerializer

    @extend_schema(
        tags=["Admin"],
        summary=ADMIN_SUMMARY,
        description=ADMIN_DESCRIPTION,
        parameters=[
            OpenApiParameter(name="status", location=OpenApiParameter.QUERY, required=False, type=str),
            OpenApiParameter(name="service", location=OpenApiParameter.QUERY, required=False, type=int),
            OpenApiParameter(name="date", location=OpenApiParameter.QUERY, required=False, type=str),
        ],
        responses={200: AppointmentSerializer},
    )
    def get(self, request):
        qs = Appointment.objects.select_related("user", "business", "service").all()

        status_filter = request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)

        service_filter = request.query_params.get("service")
        if service_filter:
            try:
                qs = qs.filter(service_id=int(service_filter))
            except (ValueError, TypeError):
                pass

        date_filter = request.query_params.get("date")
        if date_filter:
            try:
                gregorian_date = parse_jalali_date(date_filter)
            except (ValueError, TypeError):
                return Response(
                    {"detail": INVALID_JALALI_DATE},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            day_start = datetime.datetime.combine(
                gregorian_date, datetime.time.min, tzinfo=TEHRAN
            )
            day_end = day_start + datetime.timedelta(days=1)
            qs = qs.filter(start_time__gte=day_start, start_time__lt=day_end)

        qs = qs.order_by("-start_time")

        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(qs, request)
        serializer = AppointmentSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class AdminStatsView(APIView):
    permission_classes = [IsAuthenticated, IsAdmin]
    serializer_class = AdminStatsSerializer

    @extend_schema(
        tags=["Admin"],
        summary=ADMIN_SUMMARY,
        description=ADMIN_DESCRIPTION,
        responses={200: AdminStatsSerializer},
    )
    def get(self, request):
        from django.contrib.auth import get_user_model

        User = get_user_model()

        business_statuses = {}
        for value in ("pending", "approved", "rejected", "inactive"):
            business_statuses[value] = Business.objects.filter(status=value).count()

        appointment_statuses = {}
        for value in (
            "PENDING",
            "CONFIRMED",
            "REJECTED",
            "CANCELLED",
            "COMPLETED",
            "NO_SHOW",
        ):
            appointment_statuses[value] = Appointment.objects.filter(status=value).count()

        today = timezone.now().astimezone(TEHRAN).date()
        day_start = datetime.datetime.combine(today, datetime.time.min, tzinfo=TEHRAN)
        day_end = day_start + datetime.timedelta(days=1)
        appointments_today = Appointment.objects.filter(
            start_time__gte=day_start, start_time__lt=day_end
        ).count()

        data = {
            "users_count": User.objects.count(),
            "businesses_by_status": business_statuses,
            "appointments_by_status": appointment_statuses,
            "appointments_today": appointments_today,
        }
        return Response(data)
