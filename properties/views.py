import hashlib
import re
import uuid
from datetime import timedelta

from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.db.models import Case, Count, F, IntegerField, Max, Min, Q, Value, When
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, generics, permissions, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Agent, User
from accounts.permissions import (
    IsAuthenticatedManageUser,
    IsStaffUser,
    get_company_admin_org,
    public_properties_queryset,
    scoped_properties_queryset,
    user_can_manage_property,
    user_can_view_property,
)
from locations.models import Location

from .filters import ORDERING_MAP, PropertyFilter, PropertyManageFilter
from .models import Property, PropertyViewEvent
from .slugs import parse_ref
from .serializers import (
    PropertyCreateSerializer,
    PropertyDetailSerializer,
    PropertyListSerializer,
    PropertyManageSerializer,
)
from .uploads import save_uploaded_images, save_uploaded_videos
from subscriptions import services as billing

VIEW_DEBOUNCE_MINUTES = 5
ANON_VIEWER_KEY_RE = re.compile(r"^a:[0-9a-fA-F-]{8,64}$")


def _client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return (request.META.get("REMOTE_ADDR") or "").strip()


def _hash_ip(ip: str) -> str:
    if not ip:
        return ""
    salt = getattr(settings, "SECRET_KEY", "")
    return hashlib.sha256(f"{salt}:{ip}".encode("utf-8")).hexdigest()


def _truncate_ua(request) -> str:
    return (request.META.get("HTTP_USER_AGENT") or "")[:255]


def _normalize_anon_viewer_key(raw: str | None) -> str | None:
    if not raw:
        return None
    value = str(raw).strip()
    if value.startswith("a:"):
        candidate = value
    else:
        candidate = f"a:{value}"
    if ANON_VIEWER_KEY_RE.match(candidate):
        return candidate
    return None


def with_promotion_ordering(qs, order_field="-created_at"):
    """VIP → Онцгой → бусад; дотроо сэргээсэн (bumped_at) огноогоор шинэ нь эхэнд."""
    now = timezone.now()
    qs = qs.annotate(
        promo_rank=Case(
            When(vip_until__gt=now, then=Value(2)),
            When(is_vip=True, vip_until__isnull=True, then=Value(2)),
            When(featured_until__gt=now, then=Value(1)),
            default=Value(0),
            output_field=IntegerField(),
        ),
        sort_at=Coalesce("bumped_at", "created_at"),
    )
    if order_field == "-created_at":
        return qs.order_by("-promo_rank", "-sort_at")
    return qs.order_by("-promo_rank", order_field)


def _raise_limit(exc):
    from rest_framework.exceptions import ValidationError

    raise ValidationError({"detail": exc.message, "code": exc.code})


def enforce_create_limits(user, validated_data):
    """Багцын хязгаар шалгаж, зарын дуусах хугацааг буцаана."""
    if user.is_staff:
        return None
    plan = billing.get_plan_for_user(user)
    try:
        billing.check_can_create_listing(
            user, plan, validated_data.get("images"), validated_data.get("videos")
        )
    except billing.LimitError as exc:
        _raise_limit(exc)
    return billing.listing_expiry_for(plan)


def get_related_properties(property_obj, limit=8):
    qs = public_properties_queryset().filter(
        property_type=property_obj.property_type,
    ).exclude(pk=property_obj.pk)
    if property_obj.location_id:
        qs = qs.filter(location_id=property_obj.location_id)
    else:
        qs = qs.filter(official_address=property_obj.official_address)
    return qs.select_related("location", "agent", "agent__organization")[:limit]


