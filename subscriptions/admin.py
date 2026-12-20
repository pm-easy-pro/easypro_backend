from django.contrib import admin

from .models import (
    CreditBalance,
    ListingPromotion,
    Order,
    PromotionProduct,
    Subscription,
    SubscriptionPackage,
)


@admin.register(SubscriptionPackage)
class SubscriptionPackageAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "target_type",
        "price",
        "price_yearly",
        "max_listings",
        "listing_duration_days",
        "max_images",
        "bump_credits",
        "featured_credits",
        "seats",
        "is_popular",
        "is_active",
        "sort_order",
    ]
    list_filter = ["target_type", "is_active", "is_popular"]
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ["name", "slug"]


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ["agent", "package", "billing_period", "status", "started_at", "expires_at"]
    list_filter = ["status", "package__target_type", "billing_period"]
    search_fields = ["agent__display_name", "agent__company_name", "package__name"]
    raw_id_fields = ["agent", "package"]


@admin.register(PromotionProduct)
class PromotionProductAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "kind", "price", "duration_days", "quantity", "is_active"]
    list_filter = ["kind", "is_active"]


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["reference", "user", "order_type", "amount", "status", "payment_method", "created_at", "paid_at"]
    list_filter = ["status", "order_type", "payment_method"]
    search_fields = ["reference", "user__phone", "description"]
    raw_id_fields = ["user", "agent", "property", "confirmed_by"]


@admin.register(ListingPromotion)
class ListingPromotionAdmin(admin.ModelAdmin):
    list_display = ["property", "kind", "source", "starts_at", "ends_at", "created_at"]
    list_filter = ["kind", "source"]
    raw_id_fields = ["property", "user", "subscription"]


@admin.register(CreditBalance)
class CreditBalanceAdmin(admin.ModelAdmin):
    list_display = ["user", "kind", "amount", "updated_at"]
    raw_id_fields = ["user"]
