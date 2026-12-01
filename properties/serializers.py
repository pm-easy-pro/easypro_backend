from rest_framework import serializers

from accounts.models import Agent
from accounts.serializers import AgentSummarySerializer, PropertyAgentSerializer, UserSerializer
from locations.serializers import LocationSerializer

from .models import Property


def empty_object_details():
    return {
        "object_area_m2": None,
        "object_price": None,
        "object_price_negotiable": False,
        "object_year_built": None,
        "object_construction": "",
        "object_floors": None,
        "object_electricity": [],
        "object_water": [],
        "object_heating": [],
    }


def clean_choice_list(value, choices, field_label):
    if value is None:
        return []
    if isinstance(value, str):
        import json

        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            value = [v.strip() for v in value.split(",") if v.strip()]
    if not isinstance(value, list):
        raise serializers.ValidationError(f"{field_label} жагсаалт байх ёстой.")
    valid = {choice[0] for choice in choices}
    cleaned: list[str] = []
    for item in value:
        if item not in valid:
            raise serializers.ValidationError(f"Буруу сонголт: {item}")
        if item not in cleaned:
            cleaned.append(item)
    return cleaned


class PropertyListSerializer(serializers.ModelSerializer):
    listing_type_display = serializers.CharField(source="get_listing_type_display", read_only=True)
    property_type_display = serializers.CharField(source="get_property_type_display", read_only=True)
    condition_display = serializers.CharField(source="get_condition_display", read_only=True)
    view_directions_display = serializers.SerializerMethodField()
    listing_owner_display = serializers.CharField(
        source="get_listing_owner_type_display", read_only=True
    )
    land_right_type_display = serializers.CharField(
        source="get_land_right_type_display", read_only=True
    )
    land_use_type_display = serializers.CharField(
        source="get_land_use_type_display", read_only=True
    )
    object_construction_display = serializers.CharField(
        source="get_object_construction_display", read_only=True
    )
    object_electricity_display = serializers.CharField(
        source="object_electricity_display", read_only=True
    )
    object_water_display = serializers.CharField(
        source="object_water_display", read_only=True
    )
    object_heating_display = serializers.CharField(
        source="object_heating_display", read_only=True
    )
    thumbnail_url = serializers.SerializerMethodField()
    location_detail = LocationSerializer(source="location", read_only=True)
    agent_detail = PropertyAgentSerializer(source="agent", read_only=True)

    class Meta:
        model = Property
        fields = [
            "id",
            "title",
            "listing_type",
            "listing_type_display",
            "property_type",
            "property_type_display",
            "condition",
            "condition_display",
            "listing_owner_type",
            "listing_owner_display",
            "agent",
            "agent_detail",
            "district",
            "official_address",
            "unofficial_addresses",
            "location",
            "location_detail",
            "price",
            "area_m2",
            "room_count",
            "floor",
            "total_floor",
            "has_elevator",
            "window_count",
            "bathroom_count",
            "view_directions",
            "view_directions_display",
            "garage",
            "building_type",
            "balcony",
            "furnished",
            "payment_terms",
            "year_built",
            "parcel_number",
            "land_right_type",
            "land_right_type_display",
            "land_contract_start",
            "land_contract_end",
            "land_use_type",
            "land_use_type_display",
            "has_object",
            "object_area_m2",
            "object_price",
            "object_price_negotiable",
            "object_year_built",
            "object_construction",
            "object_construction_display",
            "object_floors",
            "object_electricity",
            "object_electricity_display",
            "object_water",
            "object_water_display",
            "object_heating",
            "object_heating_display",
            "contact_phone",
            "latitude",
            "longitude",
            "is_verified",
            "is_vip",
            "views_count",
            "status",
            "thumbnail_url",
            "images",
            "videos",
            "visibility_scopes",
            "created_at",
        ]

    def get_view_directions_display(self, obj):
        return obj.view_directions_display

    def get_thumbnail_url(self, obj):
        request = self.context.get("request")
        if obj.thumbnail:
            url = obj.thumbnail.url
            if request:
                return request.build_absolute_uri(url)
            return url
        if obj.images:
            return obj.images[0]
        return None


