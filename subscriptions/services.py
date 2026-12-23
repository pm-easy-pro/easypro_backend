"""Үнийн саналын бизнес логик: багцын хязгаар, сурталчилгааны кредит, захиалга биелүүлэх."""

from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from accounts.models import Agent

from .models import (
    CreditBalance,
    ListingPromotion,
    Order,
    PromotionProduct,
    Subscription,
    SubscriptionPackage,
)

FREE_PACKAGE_SLUG = "free"

# Багцгүй үед (Free багц DB-д байхгүй бол ч) мөрдөх хязгаар.
FALLBACK_FREE = {
    "max_listings": 3,
    "listing_duration_days": 30,
    "max_images": 10,
    "allow_video": False,
    "seats": 1,
}

PROMOTION_DAYS = {
    PromotionProduct.KIND_BUMP: 0,
    PromotionProduct.KIND_URGENT: 7,
    PromotionProduct.KIND_FEATURED: 7,
    PromotionProduct.KIND_VIP: 7,
}

PLAN_CREDIT_FIELD = {
    PromotionProduct.KIND_BUMP: "bump_credits",
    PromotionProduct.KIND_FEATURED: "featured_credits",
    PromotionProduct.KIND_VIP: "vip_credits",
}


def limits_enforced() -> bool:
    return getattr(settings, "BILLING_ENFORCE_LIMITS", True)


@dataclass
class Plan:
    """Хэрэглэгчид одоо мөрдөгдөж буй багц (төлбөртэй эсвэл Free)."""

    package: SubscriptionPackage | None
    subscription: Subscription | None
    owner_agent: Agent | None  # Хязгаар тооцох агент/байгууллага (эзэн бол None)

    def _get(self, field):
        if self.package is not None:
            return getattr(self.package, field)
        return FALLBACK_FREE.get(field, 0)

    @property
    def name(self):
        return self.package.name if self.package else "Free"

    @property
    def is_paid(self):
        return self.subscription is not None

    max_listings = property(lambda self: self._get("max_listings"))
    listing_duration_days = property(lambda self: self._get("listing_duration_days"))
    max_images = property(lambda self: self._get("max_images"))
    allow_video = property(lambda self: self._get("allow_video"))
    seats = property(lambda self: self._get("seats"))

    def monthly_credits(self, kind):
        field = PLAN_CREDIT_FIELD.get(kind)
        if not field or self.subscription is None or self.package is None:
            return 0
        return getattr(self.package, field) or 0


def billing_agent_for_user(user) -> Agent | None:
    """Багц хэнийх дээр тооцогдох вэ: байгууллагын гишүүн агент бол байгууллага."""
    profile = getattr(user, "agent_profile", None)
    if not profile or not profile.is_active:
        return None
    if (
        profile.agent_type == Agent.TYPE_INDIVIDUAL
        and profile.organization_id
        and profile.membership_status == Agent.MEMBERSHIP_APPROVED
    ):
        return profile.organization
    return profile


def free_package():
    return SubscriptionPackage.objects.filter(slug=FREE_PACKAGE_SLUG, is_active=True).first()


def get_plan_for_agent(agent: Agent | None) -> Plan:
    if agent is not None:
        sub = Subscription.get_active_for_agent(agent)
        if sub:
            return Plan(package=sub.package, subscription=sub, owner_agent=agent)
    return Plan(package=free_package(), subscription=None, owner_agent=agent)


def get_plan_for_user(user) -> Plan:
    """
    Агент өөрөө багцтай бол түүнийх; байгууллагын гишүүн агент өөрийн багцгүй бол
    байгууллагын багц (байгууллагын нийт зарын хязгаараас) мөрдөнө.
    """
    profile = getattr(user, "agent_profile", None)
    if profile and profile.is_active:
        own = Subscription.get_active_for_agent(profile)
        if own:
            return Plan(package=own.package, subscription=own, owner_agent=profile)
    return get_plan_for_agent(billing_agent_for_user(user))


def _live_listing_q(now=None):
    now = now or timezone.now()
    return Q(is_active=True, status__in=["active", "pending"]) & (
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    )


def active_listings_qs(user, plan: Plan):
    from properties.models import Property

    agent = plan.owner_agent
    if agent is not None:
        if agent.agent_type == Agent.TYPE_ORGANIZATION:
            scope = Q(agent=agent) | Q(agent__organization=agent)
        else:
            scope = Q(agent=agent)
    else:
        scope = Q(posted_by=user, agent__isnull=True)
    return Property.objects.filter(scope).filter(_live_listing_q())


def seats_used(plan: Plan) -> int:
    agent = plan.owner_agent
    if agent is None or agent.agent_type != Agent.TYPE_ORGANIZATION:
        return 1
    members = Agent.objects.filter(
        organization=agent,
        is_active=True,
        membership_status=Agent.MEMBERSHIP_APPROVED,
    ).count()
    return members + 1  # байгууллагын админ өөрөө


