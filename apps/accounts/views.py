"""Class-based views for authentication and user management."""

from django.contrib.auth import get_user_model

from rest_framework import status
from rest_framework.filters import SearchFilter
from rest_framework.generics import ListAPIView, RetrieveUpdateAPIView, UpdateAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle as BaseAnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from drf_spectacular.utils import OpenApiParameter, extend_schema

from apps.common.messages import (
    ADMIN_SUMMARY,
    ADMIN_DESCRIPTION,
    AUTH_SUMMARY,
    AUTH_DESCRIPTION,
)
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView as SimpleJWTTokenRefreshView,
)

from apps.common.messages import (
    INVALID_REFRESH_TOKEN,
    LOGOUT_SUCCESS,
    PASSWORD_CHANGED,
    ROLE_UPDATED,
)
from apps.accounts.permissions import IsAdmin
from apps.accounts.serializers import (
    AdminUserListSerializer,
    AdminUserRoleUpdateSerializer,
    ChangePasswordSerializer,
    LoginSerializer,
    ProfileSerializer,
    RegisterSerializer,
)

User = get_user_model()


class AnonRateThrottle(BaseAnonRateThrottle):
    pass


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle]
    serializer_class = RegisterSerializer

    @extend_schema(
        tags=["Authentication"],
        summary=AUTH_SUMMARY,
        description=AUTH_DESCRIPTION,
        request=RegisterSerializer,
        responses={201: RegisterSerializer},
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle]

    @extend_schema(
        tags=["Authentication"],
        summary=AUTH_SUMMARY,
        description=AUTH_DESCRIPTION,
        request=LoginSerializer,
        responses={200: LoginSerializer},
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class TokenRefreshView(SimpleJWTTokenRefreshView):
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Authentication"],
        summary=AUTH_SUMMARY,
        description=AUTH_DESCRIPTION,
        responses={200: None},
    )
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RegisterSerializer

    @extend_schema(
        tags=["Authentication"],
        summary=AUTH_SUMMARY,
        description=AUTH_DESCRIPTION,
        responses={200: None},
    )
    def post(self, request):
        refresh = request.data.get("refresh")
        if not refresh:
            return Response(
                {"detail": INVALID_REFRESH_TOKEN}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            RefreshToken(refresh).blacklist()
        except Exception:
            return Response(
                {"detail": INVALID_REFRESH_TOKEN}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response({"detail": LOGOUT_SUCCESS}, status=status.HTTP_200_OK)


class MeView(RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProfileSerializer

    @extend_schema(
        tags=["Authentication"],
        summary=AUTH_SUMMARY,
        description=AUTH_DESCRIPTION,
        responses={200: ProfileSerializer},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["Authentication"],
        summary=AUTH_SUMMARY,
        description=AUTH_DESCRIPTION,
        request=ProfileSerializer,
        responses={200: ProfileSerializer},
    )
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)

    @extend_schema(
        tags=["Authentication"],
        summary=AUTH_SUMMARY,
        description=AUTH_DESCRIPTION,
        request=ProfileSerializer,
        responses={200: ProfileSerializer},
    )
    def put(self, request, *args, **kwargs):
        kwargs["partial"] = True
        return super().put(request, *args, **kwargs)

    def get_object(self):
        return self.request.user

    @extend_schema(
        tags=["Authentication"],
        summary=AUTH_SUMMARY,
        description=AUTH_DESCRIPTION,
        request=ProfileSerializer,
        responses={200: ProfileSerializer},
    )
    def update(self, request, *args, **kwargs):
        kwargs["partial"] = True
        return super().update(request, *args, **kwargs)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ChangePasswordSerializer

    @extend_schema(
        tags=["Authentication"],
        summary=AUTH_SUMMARY,
        description=AUTH_DESCRIPTION,
        request=ChangePasswordSerializer,
        responses={200: None},
    )
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["new_password"])
        user.save()
        return Response({"detail": PASSWORD_CHANGED}, status=status.HTTP_200_OK)


class AdminUserListView(ListAPIView):
    permission_classes = [IsAdmin]
    serializer_class = AdminUserListSerializer
    queryset = User.objects.all()
    filter_backends = [SearchFilter]
    search_fields = ["email", "full_name"]

    @extend_schema(
        tags=["Admin"],
        summary=ADMIN_SUMMARY,
        description=ADMIN_DESCRIPTION,
        responses={200: AdminUserListSerializer},
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class AdminUserRoleUpdateView(UpdateAPIView):
    permission_classes = [IsAdmin]
    serializer_class = AdminUserRoleUpdateSerializer
    queryset = User.objects.all()

    @extend_schema(
        tags=["Admin"],
        summary=ADMIN_SUMMARY,
        description=ADMIN_DESCRIPTION,
        request=AdminUserRoleUpdateSerializer,
        responses={200: None},
    )
    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {"detail": ROLE_UPDATED, "user": AdminUserListSerializer(instance).data},
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        tags=["Admin"],
        summary=ADMIN_SUMMARY,
        description=ADMIN_DESCRIPTION,
        request=AdminUserRoleUpdateSerializer,
        responses={200: None},
    )
    def put(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    @extend_schema(
        tags=["Admin"],
        summary=ADMIN_SUMMARY,
        description=ADMIN_DESCRIPTION,
        request=AdminUserRoleUpdateSerializer,
        responses={200: None},
    )
    def patch(self, request, *args, **kwargs):
        return self.partial_update(request, *args, **kwargs)

    @extend_schema(
        tags=["Admin"],
        summary=ADMIN_SUMMARY,
        description=ADMIN_DESCRIPTION,
        request=AdminUserRoleUpdateSerializer,
        responses={200: None},
    )
    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)