class PropertyDetailSerializer(PropertyListSerializer):
    description = serializers.CharField()
    posted_by_detail = UserSerializer(source="posted_by", read_only=True)
    related_properties = serializers.SerializerMethodField()

    class Meta(PropertyListSerializer.Meta):
        fields = PropertyListSerializer.Meta.fields + [
            "description",
            "updated_at",
            "posted_by",
            "posted_by_detail",
            "related_properties",
        ]

    def get_related_properties(self, obj):
        related_qs = self.context.get("related_properties")
        if related_qs is None:
            return []
        return PropertyListSerializer(
            related_qs, many=True, context=self.context
        ).data


class PropertyCreateSerializer(serializers.ModelSerializer):
    unofficial_addresses = serializers.JSONField(required=False)
    images = serializers.JSONField(required=False)
    videos = serializers.JSONField(required=False)
    view_directions = serializers.JSONField(required=False)
    object_electricity = serializers.JSONField(required=False)
    object_water = serializers.JSONField(required=False)
    object_heating = serializers.JSONField(required=False)
    floor = serializers.IntegerField(required=False, allow_null=True)
    total_floor = serializers.IntegerField(required=False, allow_null=True)
    window_count = serializers.IntegerField(required=False, allow_null=True)
    bathroom_count = serializers.IntegerField(required=False, allow_null=True)
    year_built = serializers.IntegerField(required=False, allow_null=True)
    object_area_m2 = serializers.DecimalField(
        max_digits=10, decimal_places=2, required=False, allow_null=True
    )
    object_price = serializers.DecimalField(
        max_digits=14, decimal_places=0, required=False, allow_null=True
    )
    object_year_built = serializers.IntegerField(required=False, allow_null=True)
    object_floors = serializers.IntegerField(required=False, allow_null=True)
    room_count = serializers.IntegerField(required=False, allow_null=True, min_value=1)

    class Meta:
        model = Property
        fields = [
            "id",
            "title",
            "description",
            "listing_type",
            "property_type",
            "building_type",
            "condition",
            "district",
            "official_address",
            "unofficial_addresses",
            "location",
            "price",
            "area_m2",
            "room_count",
            "floor",
            "total_floor",
            "has_elevator",
            "window_count",
            "bathroom_count",
            "view_directions",
            "garage",
            "balcony",
            "furnished",
            "payment_terms",
            "year_built",
            "parcel_number",
            "land_right_type",
            "land_contract_start",
            "land_contract_end",
            "land_use_type",
            "has_object",
            "object_area_m2",
            "object_price",
            "object_price_negotiable",
            "object_year_built",
            "object_construction",
            "object_floors",
            "object_electricity",
            "object_water",
            "object_heating",
            "contact_phone",
            "latitude",
            "longitude",
            "thumbnail",
            "images",
            "videos",
            "listing_owner_type",
            "agent",
            "visibility_scopes",
        ]
        read_only_fields = ["id"]

    OPTIONAL_EMPTY_TO_NULL = (
        "floor",
        "total_floor",
        "window_count",
        "bathroom_count",
        "year_built",
        "room_count",
        "location",
        "agent",
        "land_contract_start",
        "land_contract_end",
        "object_area_m2",
        "object_price",
        "object_year_built",
        "object_floors",
    )

    ALLOWED_VISIBILITY = {
        Property.VIS_PUBLIC,
        Property.VIS_COMPANY,
        Property.VIS_NETWORK,
    }

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            data = data.copy()
        else:
            data = dict(data)
        for field in self.OPTIONAL_EMPTY_TO_NULL:
            if data.get(field) == "":
                data[field] = None
        return super().to_internal_value(data)

    def validate_visibility_scopes(self, value):
        if isinstance(value, str):
            import json

            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = [v.strip() for v in value.split(",") if v.strip()]
        if not value:
            return [Property.VIS_PUBLIC]
        cleaned = []
        for item in value:
            if item not in self.ALLOWED_VISIBILITY:
                raise serializers.ValidationError(f"Буруу visibility: {item}")
            if item not in cleaned:
                cleaned.append(item)
        if not cleaned:
            return [Property.VIS_PUBLIC]
        return cleaned

    def validate_room_count(self, value):
        if value is None:
            return 1
        return value

    def validate_unofficial_addresses(self, value):
        if isinstance(value, str):
            import json

            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return [a.strip() for a in value.split(",") if a.strip()]
        return value or []

    def validate_images(self, value):
        if isinstance(value, str):
            import json

            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return [u.strip() for u in value.split(",") if u.strip()]
        return value or []

    def validate_videos(self, value):
        if isinstance(value, str):
            import json

            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return [u.strip() for u in value.split(",") if u.strip()]
        return value or []

    def validate_view_directions(self, value):
        if value is None:
            return []
        if isinstance(value, str):
            import json

            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = [v.strip() for v in value.split(",") if v.strip()]
        valid = {choice[0] for choice in Property.VIEW_DIRECTION_CHOICES if choice[0]}
        cleaned: list[str] = []
        for item in value:
            if item not in valid:
                raise serializers.ValidationError(f"Буруу чиглэл: {item}")
            if item not in cleaned:
                cleaned.append(item)
        return cleaned

    def validate_object_electricity(self, value):
        return clean_choice_list(
            value, Property.OBJECT_ELECTRICITY_CHOICES, "Тог цахилгаан"
        )

    def validate_object_water(self, value):
        return clean_choice_list(value, Property.OBJECT_WATER_CHOICES, "Цэвэр бохир")

    def validate_object_heating(self, value):
        return clean_choice_list(
            value, Property.OBJECT_HEATING_CHOICES, "Дулаан хангамж"
        )

    def validate(self, attrs):
        owner_type = attrs.get("listing_owner_type", Property.LISTING_OWNER_OWNER)
        agent = attrs.get("agent")
        request = self.context.get("request")
        user = getattr(request, "user", None) if request else None
        profile = getattr(user, "agent_profile", None) if user else None

        if owner_type == Property.LISTING_OWNER_OWNER:
            if agent:
                raise serializers.ValidationError(
                    {"agent": "Эзэн өөрөө зар нэмэхэд агент сонгох шаардлагагүй."}
                )
            attrs["agent"] = None
        elif owner_type == Property.LISTING_OWNER_AGENT:
            if not agent:
                if profile and profile.agent_type == Agent.TYPE_INDIVIDUAL:
                    attrs["agent"] = profile
                    agent = profile
                else:
                    raise serializers.ValidationError(
                        {"agent": "Агент профайл шаардлагатай. Агентээр бүртгүүлнэ үү."}
                    )
            elif agent.agent_type != Agent.TYPE_INDIVIDUAL:
                raise serializers.ValidationError({"agent": "Зөвхөн хувь хүний агент сонгоно уу."})
            agent = attrs.get("agent")
            if agent and agent.membership_status != Agent.MEMBERSHIP_APPROVED:
                raise serializers.ValidationError(
                    {
                        "listing_owner_type": (
                            "Агент бүртгэл company admin-ийн зөвшөөрлийг хүлээж байна. "
                            "Зөвшөөрөгдсөний дараа зар нэмнэ үү."
                        )
                    }
                )
        elif owner_type == Property.LISTING_OWNER_COMPANY:
            if not agent:
                if profile and profile.agent_type == Agent.TYPE_ORGANIZATION:
                    attrs["agent"] = profile
                else:
                    raise serializers.ValidationError(
                        {"agent": "Компанийн профайл шаардлагатай. Компаниар бүртгүүлнэ үү."}
                    )
            elif agent.agent_type != Agent.TYPE_ORGANIZATION:
                raise serializers.ValidationError({"agent": "Зөвхөн байгууллага сонгоно уу."})

        property_type = attrs.get(
            "property_type",
            getattr(self.instance, "property_type", None) if self.instance else None,
        )
        if property_type == Property.PROPERTY_LAND:
            listing_type = attrs.get(
                "listing_type",
                getattr(self.instance, "listing_type", None) if self.instance else None,
            )
            if listing_type == Property.LISTING_RENT:
                raise serializers.ValidationError(
                    {"listing_type": "Газар зөвхөн зарна байж болно."}
                )
            land_right = attrs.get(
                "land_right_type",
                getattr(self.instance, "land_right_type", "") if self.instance else "",
            )
            if not land_right:
                raise serializers.ValidationError(
                    {"land_right_type": "Эрхийн төрөл сонгоно уу."}
                )
            if not attrs.get("land_use_type") and not (
                self.instance and self.instance.land_use_type
            ):
                raise serializers.ValidationError(
                    {"land_use_type": "Газар ашиглалтын төрөл сонгоно уу."}
                )
            if land_right in (Property.LAND_RIGHT_POSSESSION, Property.LAND_RIGHT_USE):
                start = attrs.get("land_contract_start")
                end = attrs.get("land_contract_end")
                if self.instance:
                    if start is None:
                        start = self.instance.land_contract_start
                    if end is None:
                        end = self.instance.land_contract_end
                if start and end and start > end:
                    raise serializers.ValidationError(
                        {"land_contract_end": "Дуусах огноо эхлэх огнооноос хойш байх ёстой."}
                    )
            else:
                attrs["land_contract_start"] = None
                attrs["land_contract_end"] = None
            attrs["view_directions"] = []
            if "has_object" not in attrs and not self.instance:
                attrs["has_object"] = False

            has_object = attrs.get(
                "has_object",
                getattr(self.instance, "has_object", False) if self.instance else False,
            )
            if has_object:
                object_area = attrs.get(
                    "object_area_m2",
                    getattr(self.instance, "object_area_m2", None) if self.instance else None,
                )
                if object_area is None or object_area == "":
                    raise serializers.ValidationError(
                        {"object_area_m2": "Объектын хэмжээ оруулна уу."}
                    )
                negotiable = attrs.get(
                    "object_price_negotiable",
                    getattr(self.instance, "object_price_negotiable", False)
                    if self.instance
                    else False,
                )
                object_price = attrs.get(
                    "object_price",
                    getattr(self.instance, "object_price", None) if self.instance else None,
                )
                if not negotiable and (object_price is None or object_price == ""):
                    raise serializers.ValidationError(
                        {"object_price": "Үнэ оруулна уу эсвэл тохиролцоно гэж тэмдэглэнэ үү."}
                    )
                if negotiable:
                    attrs["object_price"] = None
                object_year = attrs.get(
                    "object_year_built",
                    getattr(self.instance, "object_year_built", None) if self.instance else None,
                )
                if object_year is None or object_year == "":
                    raise serializers.ValidationError(
                        {"object_year_built": "Ашиглалтад орсон он оруулна уу."}
                    )
                construction = attrs.get(
                    "object_construction",
                    getattr(self.instance, "object_construction", "") if self.instance else "",
                )
                if not construction:
                    raise serializers.ValidationError(
                        {"object_construction": "Объектын хийцлэл сонгоно уу."}
                    )
                object_floors = attrs.get(
                    "object_floors",
                    getattr(self.instance, "object_floors", None) if self.instance else None,
                )
                if object_floors is None or object_floors == "":
                    raise serializers.ValidationError(
                        {"object_floors": "Объектын давхар оруулна уу."}
                    )
                electricity = attrs.get(
                    "object_electricity",
                    getattr(self.instance, "object_electricity", None) if self.instance else None,
                )
                if not electricity:
                    raise serializers.ValidationError(
                        {"object_electricity": "Тог цахилгаан сонгоно уу."}
                    )
                water = attrs.get(
                    "object_water",
                    getattr(self.instance, "object_water", None) if self.instance else None,
                )
                if not water:
                    raise serializers.ValidationError(
                        {"object_water": "Цэвэр бохир сонгоно уу."}
                    )
                heating = attrs.get(
                    "object_heating",
                    getattr(self.instance, "object_heating", None) if self.instance else None,
                )
                if not heating:
                    raise serializers.ValidationError(
                        {"object_heating": "Дулаан хангамж сонгоно уу."}
                    )
            else:
                attrs.update(empty_object_details())
        else:
            attrs["has_object"] = False
            attrs.update(empty_object_details())

        phone = attrs.get("contact_phone")
        if phone is not None:
            digits = "".join(ch for ch in str(phone) if ch.isdigit())
            attrs["contact_phone"] = digits[:20]

        return attrs

    def create(self, validated_data):
        validated_data.setdefault("status", "active")
        validated_data.setdefault("is_active", True)
        validated_data.setdefault("room_count", 1)
        # ImageField cannot accept remote URLs from JSON create
        validated_data.pop("thumbnail", None)
        return super().create(validated_data)


