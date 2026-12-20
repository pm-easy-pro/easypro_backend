import re

from django.db.models import Q
from django_filters import rest_framework as filters

from .models import Property


# Хайлтын үгээр ангилал таних: "оффис", "газар", "хаус" гэх мэт.
PROPERTY_TYPE_SEARCH_ALIASES = {
    Property.PROPERTY_LAND: ["газар", "land"],
    Property.PROPERTY_APARTMENT: ["орон сууц", "байр", "apartment"],
    Property.PROPERTY_HOUSE: ["хаус", "аос", "амины", "house"],
    Property.PROPERTY_COMMERCIAL: ["үйлчилгээний талбай", "үйлчилгээ", "commercial"],
    Property.PROPERTY_OBJECT: ["объект", "object"],
    Property.PROPERTY_OFFICE: ["оффис", "офис", "office"],
}


def property_types_matching(text: str) -> list[str]:
    """Хайлтын текстэд ангиллын нэр орсон бол тэр ангиллуудыг буцаана."""
    needle = (text or "").strip().lower()
    if len(needle) < 3:
        return []
    matched = []
    for value, aliases in PROPERTY_TYPE_SEARCH_ALIASES.items():
        for alias in aliases:
            # Бүтэн үгээр ("оффис зарна") эсвэл бичиж буй эхлэлээр ("оффи").
            whole_word = re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", needle)
            if whole_word or alias.startswith(needle):
                matched.append(value)
                break
    return matched


