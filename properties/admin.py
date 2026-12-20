from django.contrib import admin

from .models import Property, PropertyViewEvent


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = [
        "title",
        "listing_type",
        "listing_owner_type",
        "agent",
        "property_type",
        "price",
        "district",
        "is_verified",
        "is_vip",
        "status",
        "is_active",
    ]
    list_filter = ["listing_type", "property_type", "district", "status", "is_verified", "is_vip"]
    search_fields = ["title", "public_id", "official_address", "district"]


@admin.register(PropertyViewEvent)
class PropertyViewEventAdmin(admin.ModelAdmin):
    list_display = ["property", "viewer_key", "viewer", "viewed_at"]
    list_filter = ["viewed_at"]
    search_fields = ["viewer_key", "session_key", "property__title"]
    raw_id_fields = ["property", "viewer"]
    readonly_fields = ["viewed_at"]
