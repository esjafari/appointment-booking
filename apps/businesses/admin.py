from django.contrib import admin

from .models import Business, Category


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "status", "kind", "created_at")
    list_filter = ("status", "kind")
    search_fields = ("name", "owner__email")
    raw_id_fields = ("owner", "category")