class PropertyListCreateView(generics.ListCreateAPIView):
    # `search` is handled by PropertyFilter.filter_search (addresses, location
    # aliases, category names). DRF SearchFilter also reads `search` and would
    # AND its narrower title/description match on top, hiding valid results.
    filter_backends = [DjangoFilterBackend]
    filterset_class = PropertyFilter

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

    def get_queryset(self):
        mine = self.request.query_params.get("mine", "").lower() in ("true", "1", "yes")
        if mine:
            user = self.request.user
            if user and user.is_authenticated:
                qs = scoped_properties_queryset(user)
            else:
                qs = Property.objects.none()
        else:
            qs = public_properties_queryset()
        billing.clear_expired_vip()
        ordering = self.request.query_params.get("ordering")
        order_field = ORDERING_MAP.get(ordering, "-created_at") if ordering else "-created_at"
        return with_promotion_ordering(qs, order_field)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return PropertyCreateSerializer
        return PropertyListSerializer

    def perform_create(self, serializer):
        user = self.request.user
        listing_owner_type = serializer.validated_data.get(
            "listing_owner_type", Property.LISTING_OWNER_OWNER
        )
        agent = serializer.validated_data.get("agent")

        if listing_owner_type == Property.LISTING_OWNER_OWNER:
            agent = None
        elif listing_owner_type == Property.LISTING_OWNER_AGENT:
            profile = getattr(user, "agent_profile", None)
            if profile and profile.agent_type == Agent.TYPE_INDIVIDUAL:
                agent = profile
        elif listing_owner_type == Property.LISTING_OWNER_COMPANY:
            profile = getattr(user, "agent_profile", None)
            if profile and profile.agent_type == Agent.TYPE_ORGANIZATION:
                agent = profile

        expires_at = enforce_create_limits(user, serializer.validated_data)
        serializer.save(posted_by=user, agent=agent, expires_at=expires_at)


class PropertyDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = PropertyDetailSerializer

    def get_queryset(self):
        return Property.objects.filter(is_active=True).select_related(
            "location", "agent", "agent__organization", "posted_by"
        )

    def get_object(self):
        # `ref` is "<slug>-<public_id>", a bare public_id, or a legacy numeric
        # pk (old shared links; the frontend redirects those to the slug URL).
        kind, value = parse_ref(self.kwargs.get("ref", ""))
        if kind is None:
            raise Http404
        return get_object_or_404(self.get_queryset(), **{kind: value})

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        if not user_can_view_property(request.user, instance):
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        related = list(get_related_properties(instance))
        serializer = self.get_serializer(
            instance,
            context={
                "request": request,
                "related_properties": related,
            },
        )
        return Response(serializer.data)


class PropertyViewRecordView(APIView):
    """Record a property page view from the client (auth or anonymous)."""

    permission_classes = [permissions.AllowAny]

    def post(self, request, pk):
        try:
            prop = Property.objects.get(pk=pk, is_active=True)
        except Property.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        if not user_can_view_property(request.user, prop):
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user if request.user and request.user.is_authenticated else None
        session_key = ""
        if user:
            viewer_key = f"u:{user.id}"
            viewer = user
        else:
            raw_key = (
                request.data.get("viewer_key")
                if hasattr(request, "data")
                else None
            ) or request.headers.get("X-Viewer-Key")
            viewer_key = _normalize_anon_viewer_key(raw_key)
            if not viewer_key:
                viewer_key = f"a:{uuid.uuid4()}"
            session_key = viewer_key[2:]
            viewer = None

        debounce_since = timezone.now() - timedelta(minutes=VIEW_DEBOUNCE_MINUTES)
        recent = PropertyViewEvent.objects.filter(
            property=prop,
            viewer_key=viewer_key,
            viewed_at__gte=debounce_since,
        ).exists()

        recorded = False
        if not recent:
            PropertyViewEvent.objects.create(
                property=prop,
                viewer=viewer,
                viewer_key=viewer_key,
                session_key=session_key,
                ip_hash=_hash_ip(_client_ip(request)),
                user_agent=_truncate_ua(request),
            )
            Property.objects.filter(pk=prop.pk).update(views_count=F("views_count") + 1)
            recorded = True

        prop.refresh_from_db(fields=["views_count"])
        return Response(
            {
                "recorded": recorded,
                "viewer_key": viewer_key,
                "views_count": prop.views_count,
            },
            status=status.HTTP_201_CREATED if recorded else status.HTTP_200_OK,
        )