class PropertyFilter(filters.FilterSet):
    listing_type = filters.CharFilter(field_name="listing_type")
    district = filters.CharFilter(field_name="district")
    property_type = filters.CharFilter(field_name="property_type")
    condition = filters.CharFilter(field_name="condition")
    room_count = filters.NumberFilter(field_name="room_count")
    room_count_min = filters.NumberFilter(field_name="room_count", lookup_expr="gte")
    price_min = filters.NumberFilter(field_name="price", lookup_expr="gte")
    price_max = filters.NumberFilter(field_name="price", lookup_expr="lte")
    area_min = filters.NumberFilter(field_name="area_m2", lookup_expr="gte")
    area_max = filters.NumberFilter(field_name="area_m2", lookup_expr="lte")
    location = filters.CharFilter(method="filter_location")
    locations = filters.CharFilter(method="filter_locations")
    search = filters.CharFilter(method="filter_search")
    payment_terms = filters.CharFilter(method="filter_payment_terms")
    is_verified = filters.BooleanFilter(field_name="is_verified")
    is_vip = filters.BooleanFilter(method="filter_is_vip")
    promoted = filters.CharFilter(method="filter_promoted")
    has_object = filters.BooleanFilter(field_name="has_object")
    agent = filters.NumberFilter(field_name="agent_id")
    posted_by = filters.NumberFilter(field_name="posted_by_id")
    mine = filters.BooleanFilter(method="filter_mine")
    exclude_property_type = filters.CharFilter(method="filter_exclude_property_type")

    # Үндсэн баганын нэмэлт шүүлтүүр (ангилал бүрийн шүүлтүүрт хэрэглэнэ)
    year_built_min = filters.NumberFilter(field_name="year_built", lookup_expr="gte")
    year_built_max = filters.NumberFilter(field_name="year_built", lookup_expr="lte")
    floor_min = filters.NumberFilter(field_name="floor", lookup_expr="gte")
    floor_max = filters.NumberFilter(field_name="floor", lookup_expr="lte")
    total_floor_min = filters.NumberFilter(field_name="total_floor", lookup_expr="gte")
    total_floor_max = filters.NumberFilter(field_name="total_floor", lookup_expr="lte")
    bathroom_count_min = filters.NumberFilter(field_name="bathroom_count", lookup_expr="gte")
    building_type_in = filters.CharFilter(method="filter_csv_in", field_name="building_type")
    condition_in = filters.CharFilter(method="filter_csv_in", field_name="condition")
    land_right_type = filters.CharFilter(method="filter_csv_in", field_name="land_right_type")
    land_use_type = filters.CharFilter(method="filter_csv_in", field_name="land_use_type")
    garage = filters.BooleanFilter(field_name="garage")
    balcony = filters.BooleanFilter(field_name="balcony")
    furnished = filters.BooleanFilter(field_name="furnished")
    has_elevator = filters.BooleanFilter(field_name="has_elevator")
    view_directions = filters.CharFilter(method="filter_view_directions")

    class Meta:
        model = Property
        fields = [
            "listing_type",
            "district",
            "property_type",
            "condition",
            "room_count",
        ]

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        return apply_spec_filters(queryset, self.data)

    def filter_csv_in(self, queryset, name, value):
        values = [v.strip() for v in str(value).split(",") if v.strip()]
        if not values:
            return queryset
        return queryset.filter(**{f"{name}__in": values})

    def filter_view_directions(self, queryset, name, value):
        values = [v.strip() for v in str(value).split(",") if v.strip()]
        if not values:
            return queryset
        q = Q()
        for v in values:
            q |= Q(view_directions__contains=[v])
        return queryset.filter(q)

    def filter_location(self, queryset, name, value):
        return self._filter_by_location_terms(queryset, [value])

    def filter_locations(self, queryset, name, value):
        terms = [t.strip() for t in value.split(",") if t.strip()]
        return self._filter_by_location_terms(queryset, terms)

    def _filter_by_location_terms(self, queryset, terms):
        if not terms:
            return queryset
        q = Q()
        for term in terms:
            q |= (
                Q(official_address__icontains=term)
                | Q(unofficial_addresses__icontains=term)
                | Q(district__icontains=term)
                | Q(location__official_address__icontains=term)
                | Q(location__aliases__name__icontains=term)
            )
        return queryset.filter(q).distinct()

    def filter_is_vip(self, queryset, name, value):
        from django.utils import timezone

        vip_q = Q(vip_until__gt=timezone.now()) | Q(is_vip=True, vip_until__isnull=True)
        return queryset.filter(vip_q) if value else queryset.exclude(vip_q)

    def filter_promoted(self, queryset, name, value):
        """promoted=vip | featured | urgent — идэвхтэй сурталчилгаатай зарууд."""
        from django.utils import timezone

        now = timezone.now()
        if value == "vip":
            return self.filter_is_vip(queryset, name, True)
        if value == "featured":
            return queryset.filter(Q(featured_until__gt=now) | Q(vip_until__gt=now))
        if value == "urgent":
            return queryset.filter(urgent_until__gt=now)
        return queryset

    def filter_payment_terms(self, queryset, name, value):
        terms = [t.strip() for t in value.split(",") if t.strip()]
        if not terms:
            return queryset
        q = Q()
        for term in terms:
            q |= Q(payment_terms__contains=[term])
        return queryset.filter(q).distinct()

    def filter_search(self, queryset, name, value):
        value = (value or "").strip()
        if not value:
            return queryset
        q = (
            Q(title__icontains=value)
            | Q(description__icontains=value)
            | Q(official_address__icontains=value)
            | Q(unofficial_addresses__icontains=value)
            | Q(district__icontains=value)
            | Q(location__aliases__name__icontains=value)
        )
        matched_types = property_types_matching(value)
        if matched_types:
            q |= Q(property_type__in=matched_types)
        return queryset.filter(q).distinct()

    def filter_mine(self, queryset, name, value):
        if not value:
            return queryset
        request = getattr(self, "request", None)
        if not request or not request.user.is_authenticated:
            return queryset.none()
        from accounts.permissions import scoped_properties_queryset

        allowed_ids = scoped_properties_queryset(request.user).values_list("pk", flat=True)
        return queryset.filter(pk__in=allowed_ids)

    def filter_exclude_property_type(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.exclude(property_type=value)


SPEC_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
SPEC_MAX_PARAMS = 20


def apply_spec_filters(queryset, params):
    """`specs` JSON дээрх ангиллын шүүлтүүр.

    - `spec_<key>=a,b`      — утга нь a эсвэл b (chips / select)
    - `spec_<key>_all=a,b`  — жагсаалт a болон b-г хоёуланг агуулсан (онцлог)
    - `spec_<key>_min=10`   — тоон утга >= 10
    - `spec_<key>_max=99`   — тоон утга <= 99
    Түлхүүрийг regex-ээр шалгадаг тул ORM-ийн замд зөвхөн аюулгүй нэр орно.
    """
    used = 0
    for raw_key in list(params.keys()):
        if not raw_key.startswith("spec_") or used >= SPEC_MAX_PARAMS:
            continue
        value = params.get(raw_key)
        if value in (None, ""):
            continue
        name = raw_key[len("spec_"):]
        mode = "in"
        for suffix in ("_all", "_min", "_max"):
            if name.endswith(suffix):
                name, mode = name[: -len(suffix)], suffix[1:]
                break
        if not SPEC_KEY_RE.match(name) or "__" in name:
            continue
        used += 1
        if mode in ("min", "max"):
            try:
                number = float(value)
            except (TypeError, ValueError):
                continue
            lookup = "gte" if mode == "min" else "lte"
            queryset = queryset.filter(**{f"specs__{name}__{lookup}": number})
            continue
        values = [v.strip() for v in str(value).split(",") if v.strip()][:20]
        if not values:
            continue
        if mode == "all":
            for v in values:
                queryset = queryset.filter(**{f"specs__{name}__contains": v})
        else:
            queryset = queryset.filter(**{f"specs__{name}__in": values})
    return queryset


ORDERING_MAP = {
    "newest": "-created_at",
    "oldest": "created_at",
    "price_asc": "price",
    "price_desc": "-price",
    "area_desc": "-area_m2",
    "most_viewed": "-views_count",
}


class PropertyManageFilter(filters.FilterSet):
    """Dashboard-ын зарын жагсаалтын шүүлтүүр (`/properties/manage/`)."""

    internal = filters.BooleanFilter(method="filter_internal")
    older_than_days = filters.NumberFilter(method="filter_older_than_days")
    agent = filters.NumberFilter(field_name="agent_id")
    organization = filters.NumberFilter(method="filter_organization")

    class Meta:
        model = Property
        fields = ["listing_type", "property_type", "status", "is_vip", "is_verified", "district"]

    def filter_organization(self, queryset, name, value):
        # Компанийн зар: компанийн өөрийн нэр дээрх болон гишүүн агентуудын зар.
        return queryset.filter(Q(agent_id=value) | Q(agent__organization_id=value))

    def filter_internal(self, queryset, name, value):
        # Дотоод зар = нийтэд (public) харагддаггүй зар.
        public = Q(visibility_scopes__contains=Property.VIS_PUBLIC)
        return queryset.exclude(public) if value else queryset.filter(public)

    def filter_older_than_days(self, queryset, name, value):
        from datetime import timedelta

        from django.utils import timezone

        days = int(value)
        if days <= 0:
            return queryset
        return queryset.filter(created_at__lte=timezone.now() - timedelta(days=days))