class PropertyManageSerializer(serializers.ModelSerializer):
    listing_type_display = serializers.CharField(source="get_listing_type_display", read_only=True)
    property_type_display = serializers.CharField(source="get_property_type_display", read_only=True)
    condition_display = serializers.CharField(source="get_condition_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    listing_owner_display = serializers.CharField(
        source="get_listing_owner_type_display", read_only=True
    )
    land_right_type_display = serializers.CharField(
        source="get_land_right_type_display", read_only=True
    )
    land_use_type_display = serializers.CharField(
        source="get_land_use_type_display", read_only=True
    )
    object_construction_display = serializers.CharField(
        source="get_object_construction_display", read_only=True
    )
    object_electricity_display = serializers.CharField(
        source="object_electricity_display", read_only=True
    )
    object_water_display = serializers.CharField(
        source="object_water_display", read_only=True
    )
    object_heating_display = serializers.CharField(
        source="object_heating_display", read_only=True
    )
    thumbnail_url = serializers.SerializerMethodField()
    agent_detail = AgentSummarySerializer(source="agent", read_only=True)
    posted_by_detail = UserSerializer(source="posted_by", read_only=True)
    unofficial_addresses = serializers.JSONField(required=False)
    images = serializers.JSONField(required=False)
    videos = serializers.JSONField(required=False)
    payment_terms = serializers.JSONField(required=False)
    view_directions = serializers.JSONField(required=False)
    object_electricity = serializers.JSONField(required=False)
    object_water = serializers.JSONField(required=False)
    object_heating = serializers.JSONField(required=False)

    class Meta:
        model = Property
        fields = [
            "id",
            "title",
            "description",
            "listing_type",
            "listing_type_display",
            "property_type",
            "property_type_display",
            "building_type",
            "condition",
            "condition_display",
            "district",
            "official_address",
            "unofficial_addresses",
            "location",
            "price",
            "area_m2",
            "room_count",
            "floor",
            "total_floor",
            "has_elevator",
            "window_count",
            "bathroom_count",
            "view_directions",
            "garage",
            "balcony",
            "furnished",
            "payment_terms",
            "year_built",
            "parcel_number",
            "land_right_type",
            "land_right_type_display",
            "land_contract_start",
            "land_contract_end",
            "land_use_type",
            "land_use_type_display",
            "has_object",
            "object_area_m2",
            "object_price",
            "object_price_negotiable",
            "object_year_built",
            "object_construction",
            "object_construction_display",
            "object_floors",
            "object_electricity",
            "object_electricity_display",
            "object_water",
            "object_water_display",
            "object_heating",
            "object_heating_display",
            "contact_phone",
            "latitude",
            "longitude",
            "is_verified",
            "is_vip",
            "views_count",
            "status",
            "status_display",
            "thumbnail",
            "thumbnail_url",
            "images",
            "videos",
            "listing_owner_type",
            "listing_owner_display",
            "agent",
            "agent_detail",
            "posted_by",
            "posted_by_detail",
            "visibility_scopes",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["views_count", "created_at", "updated_at"]

    OPTIONAL_EMPTY_TO_NULL = (
        "floor",
        "total_floor",
        "window_count",
        "bathroom_count",
        "year_built",
        "latitude",
        "longitude",
        "location",
        "agent",
        "land_contract_start",
        "land_contract_end",
        "object_area_m2",
        "object_price",
        "object_year_built",
        "object_floors",
    )

    def to_internal_value(self, data):
        if hasattr(data, "copy"):
            data = data.copy()
        else:
            data = dict(data)
        for field in self.OPTIONAL_EMPTY_TO_NULL:
            if data.get(field) == "":
                data[field] = None
        return super().to_internal_value(data)

    def get_thumbnail_url(self, obj):
        request = self.context.get("request")
        if obj.thumbnail:
            url = obj.thumbnail.url
            return request.build_absolute_uri(url) if request else url
        if obj.images:
            return obj.images[0]
        return None

    def validate_unofficial_addresses(self, value):
        if isinstance(value, str):
            import json

            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return [a.strip() for a in value.split(",") if a.strip()]
        return value or []

    def validate_images(self, value):
        if isinstance(value, str):
            import json

            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return [u.strip() for u in value.split(",") if u.strip()]
        return value or []

    def validate_videos(self, value):
        if isinstance(value, str):
            import json

            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return [u.strip() for u in value.split(",") if u.strip()]
        return value or []

    def validate_view_directions(self, value):
        if value is None:
            return []
        if isinstance(value, str):
            import json

            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = [v.strip() for v in value.split(",") if v.strip()]
        valid = {choice[0] for choice in Property.VIEW_DIRECTION_CHOICES if choice[0]}
        cleaned: list[str] = []
        for item in value:
            if item not in valid:
                raise serializers.ValidationError(f"Буруу чиглэл: {item}")
            if item not in cleaned:
                cleaned.append(item)
        return cleaned

    def validate_object_electricity(self, value):
        return clean_choice_list(
            value, Property.OBJECT_ELECTRICITY_CHOICES, "Тог цахилгаан"
        )

    def validate_object_water(self, value):
        return clean_choice_list(value, Property.OBJECT_WATER_CHOICES, "Цэвэр бохир")

    def validate_object_heating(self, value):
        return clean_choice_list(
            value, Property.OBJECT_HEATING_CHOICES, "Дулаан хангамж"
        )

    def validate_visibility_scopes(self, value):
        if isinstance(value, str):
            import json

            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = [v.strip() for v in value.split(",") if v.strip()]
        if not value:
            return [Property.VIS_PUBLIC]
        allowed = {
            Property.VIS_PUBLIC,
            Property.VIS_COMPANY,
            Property.VIS_NETWORK,
        }
        cleaned = []
        for item in value:
            if item not in allowed:
                raise serializers.ValidationError(f"Буруу visibility: {item}")
            if item not in cleaned:
                cleaned.append(item)
        return cleaned or [Property.VIS_PUBLIC]

    def validate(self, attrs):
        property_type = attrs.get(
            "property_type",
            getattr(self.instance, "property_type", None) if self.instance else None,
        )
        listing_type = attrs.get(
            "listing_type",
            getattr(self.instance, "listing_type", None) if self.instance else None,
        )
        if property_type == Property.PROPERTY_LAND and listing_type == Property.LISTING_RENT:
            raise serializers.ValidationError(
                {"listing_type": "Газар зөвхөн зарна байж болно."}
            )

        if property_type != Property.PROPERTY_LAND:
            attrs["has_object"] = False
            attrs.update(empty_object_details())
        else:
            has_object = attrs.get(
                "has_object",
                getattr(self.instance, "has_object", False) if self.instance else False,
            )
            if has_object:
                negotiable = attrs.get(
                    "object_price_negotiable",
                    getattr(self.instance, "object_price_negotiable", False)
                    if self.instance
                    else False,
                )
                if negotiable:
                    attrs["object_price"] = None
            elif "has_object" in attrs and not has_object:
                attrs.update(empty_object_details())
        return attrs

    def create(self, validated_data):
        validated_data.setdefault("status", "active")
        validated_data.setdefault("is_active", True)
        validated_data.setdefault("visibility_scopes", [Property.VIS_PUBLIC])
        return super().create(validated_data)