def credit_window_start(subscription: Subscription, now=None):
    """Сарын кредит тооцох хугацааны эхлэл (жилийн багцад ч сар бүр шинэчлэгдэнэ)."""
    now = now or timezone.now()
    start = subscription.started_at
    if now <= start:
        return start
    periods = int((now - start).days // 30)
    return start + timedelta(days=30 * periods)


def plan_credits_used(plan: Plan, kind) -> int:
    if plan.subscription is None:
        return 0
    return ListingPromotion.objects.filter(
        subscription=plan.subscription,
        source=ListingPromotion.SOURCE_PLAN,
        kind=kind,
        created_at__gte=credit_window_start(plan.subscription),
    ).count()


def plan_credits_remaining(plan: Plan, kind) -> int:
    return max(0, plan.monthly_credits(kind) - plan_credits_used(plan, kind))


def purchased_credits(user, kind) -> int:
    row = CreditBalance.objects.filter(user=user, kind=kind).first()
    return row.amount if row else 0


def credits_summary(user, plan: Plan) -> dict:
    out = {}
    for kind in (PromotionProduct.KIND_BUMP, PromotionProduct.KIND_FEATURED, PromotionProduct.KIND_VIP):
        monthly = plan.monthly_credits(kind)
        used = plan_credits_used(plan, kind)
        out[kind] = {
            "monthly": monthly,
            "used": used,
            "plan_remaining": max(0, monthly - used),
            "purchased": purchased_credits(user, kind),
        }
    return out


def usage_summary(user, plan: Plan | None = None) -> dict:
    plan = plan or get_plan_for_user(user)
    active = active_listings_qs(user, plan).count()
    pkg = plan.package
    return {
        "plan_name": plan.name,
        "plan_slug": pkg.slug if pkg else FREE_PACKAGE_SLUG,
        "is_paid": plan.is_paid,
        "active_listings": active,
        "max_listings": plan.max_listings,
        "listings_remaining": max(0, plan.max_listings - active),
        "listing_duration_days": plan.listing_duration_days,
        "max_images": plan.max_images,
        "allow_video": plan.allow_video,
        "seats": plan.seats,
        "seats_used": seats_used(plan),
        "profile_level": pkg.profile_level if pkg else SubscriptionPackage.PROFILE_BASIC,
        "crm_level": pkg.crm_level if pkg else SubscriptionPackage.CRM_NONE,
        "credits": credits_summary(user, plan),
        "limits_enforced": limits_enforced(),
    }


class LimitError(Exception):
    def __init__(self, message, code="limit"):
        super().__init__(message)
        self.message = message
        self.code = code


def check_listing_media(plan: Plan, images, videos):
    if not limits_enforced():
        return
    if images is not None and len(images) > plan.max_images:
        raise LimitError(
            f"«{plan.name}» багцад нэг зарт {plan.max_images} хүртэл зураг оруулна. "
            "Илүү зураг оруулах бол багцаа ахиулна уу.",
            code="max_images",
        )
    if videos and not plan.allow_video:
        raise LimitError(
            f"«{plan.name}» багцад видео, 360° оруулах боломжгүй. Professional эсвэл Premium багц шаардлагатай.",
            code="video",
        )


def check_can_create_listing(user, plan: Plan, images=None, videos=None):
    if not limits_enforced() or user.is_staff:
        return
    active = active_listings_qs(user, plan).count()
    if active >= plan.max_listings:
        owner = plan.owner_agent
        if owner is not None and owner.agent_type == Agent.TYPE_ORGANIZATION:
            msg = (
                f"«{owner.get_display_label()}» компанийн «{plan.name}» багцад нийт "
                f"{plan.max_listings} идэвхтэй зар багтана (одоо {active}). "
                "Компанийн админ багцаа ахиулах эсвэл хуучин зараа архивлана уу."
            )
        else:
            msg = (
                f"«{plan.name}» багцад зэрэг {plan.max_listings} идэвхтэй зар байршуулна. "
                "Хуучин зараа архивлах эсвэл багцаа ахиулна уу."
            )
        raise LimitError(msg, code="max_listings")
    check_listing_media(plan, images, videos)


def listing_expiry_for(plan: Plan, now=None):
    now = now or timezone.now()
    return now + timedelta(days=plan.listing_duration_days or 30)


def _extend(current, days, now):
    base = current if current and current > now else now
    return base + timedelta(days=days)


@transaction.atomic
def apply_promotion(prop, kind, *, source, user=None, subscription=None, days=None):
    now = timezone.now()
    days = PROMOTION_DAYS.get(kind, 7) if days is None else days
    ends_at = None
    fields = ["updated_at"]
    if kind == PromotionProduct.KIND_BUMP:
        prop.bumped_at = now
        fields.append("bumped_at")
    elif kind == PromotionProduct.KIND_URGENT:
        prop.urgent_until = ends_at = _extend(prop.urgent_until, days, now)
        fields.append("urgent_until")
    elif kind == PromotionProduct.KIND_FEATURED:
        prop.featured_until = ends_at = _extend(prop.featured_until, days, now)
        fields.append("featured_until")
    elif kind == PromotionProduct.KIND_VIP:
        prop.vip_until = ends_at = _extend(prop.vip_until, days, now)
        # VIP = нүүрний carousel + Онцгой
        prop.featured_until = _extend(prop.featured_until, days, now)
        prop.is_vip = True
        fields += ["vip_until", "featured_until", "is_vip"]
    else:
        raise ValueError(f"Unknown promotion kind: {kind}")
    prop.save(update_fields=fields)
    return ListingPromotion.objects.create(
        property=prop,
        kind=kind,
        source=source,
        user=user,
        subscription=subscription,
        starts_at=now,
        ends_at=ends_at,
    )


@transaction.atomic
def promote_with_credit(user, prop, kind):
    """Багцын эрх, дараа нь худалдаж авсан кредитээр сурталчилна. Кредит байхгүй бол None."""
    plan = get_plan_for_user(user)
    if plan_credits_remaining(plan, kind) > 0:
        return apply_promotion(
            prop, kind, source=ListingPromotion.SOURCE_PLAN, user=user, subscription=plan.subscription
        )
    updated = CreditBalance.objects.filter(user=user, kind=kind, amount__gt=0).update(
        amount=F("amount") - 1
    )
    if updated:
        return apply_promotion(prop, kind, source=ListingPromotion.SOURCE_CREDIT, user=user)
    return None


@transaction.atomic
def activate_subscription(agent, package, billing_period):
    existing = Subscription.get_active_for_agent(agent)
    now = timezone.now()
    if existing:
        existing.status = Subscription.STATUS_CANCELLED
        existing.cancelled_at = now
        existing.auto_renew = False
        existing.save(update_fields=["status", "cancelled_at", "auto_renew", "updated_at"])
    return Subscription.objects.create(
        agent=agent,
        package=package,
        billing_period=billing_period,
        status=Subscription.STATUS_ACTIVE,
        started_at=now,
        expires_at=now + timedelta(days=package.get_period_days(billing_period)),
        auto_renew=False,
    )


@transaction.atomic
def fulfill_order(order: Order, *, confirmed_by=None, note=""):
    """Төлбөр баталгаажсаны дараа багц идэвхжүүлэх эсвэл сурталчилгаа хэрэглэх."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != Order.STATUS_PENDING:
        raise LimitError("Энэ захиалга аль хэдийн шийдвэрлэгдсэн байна.", code="order_state")

    if order.order_type == Order.TYPE_SUBSCRIPTION:
        if not order.agent or not order.package:
            raise LimitError("Захиалгын мэдээлэл дутуу байна.", code="order_invalid")
        activate_subscription(order.agent, order.package, order.billing_period or "monthly")
    else:
        product = order.product
        if not product:
            raise LimitError("Захиалгын мэдээлэл дутуу байна.", code="order_invalid")
        if product.is_pack or not order.property_id:
            row, _ = CreditBalance.objects.select_for_update().get_or_create(
                user=order.user, kind=product.kind
            )
            row.amount += product.quantity
            row.save(update_fields=["amount", "updated_at"])
        else:
            apply_promotion(
                order.property,
                product.kind,
                source=ListingPromotion.SOURCE_ORDER,
                user=order.user,
                days=product.duration_days or None,
            )

    order.status = Order.STATUS_PAID
    order.paid_at = timezone.now()
    order.confirmed_by = confirmed_by
    if note:
        order.staff_note = note[:255]
    order.save(update_fields=["status", "paid_at", "confirmed_by", "staff_note", "updated_at"])
    return order


def clear_expired_vip():
    """is_vip туг VIP хугацаа дууссаны дараа унтарна (хуучин гараар тавьсан VIP-д хүрэхгүй)."""
    from properties.models import Property

    Property.objects.filter(is_vip=True, vip_until__isnull=False, vip_until__lte=timezone.now()).update(
        is_vip=False
    )


def payment_instructions():
    return {
        "bank_name": getattr(settings, "BILLING_BANK_NAME", ""),
        "account_number": getattr(settings, "BILLING_BANK_ACCOUNT", ""),
        "account_holder": getattr(settings, "BILLING_BANK_HOLDER", ""),
        "note": "Гүйлгээний утга дээр захиалгын кодыг заавал бичнэ үү. Төлбөр орсны дараа ажлын цагаар баталгаажна.",
    }
