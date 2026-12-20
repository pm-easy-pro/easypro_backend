from django.db import models

from common.models import BaseModel

from .slugs import build_slug, generate_public_id


def default_visibility_scopes():
    return ["public"]


class Property(BaseModel):
    LISTING_SELL = "sell"
    LISTING_RENT = "rent"
    LISTING_BUY = "buy"
    LISTING_CHOICES = [
        (LISTING_SELL, "Зарна"),
        (LISTING_RENT, "Түрээслүүлнэ"),
        (LISTING_BUY, "Авна"),
    ]

    PROPERTY_APARTMENT = "apartment"
    PROPERTY_HOUSE = "house"
    PROPERTY_OFFICE = "office"
    PROPERTY_COMMERCIAL = "commercial"
    PROPERTY_LAND = "land"
    PROPERTY_OBJECT = "object"
    PROPERTY_CHOICES = [
        (PROPERTY_LAND, "Газар"),
        (PROPERTY_APARTMENT, "Орон сууц"),
        (PROPERTY_HOUSE, "Хаус АОС"),
        (PROPERTY_COMMERCIAL, "Үйлчилгээний талбай"),
        (PROPERTY_OBJECT, "Объект"),
        (PROPERTY_OFFICE, "Оффис"),
    ]

    CONDITION_CHOICES = [
        ("new", "Шинэ"),
        ("excellent", "Маш сайн"),
        ("good", "Сайн"),
        ("fair", "Дундаж"),
        ("needs_renovation", "Засвар хэрэгтэй"),
    ]

    STATUS_CHOICES = [
        ("active", "Идэвхтэй"),
        ("pending", "Хүлээгдэж буй"),
        ("sold", "Зарагдсан"),
        ("rented", "Түрээслэгдсэн"),
        ("archived", "Архив"),
    ]

    public_id = models.CharField(
        max_length=12,
        unique=True,
        editable=False,
        default=generate_public_id,
        help_text="Холбоосонд харагдах санамсаргүй ID",
    )
    title = models.CharField(max_length=255)
    description = models.TextField()

    listing_type = models.CharField(max_length=20, choices=LISTING_CHOICES, db_index=True)
    property_type = models.CharField(max_length=20, choices=PROPERTY_CHOICES, db_index=True)

    building_type = models.CharField(max_length=100, blank=True)
    condition = models.CharField(max_length=30, choices=CONDITION_CHOICES, db_index=True)

    district = models.CharField(max_length=50, db_index=True)
    official_address = models.CharField(max_length=255, db_index=True)
    unofficial_addresses = models.JSONField(default=list, blank=True)

    location = models.ForeignKey(
        "locations.Location",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="properties",
    )

    price = models.DecimalField(max_digits=14, decimal_places=0)
    price_negotiable = models.BooleanField(
        default=False,
        help_text="Үнэ тохиролцоно",
    )
    area_m2 = models.DecimalField(max_digits=10, decimal_places=2)
    room_count = models.PositiveSmallIntegerField(default=1)

    floor = models.SmallIntegerField(null=True, blank=True)
    total_floor = models.SmallIntegerField(null=True, blank=True)
    has_elevator = models.BooleanField(default=False)
    window_count = models.PositiveSmallIntegerField(null=True, blank=True)
    bathroom_count = models.PositiveSmallIntegerField(null=True, blank=True)

    VIEW_NORTH = "north"
    VIEW_SOUTH = "south"
    VIEW_EAST = "east"
    VIEW_WEST = "west"
    VIEW_NORTHEAST = "northeast"
    VIEW_NORTHWEST = "northwest"
    VIEW_SOUTHEAST = "southeast"
    VIEW_SOUTHWEST = "southwest"
    VIEW_PANORAMIC = "panoramic"
    VIEW_CITY = "city"
    VIEW_MOUNTAIN = "mountain"
    VIEW_COURTYARD = "courtyard"
    VIEW_DIRECTION_CHOICES = [
        ("", "Тодорхойгүй"),
        (VIEW_NORTH, "Хойд"),
        (VIEW_SOUTH, "Өмнөд"),
        (VIEW_EAST, "Зүүн"),
        (VIEW_WEST, "Баруун"),
        (VIEW_NORTHEAST, "Зүүн хойд"),
        (VIEW_NORTHWEST, "Баруун хойд"),
        (VIEW_SOUTHEAST, "Зүүн өмнөд"),
        (VIEW_SOUTHWEST, "Баруун өмнөд"),
        (VIEW_PANORAMIC, "Панорам"),
        (VIEW_CITY, "Хотын үзэсгэлэн"),
        (VIEW_MOUNTAIN, "Уулын үзэсгэлэн"),
        (VIEW_COURTYARD, "Дотоод талбай"),
    ]
    view_directions = models.JSONField(
        default=list,
        blank=True,
        help_text="Цонхны харагдац — олон чиглэл (north, south, …)",
    )

    garage = models.BooleanField(default=False)
    balcony = models.BooleanField(default=False)
    furnished = models.BooleanField(default=False)

    PAYMENT_PRIVATE_LEASE = "private_lease"
    PAYMENT_BANK_LOAN = "bank_loan"
    PAYMENT_CASH = "cash"
    PAYMENT_BARTER = "barter"
    PAYMENT_TERM_CHOICES = [
        (PAYMENT_PRIVATE_LEASE, "Хувь лизингээр авах боломжтой"),
        (PAYMENT_BANK_LOAN, "Банкны зээлээр авах боломжтой"),
        (PAYMENT_CASH, "Бэлэн төлөлтөөр зарах боломжтой"),
        (PAYMENT_BARTER, "Бартераар зарах боломжтой"),
    ]
    payment_terms = models.JSONField(default=list, blank=True)

    year_built = models.PositiveSmallIntegerField(null=True, blank=True)

    LAND_RIGHT_OWNERSHIP = "ownership"
    LAND_RIGHT_POSSESSION = "possession"
    LAND_RIGHT_USE = "use"
    LAND_RIGHT_CHOICES = [
        (LAND_RIGHT_OWNERSHIP, "Өмчлөх"),
        (LAND_RIGHT_POSSESSION, "Эзэмших"),
        (LAND_RIGHT_USE, "Ашиглах"),
    ]
    parcel_number = models.CharField(max_length=100, blank=True, default="")
    land_right_type = models.CharField(
        max_length=20,
        choices=LAND_RIGHT_CHOICES,
        blank=True,
        default="",
        db_index=True,
    )
    land_contract_start = models.DateField(null=True, blank=True)
    land_contract_end = models.DateField(null=True, blank=True)

    LAND_USE_SERVICE_APT = "service_apartment"
    LAND_USE_HOUSEHOLD = "household"
    LAND_USE_RESIDENTIAL_YARD = "residential_yard"
    LAND_USE_PRIVATE_RESIDENCE = "private_residence"
    LAND_USE_OTHER = "other"
    LAND_USE_CHOICES = [
        (LAND_USE_SERVICE_APT, "Үйлчилгээтэй орон сууц"),
        (LAND_USE_HOUSEHOLD, "Аж, ахуйн"),
        (LAND_USE_RESIDENTIAL_YARD, "Гэр, орон сууц хашааны газар"),
        (LAND_USE_PRIVATE_RESIDENCE, "Амины орон сууц"),
        (LAND_USE_OTHER, "Бусад"),
    ]
    land_use_type = models.CharField(
        max_length=30,
        choices=LAND_USE_CHOICES,
        blank=True,
        default="",
        db_index=True,
    )
    has_object = models.BooleanField(
        default=False,
        help_text="Газар дээр объект (барилга) байгаа эсэх",
    )

    object_area_m2 = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text="Объектын хэмжээ (м²)",
    )
    object_year_built = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Объект ашиглалтад орсон он",
    )

    OBJECT_CONSTRUCTION_CAST_RC = "cast_rc"
    OBJECT_CONSTRUCTION_PRECAST_RC = "precast_rc"
    OBJECT_CONSTRUCTION_BRICK = "brick"
    OBJECT_CONSTRUCTION_BLOCK = "block"
    OBJECT_CONSTRUCTION_STEEL_FRAME = "steel_frame"
    OBJECT_CONSTRUCTION_WOOD = "wood"
    OBJECT_CONSTRUCTION_MIXED = "mixed"
    OBJECT_CONSTRUCTION_OTHER = "other"
    OBJECT_CONSTRUCTION_CHOICES = [
        (OBJECT_CONSTRUCTION_CAST_RC, "Цутгамал төмөр бетон"),
        (OBJECT_CONSTRUCTION_PRECAST_RC, "Угсармал төмөр бетон"),
        (OBJECT_CONSTRUCTION_BRICK, "Тоосгон"),
        (OBJECT_CONSTRUCTION_BLOCK, "Блокон"),
        (OBJECT_CONSTRUCTION_STEEL_FRAME, "Төмөр карказан"),
        (OBJECT_CONSTRUCTION_WOOD, "Модон"),
        (OBJECT_CONSTRUCTION_MIXED, "Холимог хийцлэл"),
        (OBJECT_CONSTRUCTION_OTHER, "Бусад"),
    ]
    object_construction = models.CharField(
        max_length=30,
        choices=OBJECT_CONSTRUCTION_CHOICES,
        blank=True,
        default="",
    )
    object_floors = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Объектын давхар",
    )

    OBJECT_ELECTRICITY_CENTRAL = "central"
    OBJECT_ELECTRICITY_INDEPENDENT = "independent"
    OBJECT_ELECTRICITY_CONNECTABLE = "connectable"
    OBJECT_ELECTRICITY_NONE = "none"
    OBJECT_ELECTRICITY_CHOICES = [
        (OBJECT_ELECTRICITY_CENTRAL, "Төвийн шугамд холбогдсон"),
        (OBJECT_ELECTRICITY_INDEPENDENT, "Бие даасан эх үүсвэртэй"),
        (OBJECT_ELECTRICITY_CONNECTABLE, "Холбох боломжтой"),
        (OBJECT_ELECTRICITY_NONE, "Байхгүй"),
    ]
    object_electricity = models.JSONField(
        default=list,
        blank=True,
        help_text="Тог цахилгаан — олон сонголт",
    )

    OBJECT_WATER_CENTRAL = "central"
    OBJECT_WATER_SEPTIC = "septic"
    OBJECT_WATER_WELL = "well"
    OBJECT_WATER_PORTABLE = "portable"
    OBJECT_WATER_CONNECTABLE = "connectable"
    OBJECT_WATER_NONE = "none"
    OBJECT_WATER_CHOICES = [
        (OBJECT_WATER_CENTRAL, "Төвийн шугамд холбогдсон"),
        (OBJECT_WATER_SEPTIC, "Бохирын цооногтой"),
        (OBJECT_WATER_WELL, "Гүний худагтай"),
        (OBJECT_WATER_PORTABLE, "Зөөврийн ус"),
        (OBJECT_WATER_CONNECTABLE, "Холбох боломжтой"),
        (OBJECT_WATER_NONE, "Байхгүй"),
    ]
    object_water = models.JSONField(
        default=list,
        blank=True,
        help_text="Цэвэр бохир — олон сонголт",
    )

    OBJECT_HEATING_CENTRAL = "central"
    OBJECT_HEATING_LOW_PRESSURE = "low_pressure"
    OBJECT_HEATING_ELECTRIC = "electric"
    OBJECT_HEATING_STOVE = "stove"
    OBJECT_HEATING_OTHER = "other"
    OBJECT_HEATING_CHOICES = [
        (OBJECT_HEATING_CENTRAL, "Төвлөрсөн халаалт"),
        (OBJECT_HEATING_LOW_PRESSURE, "Нам даралтын зуух"),
        (OBJECT_HEATING_ELECTRIC, "Цахилгаан халаалт"),
        (OBJECT_HEATING_STOVE, "Галлагаатай"),
        (OBJECT_HEATING_OTHER, "Бусад"),
    ]
    object_heating = models.JSONField(
        default=list,
        blank=True,
        help_text="Дулаан хангамж — олон сонголт",
    )

    contact_phone = models.CharField(
        max_length=20,
        blank=True,
        default="",
        help_text="Энэ зар дээр харагдах утас",
    )

    specs = models.JSONField(
        default=dict,
        blank=True,
        help_text=(
            "Ангиллын нэмэлт мэдээлэл (Хаус, Үйлчилгээний талбай, Объект, Оффис): "
            "түлхүүр нь frontend-ийн category-specs схемээс."
        ),
    )

    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    is_verified = models.BooleanField(default=False)
    is_vip = models.BooleanField(default=False)

    # Сурталчилгаа (үнийн санал): Сэргээх, Яаралтай, Онцгой, VIP
    bumped_at = models.DateTimeField(
        null=True, blank=True, db_index=True, help_text="Сүүлд сэргээсэн огноо"
    )
    urgent_until = models.DateTimeField(null=True, blank=True)
    featured_until = models.DateTimeField(null=True, blank=True, db_index=True)
    vip_until = models.DateTimeField(null=True, blank=True, db_index=True)
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Зарын хугацаа дуусах огноо (багцаас хамаарна). Хоосон бол хязгааргүй.",
    )

    views_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active", db_index=True)

    thumbnail = models.ImageField(upload_to="properties/thumbnails/", blank=True, null=True)
    images = models.JSONField(default=list, blank=True)
    videos = models.JSONField(
        default=list,
        blank=True,
        help_text="Зар дээрх бичлэгийн URL жагсаалт",
    )

    LISTING_OWNER_OWNER = "owner"
    LISTING_OWNER_AGENT = "agent"
    LISTING_OWNER_COMPANY = "company"
    LISTING_OWNER_CHOICES = [
        (LISTING_OWNER_OWNER, "Эзэн"),
        (LISTING_OWNER_AGENT, "Агент"),
        (LISTING_OWNER_COMPANY, "Компани"),
    ]

    listing_owner_type = models.CharField(
        max_length=20,
        choices=LISTING_OWNER_CHOICES,
        default=LISTING_OWNER_OWNER,
        db_index=True,
    )

    VIS_PUBLIC = "public"
    VIS_COMPANY = "company"
    VIS_NETWORK = "network"
    VISIBILITY_CHOICES = [
        (VIS_PUBLIC, "Нийтэд (Public)"),
        (VIS_COMPANY, "Company дотор"),
        (VIS_NETWORK, "Нийт company"),
    ]

    visibility_scopes = models.JSONField(
        default=default_visibility_scopes,
        blank=True,
        help_text="public | company | network — олон сонголт зөвшөөрнө",
    )

    agent = models.ForeignKey(
        "accounts.Agent",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="properties",
    )
    posted_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="posted_properties",
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Үл хөдлөх хөрөнгө"
        verbose_name_plural = "Үл хөдлөх хөрөнгүүд"

    @property
    def slug(self):
        return build_slug(self.title, self.public_id)

    def get_view_direction_labels(self):
        labels = dict(self.VIEW_DIRECTION_CHOICES)
        return [
            labels.get(value, value)
            for value in (self.view_directions or [])
            if value and value in labels
        ]

    @property
    def view_directions_display(self):
        return ", ".join(self.get_view_direction_labels())

    def _choice_labels(self, values, choices):
        labels = dict(choices)
        return [
            labels.get(value, value)
            for value in (values or [])
            if value and value in labels
        ]

    def get_object_electricity_labels(self):
        return self._choice_labels(self.object_electricity, self.OBJECT_ELECTRICITY_CHOICES)

    def get_object_water_labels(self):
        return self._choice_labels(self.object_water, self.OBJECT_WATER_CHOICES)

    def get_object_heating_labels(self):
        return self._choice_labels(self.object_heating, self.OBJECT_HEATING_CHOICES)

    @property
    def object_electricity_display(self):
        return ", ".join(self.get_object_electricity_labels())

    @property
    def object_water_display(self):
        return ", ".join(self.get_object_water_labels())

    @property
    def object_heating_display(self):
        return ", ".join(self.get_object_heating_labels())

    def clear_object_details(self):
        self.object_area_m2 = None
        self.object_year_built = None
        self.object_construction = ""
        self.object_floors = None
        self.object_electricity = []
        self.object_water = []
        self.object_heating = []

    @property
    def is_expired(self):
        from django.utils import timezone

        return bool(self.expires_at and self.expires_at <= timezone.now())

    def __str__(self):
        return self.title


class PropertyViewEvent(models.Model):
    """Individual property page view for staff analytics."""

    property = models.ForeignKey(
        Property,
        on_delete=models.CASCADE,
        related_name="view_events",
    )
    viewer = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="property_view_events",
    )
    viewer_key = models.CharField(
        max_length=64,
        db_index=True,
        help_text="u:{user_id} or a:{anon_uuid}",
    )
    session_key = models.CharField(max_length=64, blank=True, default="")
    ip_hash = models.CharField(max_length=64, blank=True, default="")
    user_agent = models.CharField(max_length=255, blank=True, default="")
    viewed_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-viewed_at"]
        verbose_name = "Зарын үзэлт"
        verbose_name_plural = "Зарын үзэлтүүд"
        indexes = [
            models.Index(fields=["property", "viewer_key"]),
            models.Index(fields=["property", "viewed_at"]),
        ]

    def __str__(self):
        return f"{self.property_id} · {self.viewer_key} @ {self.viewed_at}"
