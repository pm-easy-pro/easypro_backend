from django.core.management.base import BaseCommand

from subscriptions.data.packages import LEGACY_PACKAGE_SLUGS, PACKAGES, PROMOTION_PRODUCTS
from subscriptions.models import PromotionProduct, SubscriptionPackage


class Command(BaseCommand):
    help = "Үнийн саналын багцууд болон сурталчилгааны бүтээгдэхүүнийг үүсгэнэ/шинэчилнэ (idempotent)"

    def handle(self, *args, **options):
        created = updated = 0
        for data in PACKAGES:
            _, was_created = SubscriptionPackage.objects.update_or_create(
                slug=data["slug"], defaults={**data, "is_active": True}
            )
            created += was_created
            updated += not was_created
        legacy = SubscriptionPackage.objects.filter(
            slug__in=LEGACY_PACKAGE_SLUGS, is_active=True
        ).update(is_active=False)

        p_created = p_updated = 0
        for data in PROMOTION_PRODUCTS:
            _, was_created = PromotionProduct.objects.update_or_create(
                code=data["code"], defaults={**data, "is_active": True}
            )
            p_created += was_created
            p_updated += not was_created

        self.stdout.write(
            self.style.SUCCESS(
                f"Багц: {created} шинэ, {updated} шинэчлэгдсэн, {legacy} хуучин идэвхгүй болсон. "
                f"Сурталчилгаа: {p_created} шинэ, {p_updated} шинэчлэгдсэн."
            )
        )
