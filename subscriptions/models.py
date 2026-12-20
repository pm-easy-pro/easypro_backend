from datetime import timedelta

from django.db import models
from django.utils import timezone

from accounts.models import Agent
from common.models import BaseModel


class SubscriptionPackage(BaseModel):
    BILLING_MONTHLY = "monthly"
    BILLING_YEARLY = "yearly"
    BILLING_CHOICES = [
        (BILLING_MONTHLY, "Сар бүр"),
        (BILLING_YEARLY, "Жил бүр"),
    ]

    TARGET_INDIVIDUAL = "individual"
    TARGET_ORGANIZATION = "organization"
    TARGET_CHOICES = [
        (TARGET_INDIVIDUAL, "Хувь хүн агент"),
        (TARGET_ORGANIZATION, "Байгууллага"),
    ]

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    target_type = models.CharField(max_length=20, choices=TARGET_CHOICES, db_index=True)
    price = models.DecimalField(max_digits=12, decimal_places=0, default=0)
    billing_period = models.CharField(
        max_length=20, choices=BILLING_CHOICES, default=BILLING_MONTHLY
    )
    price_yearly = models.DecimalField(
        max_digits=12,
        decimal_places=0,
        null=True,
        blank=True,
        help_text="Жилээр төлөх үнэ. Хоосон бол жилийн төлбөр боломжгүй.",
    )
    max_listings = models.PositiveIntegerField(default=5)
    max_vip_listings = models.PositiveIntegerField(default=0)

    PROFILE_BASIC = "basic"
    PROFILE_VERIFIED = "verified"
    PROFILE_BRAND = "brand"
    PROFILE_CHOICES = [
        (PROFILE_BASIC, "Энгийн"),
        (PROFILE_VERIFIED, "Баталгаажсан"),
        (PROFILE_BRAND, "Баталгаажсан + брэнд"),
    ]
    CRM_NONE = "none"
    CRM_VIEWS = "views"
    CRM_LEADS = "leads"
    CRM_MARKET = "market"
    CRM_CHOICES = [
        (CRM_NONE, "Байхгүй"),
        (CRM_VIEWS, "Үзэлт"),
        (CRM_LEADS, "Лид, хандалт, дуудлага"),
        (CRM_MARKET, "Лид + зах зээлийн тайлан"),
    ]

    # Үнийн саналын хязгаарууд
    listing_duration_days = models.PositiveIntegerField(
        default=30, help_text="Нэг зар хэдэн хоног идэвхтэй байх"
    )
    max_images = models.PositiveIntegerField(default=10, help_text="Нэг зарын зургийн дээд тоо")
    allow_video = models.BooleanField(default=False, help_text="Видео, 360° оруулах эрх")
    bump_credits = models.PositiveIntegerField(default=0, help_text="Сард сэргээх эрх")
    featured_credits = models.PositiveIntegerField(default=0, help_text="Сард Онцгой (7 хоног) эрх")
    vip_credits = models.PositiveIntegerField(default=0, help_text="Сард VIP (7 хоног) эрх")
    verification_credits = models.PositiveIntegerField(
        default=0, help_text="Сард зар баталгаажуулах үйлчилгээ"
    )
    seats = models.PositiveIntegerField(default=1, help_text="Хэрэглэгчийн (агентын) тоо")
    profile_level = models.CharField(
        max_length=20, choices=PROFILE_CHOICES, default=PROFILE_BASIC
    )
    crm_level = models.CharField(max_length=20, choices=CRM_CHOICES, default=CRM_NONE)
    xml_import = models.BooleanField(default=False)
    features = models.JSONField(default=list, blank=True)
    is_popular = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "price"]
        verbose_name = "Багц"
        verbose_name_plural = "Багцууд"

    def __str__(self):
        return self.name

    def get_period_days(self, billing_period=None):
        period = billing_period or self.billing_period
        return 365 if period == self.BILLING_YEARLY else 30

    def price_for(self, billing_period):
        if billing_period == self.BILLING_YEARLY:
            return self.price_yearly
        return self.price


class Subscription(BaseModel):
    STATUS_ACTIVE = "active"
    STATUS_CANCELLED = "cancelled"
    STATUS_EXPIRED = "expired"
    STATUS_TRIAL = "trial"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Идэвхтэй"),
        (STATUS_CANCELLED, "Цуцлагдсан"),
        (STATUS_EXPIRED, "Дууссан"),
        (STATUS_TRIAL, "Туршилт"),
    ]

    agent = models.ForeignKey(
        Agent,
        on_delete=models.CASCADE,
        related_name="subscriptions",
    )
    package = models.ForeignKey(
        SubscriptionPackage,
        on_delete=models.PROTECT,
        related_name="subscriptions",
    )
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE, db_index=True
    )
    started_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    auto_renew = models.BooleanField(default=True)
    billing_period = models.CharField(
        max_length=20,
        choices=SubscriptionPackage.BILLING_CHOICES,
        default=SubscriptionPackage.BILLING_MONTHLY,
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]
        verbose_name = "Захиалга"
        verbose_name_plural = "Захиалгууд"

    def __str__(self):
        return f"{self.agent} — {self.package.name}"

    @property
    def is_valid(self):
        return self.status in (self.STATUS_ACTIVE, self.STATUS_TRIAL) and self.expires_at > timezone.now()

    def save(self, *args, **kwargs):
        if not self.expires_at:
            self.expires_at = self.started_at + timedelta(
                days=self.package.get_period_days(self.billing_period)
            )
        super().save(*args, **kwargs)

    @classmethod
    def get_active_for_agent(cls, agent):
        now = timezone.now()
        return (
            cls.objects.filter(
                agent=agent,
                status__in=[cls.STATUS_ACTIVE, cls.STATUS_TRIAL],
                expires_at__gt=now,
            )
            .select_related("package")
            .order_by("-expires_at")
            .first()
        )


