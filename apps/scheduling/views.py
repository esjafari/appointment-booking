"""Class-based views for working hours, day-offs and blocked times."""

from django.core.cache import cache
from django.db import transaction
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsOwnerOrAdmin
from apps.businesses.models import Business
from apps.common.jalali import TEHRAN, format_jalali_date, parse_jalali_date
from apps.common.messages import (
    BLOCKED_TIME_NOT_FOUND,
    BUSINESS_NOT_FOUND,
    DAY_OFF_ALREADY_EXISTS,
    DAY_OFF_NOT_FOUND,
    INVALID_JALALI_DATE,
    INVALID_TIME_RANGE,
    PERMISSION_DENIED,
    SCHEDULING_SUMMARY,
    SCHEDULING_DESCRIPTION,
    WORKING_HOURS_OVERLAP,
)

from drf_spectacular.utils import OpenApiParameter, extend_schema
from apps.services.models import Service
from .models import BlockedTime, DayOff, WorkingHour
from .serializers import (
    BlockedTimeSerializer,
    DayOffSerializer,
    WorkingHourSerializer,
)


def _get_business(business_pk):
    try:
        return Business.objects.get(pk=business_pk)
    except (Business.DoesNotExist, ValueError):
        raise NotFound(detail=BUSINESS_NOT_FOUND)


def _is_owner_or_admin(user, business):
    if not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_staff", False):
        return True
    return getattr(business, "owner", None) == user


def _invalidate_slot_cache(business):
    for service in Service.objects.filter(business=business):
        cache.delete_pattern(f"slots:{service.pk}:*")


def _schedule_invalidation(business):
    transaction.on_commit(lambda: _invalidate_slot_cache(business))


class WorkingHoursView(APIView):
    serializer_class = WorkingHourSerializer
    @extend_schema(
        tags=["Scheduling"],
        summary=SCHEDULING_SUMMARY,
        description=SCHEDULING_DESCRIPTION,
        responses={200: None},
    )
    def get(self, request, business_pk):
        business = _get_business(business_pk)
        qs = WorkingHour.objects.filter(business=business).order_by(
            "weekday", "start_time"
        )
        data = [
            {
                "weekday": wh.weekday,
                "start_time": wh.start_time.strftime("%H:%M:%S"),
                "end_time": wh.end_time.strftime("%H:%M:%S"),
            }
            for wh in qs
        ]
        return Response({"working_hours": data})

    @extend_schema(
        tags=["Scheduling"],
        summary=SCHEDULING_SUMMARY,
        description=SCHEDULING_DESCRIPTION,
        responses={200: None},
    )
    def put(self, request, business_pk):
        business = _get_business(business_pk)
        user = request.user
        if not _is_owner_or_admin(user, business):
            raise PermissionDenied(detail=PERMISSION_DENIED)

        raw = request.data
        if isinstance(raw, list):
            items = raw
        elif isinstance(raw, dict):
            items = raw.get("working_hours") or []
        else:
            items = []

        validated_items = []
        for item in items:
            s = WorkingHourSerializer(data=item)
            if not s.is_valid():
                return Response(
                    {"detail": INVALID_TIME_RANGE}, status=status.HTTP_400_BAD_REQUEST
                )
            validated_items.append(s.validated_data)

        # weekday range check (serializer already) and range check (serializer already)
        # overlap check
        by_day = {}
        for vi in validated_items:
            by_day.setdefault(vi["weekday"], []).append(vi)
        for day, ranges in by_day.items():
            ranges_sorted = sorted(ranges, key=lambda r: r["start_time"])
            for i in range(1, len(ranges_sorted)):
                if ranges_sorted[i]["start_time"] < ranges_sorted[i - 1]["end_time"]:
                    return Response(
                        {"detail": WORKING_HOURS_OVERLAP},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        # weekday range validation (serializer validated 0..6? need explicit)
        for vi in validated_items:
            if vi["weekday"] < 0 or vi["weekday"] > 6:
                return Response(
                    {"detail": INVALID_TIME_RANGE}, status=status.HTTP_400_BAD_REQUEST
                )
            if vi["end_time"] <= vi["start_time"]:
                return Response(
                    {"detail": INVALID_TIME_RANGE}, status=status.HTTP_400_BAD_REQUEST
                )

        with transaction.atomic():
            WorkingHour.objects.filter(business=business).delete()
            for vi in validated_items:
                WorkingHour.objects.create(
                    business=business,
                    weekday=vi["weekday"],
                    start_time=vi["start_time"],
                    end_time=vi["end_time"],
                )
            _schedule_invalidation(business)

        qs = WorkingHour.objects.filter(business=business).order_by(
            "weekday", "start_time"
        )
        data = [
            {
                "weekday": wh.weekday,
                "start_time": wh.start_time.strftime("%H:%M:%S"),
                "end_time": wh.end_time.strftime("%H:%M:%S"),
            }
            for wh in qs
        ]
        return Response({"working_hours": data}, status=status.HTTP_200_OK)

    def get_permissions(self):
        # DRF calls get_permissions; handle per method
        if self.request is not None and self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated(), IsOwnerOrAdmin()]