class PropertyViewersAnalyticsView(APIView):
    """Staff-only per-listing viewer analytics."""

    permission_classes = [IsStaffUser]

    def get(self, request, pk):
        try:
            prop = Property.objects.get(pk=pk)
        except Property.DoesNotExist:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)

        now = timezone.now()
        since_7 = now - timedelta(days=7)
        since_30 = now - timedelta(days=30)
        events = PropertyViewEvent.objects.filter(property=prop)

        total_views = events.count()
        unique_viewers = events.values("viewer_key").distinct().count()
        authenticated_viewers = (
            events.exclude(viewer_id=None).values("viewer_key").distinct().count()
        )
        anonymous_viewers = (
            events.filter(viewer_id=None).values("viewer_key").distinct().count()
        )
        views_last_7_days = events.filter(viewed_at__gte=since_7).count()
        views_last_30_days = events.filter(viewed_at__gte=since_30).count()

        aggregated = (
            events.values("viewer_key")
            .annotate(
                view_count=Count("id"),
                first_viewed_at=Min("viewed_at"),
                last_viewed_at=Max("viewed_at"),
                views_last_7_days=Count("id", filter=Q(viewed_at__gte=since_7)),
                viewer_id=Max("viewer_id"),
            )
            .order_by("-view_count", "-last_viewed_at")
        )

        user_ids = [row["viewer_id"] for row in aggregated if row["viewer_id"]]
        users_by_id = {
            u.id: u
            for u in User.objects.filter(id__in=user_ids).only(
                "id", "first_name", "last_name", "username", "phone"
            )
        }

        viewers = []
        for row in aggregated:
            viewer_id = row["viewer_id"]
            user = users_by_id.get(viewer_id) if viewer_id else None
            is_anonymous = user is None
            if user:
                full_name = f"{user.first_name} {user.last_name}".strip()
                display_name = full_name or user.username or f"Хэрэглэгч #{user.id}"
                phone = user.phone or ""
            else:
                suffix = (row["viewer_key"] or "")[-6:]
                display_name = f"Зочин · {suffix}" if suffix else "Зочин"
                phone = ""

            viewers.append(
                {
                    "viewer_key": row["viewer_key"],
                    "is_anonymous": is_anonymous,
                    "display_name": display_name,
                    "phone": phone,
                    "user_id": viewer_id,
                    "view_count": row["view_count"],
                    "first_viewed_at": row["first_viewed_at"],
                    "last_viewed_at": row["last_viewed_at"],
                    "views_last_7_days": row["views_last_7_days"],
                }
            )

        daily_rows = (
            events.filter(viewed_at__gte=since_30)
            .annotate(day=TruncDate("viewed_at"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day")
        )
        counts_by_day = {
            row["day"].isoformat(): row["count"]
            for row in daily_rows
            if row["day"] is not None
        }
        daily = []
        for offset in range(29, -1, -1):
            day = (now - timedelta(days=offset)).date()
            key = day.isoformat()
            daily.append({"date": key, "count": counts_by_day.get(key, 0)})

        return Response(
            {
                "summary": {
                    "total_views": total_views,
                    "unique_viewers": unique_viewers,
                    "authenticated_viewers": authenticated_viewers,
                    "anonymous_viewers": anonymous_viewers,
                    "views_last_7_days": views_last_7_days,
                    "views_last_30_days": views_last_30_days,
                    "property_views_count": prop.views_count,
                },
                "viewers": viewers,
                "daily": daily,
            }
        )


class PropertyManageListCreateView(generics.ListCreateAPIView):
    serializer_class = PropertyManageSerializer
    permission_classes = [IsAuthenticatedManageUser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter]
    filterset_class = PropertyManageFilter
    search_fields = ["title", "official_address", "district", "description"]

    def get_queryset(self):
        return scoped_properties_queryset(self.request.user).order_by("-created_at")

    def perform_create(self, serializer):
        user = self.request.user
        agent = serializer.validated_data.get("agent")
        owner_type = serializer.validated_data.get(
            "listing_owner_type", Property.LISTING_OWNER_OWNER
        )
        org = get_company_admin_org(user)
        profile = getattr(user, "agent_profile", None)

        if user.is_staff:
            serializer.save(posted_by=user)
            return

        expires_at = enforce_create_limits(user, serializer.validated_data)

        if org:
            if owner_type == Property.LISTING_OWNER_COMPANY or not agent:
                agent = org
                owner_type = Property.LISTING_OWNER_COMPANY
            elif agent and agent.organization_id != org.id and agent.id != org.id:
                agent = org
                owner_type = Property.LISTING_OWNER_COMPANY
            serializer.save(
                posted_by=user,
                agent=agent,
                listing_owner_type=owner_type,
                is_verified=False,
                expires_at=expires_at,
            )
            return

        if profile and profile.agent_type == Agent.TYPE_INDIVIDUAL:
            serializer.save(
                posted_by=user,
                agent=profile,
                listing_owner_type=Property.LISTING_OWNER_AGENT,
                is_verified=False,
                expires_at=expires_at,
            )
            return

        serializer.save(
            posted_by=user,
            agent=None,
            listing_owner_type=Property.LISTING_OWNER_OWNER,
            is_verified=False,
            expires_at=expires_at,
        )


class PropertyManageDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = PropertyManageSerializer
    permission_classes = [IsAuthenticatedManageUser]

    def get_queryset(self):
        return scoped_properties_queryset(self.request.user)

    def perform_update(self, serializer):
        user = self.request.user
        if user.is_staff:
            serializer.save()
            return

        serializer.validated_data.pop("is_verified", None)
        # VIP зөвхөн төлбөр/кредитээр (subscriptions/promote) идэвхжинэ.
        serializer.validated_data.pop("is_vip", None)

        if "images" in serializer.validated_data or "videos" in serializer.validated_data:
            plan = billing.get_plan_for_user(user)
            try:
                billing.check_listing_media(
                    plan,
                    serializer.validated_data.get("images"),
                    serializer.validated_data.get("videos"),
                )
            except billing.LimitError as exc:
                _raise_limit(exc)

        agent = serializer.validated_data.get("agent", serializer.instance.agent)
        org = get_company_admin_org(user)
        if org:
            if agent and agent.id != org.id and getattr(agent, "organization_id", None) != org.id:
                serializer.validated_data.pop("agent", None)
        else:
            serializer.validated_data.pop("agent", None)
            serializer.validated_data.pop("listing_owner_type", None)

        serializer.save()

    def perform_destroy(self, instance):
        if not user_can_manage_property(self.request.user, instance):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Энэ зарыг удирдах эрхгүй.")
        instance.is_active = False
        instance.status = "archived"
        instance.save(update_fields=["is_active", "status", "updated_at"])


class PropertyRenewView(APIView):
    """Хугацаа дууссан (эсвэл дуусах гэж буй) зарыг багцын хугацаагаар сунгана."""

    permission_classes = [IsAuthenticatedManageUser]

    def post(self, request, pk):
        prop = scoped_properties_queryset(request.user).filter(pk=pk).first()
        if not prop or not user_can_manage_property(request.user, prop):
            return Response({"detail": "Зар олдсонгүй."}, status=status.HTTP_404_NOT_FOUND)
        plan = billing.get_plan_for_user(request.user)
        if not request.user.is_staff and prop.is_expired:
            # Дууссан зар дахин идэвхтэй тоонд орно — хязгаар шалгана.
            try:
                billing.check_can_create_listing(request.user, plan)
            except billing.LimitError as exc:
                _raise_limit(exc)
        prop.expires_at = billing.listing_expiry_for(plan)
        fields = ["expires_at", "updated_at"]
        if prop.status == "archived" or not prop.is_active:
            prop.status = "active"
            prop.is_active = True
            fields += ["status", "is_active"]
        prop.save(update_fields=fields)
        return Response(
            {
                "message": f"Зар {plan.listing_duration_days} хоногоор сунгагдлаа.",
                "expires_at": prop.expires_at,
            }
        )


class LocationListView(generics.ListAPIView):
    from locations.serializers import LocationSerializer

    serializer_class = LocationSerializer
    queryset = Location.objects.filter(is_active=True).prefetch_related("aliases")
    filter_backends = [filters.SearchFilter]
    search_fields = ["official_address", "aliases__name", "district"]


class FilterOptionsView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        districts = (
            Property.objects.filter(is_active=True, status="active")
            .values_list("district", flat=True)
            .distinct()
            .order_by("district")
        )
        locations = Location.objects.filter(is_active=True).prefetch_related("aliases")
        from locations.serializers import LocationSerializer

        return Response(
            {
                "listing_types": [
                    {"value": c[0], "label": c[1]} for c in Property.LISTING_CHOICES
                ],
                "property_types": [
                    {"value": c[0], "label": c[1]} for c in Property.PROPERTY_CHOICES
                ],
                "real_estate_types": [
                    {"value": c[0], "label": c[1]}
                    for c in Property.PROPERTY_CHOICES
                    if c[0] != Property.PROPERTY_LAND
                ],
                "land_types": [
                    {"value": c[0], "label": c[1]}
                    for c in Property.PROPERTY_CHOICES
                    if c[0] == Property.PROPERTY_LAND
                ],
                "conditions": [
                    {"value": c[0], "label": c[1]} for c in Property.CONDITION_CHOICES
                ],
                "view_directions": [
                    {"value": c[0], "label": c[1]}
                    for c in Property.VIEW_DIRECTION_CHOICES
                    if c[0]
                ],
                "listing_owner_types": [
                    {"value": c[0], "label": c[1]} for c in Property.LISTING_OWNER_CHOICES
                ],
                "districts": [
                    {"value": d, "label": d.replace("_", " ").title()} for d in districts if d
                ],
                "district_choices": [
                    {"value": c[0], "label": c[1]} for c in Location.DISTRICT_CHOICES
                ],
                "payment_terms": [
                    {"value": c[0], "label": c[1]} for c in Property.PAYMENT_TERM_CHOICES
                ],
                "ordering": [
                    {"value": "newest", "label": "Шинээр нэмэгдсэн"},
                    {"value": "oldest", "label": "Хуучин"},
                    {"value": "price_asc", "label": "Үнэ өсөх"},
                    {"value": "price_desc", "label": "Үнэ буурах"},
                    {"value": "area_desc", "label": "Талбай их"},
                    {"value": "most_viewed", "label": "Их үзсэн"},
                ],
                "locations": LocationSerializer(locations, many=True).data,
            }
        )


class PropertyImageUploadView(APIView):
    """Upload one or more property images; returns public media URLs."""

    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        files = request.FILES.getlist("files")
        if not files and request.FILES.get("file"):
            files = [request.FILES["file"]]
        if not files:
            return Response(
                {"detail": "Зураг сонгоно уу (files)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            urls = save_uploaded_images(files, request=request)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response({"urls": urls}, status=status.HTTP_201_CREATED)


class PropertyVideoUploadView(APIView):
    """Upload one or more property videos; returns public media URLs."""

    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        files = request.FILES.getlist("files")
        if not files and request.FILES.get("file"):
            files = [request.FILES["file"]]
        if not files:
            return Response(
                {"detail": "Бичлэг сонгоно уу (files)."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            urls = save_uploaded_videos(files, request=request)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response({"urls": urls}, status=status.HTTP_201_CREATED)