class PromotionProduct(BaseModel):
    """Нэг удаагийн зар сурталчилгааны бүтээгдэхүүн (Сэргээх, Яаралтай, Онцгой, VIP, багц)."""

    KIND_BUMP = "bump"
    KIND_URGENT = "urgent"
    KIND_FEATURED = "featured"
    KIND_VIP = "vip"
    KIND_CHOICES = [
        (KIND_BUMP, "Сэргээх"),
        (KIND_URGENT, "Яаралтай шошго"),
        (KIND_FEATURED, "Онцгой"),
        (KIND_VIP, "VIP"),
    ]

    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    price = models.DecimalField(max_digits=12, decimal_places=0)
    duration_days = models.PositiveIntegerField(default=0, help_text="0 = нэг удаагийн (сэргээх)")
    quantity = models.PositiveIntegerField(
        default=1, help_text="1-ээс их бол кредит багц (жишээ нь Онцгой ×5)"
    )
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "price"]
        verbose_name = "Сурталчилгааны бүтээгдэхүүн"
        verbose_name_plural = "Сурталчилгааны бүтээгдэхүүнүүд"

    def __str__(self):
        return self.name

    @property
    def is_pack(self):
        return self.quantity > 1


class CreditBalance(models.Model):
    """Худалдаж авсан (багцын бус) сурталчилгааны кредит."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="promotion_credits"
    )
    kind = models.CharField(max_length=20, choices=PromotionProduct.KIND_CHOICES)
    amount = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("user", "kind")]
        verbose_name = "Кредит үлдэгдэл"
        verbose_name_plural = "Кредит үлдэгдлүүд"

    def __str__(self):
        return f"{self.user} {self.kind}: {self.amount}"


class ListingPromotion(models.Model):
    """Зар дээр хэрэглэсэн сурталчилгааны бүртгэл (кредит тооцох, түүх харах)."""

    SOURCE_PLAN = "plan"
    SOURCE_CREDIT = "credit"
    SOURCE_ORDER = "order"
    SOURCE_STAFF = "staff"
    SOURCE_CHOICES = [
        (SOURCE_PLAN, "Багцын эрх"),
        (SOURCE_CREDIT, "Худалдаж авсан кредит"),
        (SOURCE_ORDER, "Төлбөртэй захиалга"),
        (SOURCE_STAFF, "Админ"),
    ]

    property = models.ForeignKey(
        "properties.Property", on_delete=models.CASCADE, related_name="promotions"
    )
    kind = models.CharField(max_length=20, choices=PromotionProduct.KIND_CHOICES, db_index=True)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES)
    user = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    subscription = models.ForeignKey(
        Subscription, on_delete=models.SET_NULL, null=True, blank=True, related_name="promotions"
    )
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Зарын сурталчилгаа"
        verbose_name_plural = "Зарын сурталчилгаа"


class Order(BaseModel):
    """Төлбөрийн захиалга: багц эсвэл зарын сурталчилгаа."""

    TYPE_SUBSCRIPTION = "subscription"
    TYPE_PROMOTION = "promotion"
    TYPE_CHOICES = [
        (TYPE_SUBSCRIPTION, "Багц"),
        (TYPE_PROMOTION, "Зар сурталчилгаа"),
    ]

    STATUS_PENDING = "pending"
    STATUS_PAID = "paid"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Төлбөр хүлээгдэж буй"),
        (STATUS_PAID, "Төлөгдсөн"),
        (STATUS_CANCELLED, "Цуцлагдсан"),
    ]

    METHOD_BANK = "bank_transfer"
    METHOD_QPAY = "qpay"
    METHOD_FREE = "free"
    METHOD_MANUAL = "manual"
    METHOD_CHOICES = [
        (METHOD_BANK, "Дансаар шилжүүлэх"),
        (METHOD_QPAY, "QPay"),
        (METHOD_FREE, "Үнэгүй"),
        (METHOD_MANUAL, "Админ оноосон"),
    ]

    reference = models.CharField(max_length=20, unique=True, db_index=True)
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="orders")
    agent = models.ForeignKey(
        Agent, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders"
    )
    order_type = models.CharField(max_length=20, choices=TYPE_CHOICES, db_index=True)
    package = models.ForeignKey(
        SubscriptionPackage, on_delete=models.PROTECT, null=True, blank=True, related_name="orders"
    )
    billing_period = models.CharField(
        max_length=20, choices=SubscriptionPackage.BILLING_CHOICES, blank=True, default=""
    )
    product = models.ForeignKey(
        PromotionProduct, on_delete=models.PROTECT, null=True, blank=True, related_name="orders"
    )
    property = models.ForeignKey(
        "properties.Property", on_delete=models.SET_NULL, null=True, blank=True, related_name="orders"
    )
    description = models.CharField(max_length=255, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=0)
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING, db_index=True
    )
    payment_method = models.CharField(max_length=20, choices=METHOD_CHOICES, default=METHOD_BANK)
    paid_at = models.DateTimeField(null=True, blank=True)
    confirmed_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    staff_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Төлбөрийн захиалга"
        verbose_name_plural = "Төлбөрийн захиалгууд"

    def __str__(self):
        return f"{self.reference} — {self.amount}₮"

    def save(self, *args, **kwargs):
        if not self.reference:
            import secrets

            alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
            while True:
                ref = "EP" + "".join(secrets.choice(alphabet) for _ in range(6))
                if not Order.objects.filter(reference=ref).exists():
                    self.reference = ref
                    break
        super().save(*args, **kwargs)