class DayOffListCreateView(APIView):
    serializer_class = DayOffSerializer
    @extend_schema(
        tags=["Scheduling"],
        summary=SCHEDULING_SUMMARY,
        description=SCHEDULING_DESCRIPTION,
        responses={200: None},
    )
    def get(self, request, business_pk):
        business = _get_business(business_pk)
        qs = DayOff.objects.filter(business=business).order_by("date")
        data = [
            {
                "id": do.id,
                "date": do.date.isoformat(),
                "date_jalali": format_jalali_date(do.date),
                "reason": do.reason,
            }
            for do in qs
        ]
        return Response(data)

    @extend_schema(
        tags=["Scheduling"],
        summary=SCHEDULING_SUMMARY,
        description=SCHEDULING_DESCRIPTION,
        responses={201: None},
    )
    def post(self, request, business_pk):
        business = _get_business(business_pk)
        user = request.user
        if not _is_owner_or_admin(user, business):
            raise PermissionDenied(detail=PERMISSION_DENIED)

        date_value = request.data.get("date")
        reason = request.data.get("reason", "") or ""
        try:
            gregorian_date = parse_jalali_date(date_value)
        except (ValueError, TypeError):
            return Response(
                {"detail": INVALID_JALALI_DATE}, status=status.HTTP_400_BAD_REQUEST
            )

        if DayOff.objects.filter(business=business, date=gregorian_date).exists():
            return Response(
                {"detail": DAY_OFF_ALREADY_EXISTS}, status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():
            day_off = DayOff.objects.create(
                business=business, date=gregorian_date, reason=reason
            )
            _schedule_invalidation(business)

        return Response(
            {
                "id": day_off.id,
                "date": day_off.date.isoformat(),
                "date_jalali": format_jalali_date(day_off.date),
                "reason": day_off.reason,
            },
            status=status.HTTP_201_CREATED,
        )

    def get_permissions(self):
        if self.request is not None and self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated(), IsOwnerOrAdmin()]


class DayOffDeleteView(APIView):
    permission_classes = [IsAuthenticated, IsOwnerOrAdmin]
    serializer_class = DayOffSerializer

    @extend_schema(
        tags=["Scheduling"],
        summary=SCHEDULING_SUMMARY,
        description=SCHEDULING_DESCRIPTION,
        responses={204: None},
    )
    def delete(self, request, pk):
        try:
            day_off = DayOff.objects.get(pk=pk)
        except DayOff.DoesNotExist:
            raise NotFound(detail=DAY_OFF_NOT_FOUND)
        business = day_off.business
        if not _is_owner_or_admin(request.user, business):
            raise PermissionDenied(detail=PERMISSION_DENIED)
        with transaction.atomic():
            day_off.delete()
            _schedule_invalidation(business)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def get_object(self, pk):
        try:
            return DayOff.objects.get(pk=pk)
        except DayOff.DoesNotExist:
            raise NotFound(detail=DAY_OFF_NOT_FOUND)


class BlockedTimeListCreateView(APIView):
    serializer_class = BlockedTimeSerializer
    @extend_schema(
        tags=["Scheduling"],
        summary=SCHEDULING_SUMMARY,
        description=SCHEDULING_DESCRIPTION,
        responses={200: None},
    )
    def get(self, request, business_pk):
        business = _get_business(business_pk)
        qs = BlockedTime.objects.filter(business=business).order_by("start_time")
        data = [
            {
                "id": bt.id,
                "start_time": bt.start_time.astimezone(TEHRAN).isoformat(),
                "end_time": bt.end_time.astimezone(TEHRAN).isoformat(),
                "reason": bt.reason,
            }
            for bt in qs
        ]
        return Response(data)

    @extend_schema(
        tags=["Scheduling"],
        summary=SCHEDULING_SUMMARY,
        description=SCHEDULING_DESCRIPTION,
        responses={201: None},
    )
    def post(self, request, business_pk):
        business = _get_business(business_pk)
        user = request.user
        if not _is_owner_or_admin(user, business):
            raise PermissionDenied(detail=PERMISSION_DENIED)

        serializer = BlockedTimeSerializer(data=request.data)
        if not serializer.is_valid():
            # check time range
            start = request.data.get("start_time")
            end = request.data.get("end_time")
            # attempt parse
            try:
                # use serializer validated? fallback
                pass
            except Exception:
                pass
            return Response(
                {"detail": INVALID_TIME_RANGE}, status=status.HTTP_400_BAD_REQUEST
            )
        # validate range explicitly
        vd = serializer.validated_data
        if vd["end_time"] <= vd["start_time"]:
            return Response(
                {"detail": INVALID_TIME_RANGE}, status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():
            blocked = BlockedTime.objects.create(
                business=business,
                start_time=vd["start_time"],
                end_time=vd["end_time"],
                reason=vd.get("reason", "") or "",
            )
            _schedule_invalidation(business)

        out = BlockedTimeSerializer(blocked).data
        return Response(out, status=status.HTTP_201_CREATED)

    def get_permissions(self):
        if self.request is not None and self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated(), IsOwnerOrAdmin()]


class BlockedTimeDeleteView(APIView):
    permission_classes = [IsAuthenticated, IsOwnerOrAdmin]
    serializer_class = BlockedTimeSerializer

    @extend_schema(
        tags=["Scheduling"],
        summary=SCHEDULING_SUMMARY,
        description=SCHEDULING_DESCRIPTION,
        responses={204: None},
    )
    def delete(self, request, pk):
        try:
            blocked = BlockedTime.objects.get(pk=pk)
        except BlockedTime.DoesNotExist:
            raise NotFound(detail=BLOCKED_TIME_NOT_FOUND)
        business = blocked.business
        if not _is_owner_or_admin(request.user, business):
            raise PermissionDenied(detail=PERMISSION_DENIED)
        with transaction.atomic():
            blocked.delete()
            _schedule_invalidation(business)
        return Response(status=status.HTTP_204_NO_CONTENT)