"""Serializers for authentication and user management."""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.common.messages import (
    EMAIL_ALREADY_EXISTS,
    INVALID_CREDENTIALS,
    INVALID_CURRENT_PASSWORD,
)

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=True)

    class Meta:
        model = User
        fields = ("email", "full_name", "phone", "password")
        extra_kwargs = {"email": {"validators": []}}

    def validate_email(self, value):
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError(EMAIL_ALREADY_EXISTS)
        return value

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User.objects.create_user(
            email=validated_data.get("email"),
            password=password,
            full_name=validated_data.get("full_name", ""),
            phone=validated_data.get("phone", ""),
            role="customer",
            is_staff=False,
            is_superuser=False,
        )
        return user


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        try:
            data = super().validate(attrs)
        except Exception:
            raise serializers.ValidationError(INVALID_CREDENTIALS)
        return data


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "email", "full_name", "phone", "role")
        read_only_fields = ("id", "email", "role")


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, required=True)
    new_password = serializers.CharField(write_only=True, required=True)

    def validate_current_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError(INVALID_CURRENT_PASSWORD)
        return value

    def validate_new_password(self, value):
        validate_password(value, self.context["request"].user)
        return value


class AdminUserListSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "full_name",
            "phone",
            "role",
            "is_staff",
            "is_active",
            "date_joined",
        )
        read_only_fields = (
            "id",
            "email",
            "full_name",
            "phone",
            "role",
            "is_staff",
            "is_active",
            "date_joined",
        )


class AdminUserRoleUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("role",)