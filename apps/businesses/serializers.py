"""Serializers for businesses and categories."""

from rest_framework import serializers

from .models import Business, Category


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "is_active")
        read_only_fields = ("id",)


class BusinessSerializer(serializers.ModelSerializer):
    class Meta:
        model = Business
        fields = (
            "id",
            "owner",
            "category",
            "name",
            "kind",
            "description",
            "address",
            "phone",
            "image",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "owner", "status", "created_at", "updated_at")