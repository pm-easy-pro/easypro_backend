from datetime import timedelta

from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Agent

from . import services
from .models import Order, PromotionProduct, Subscription, SubscriptionPackage
from .serializers import (
    OrderSerializer,
    PromotionProductSerializer,
    SubscribeSerializer,
    SubscriptionPackageManageSerializer,
    SubscriptionPackageSerializer,
    SubscriptionSerializer,
    SubscriptionUsageSerializer,
    get_agent_for_user,
    get_dashboard_stats,
    get_subscription_usage,
)


class IsStaffUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user and request.user.is_authenticated and request.user.is_staff


class PackageListView(generics.ListAPIView):
    serializer_class = SubscriptionPackageSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None

    def get_queryset(self):
        qs = SubscriptionPackage.objects.filter(is_active=True)
        target = self.request.query_params.get("target_type")
        if target in (Agent.TYPE_INDIVIDUAL, Agent.TYPE_ORGANIZATION):
            qs = qs.filter(target_type=target)
        return qs


class PackageManageListCreateView(generics.ListCreateAPIView):
    serializer_class = SubscriptionPackageManageSerializer
    permission_classes = [IsStaffUser]
    pagination_class = None

    def get_queryset(self):
        return SubscriptionPackage.objects.all().order_by("sort_order", "price")


class PackageManageDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SubscriptionPackageManageSerializer
    permission_classes = [IsStaffUser]
    queryset = SubscriptionPackage.objects.all()

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


class MySubscriptionView(APIView):
    def get(self, request):
        agent = get_agent_for_user(request.user)
        if not agent:
            return Response(
                {"detail": "Захиалга зөвхөн агент эсвэл байгууллагын профайлтай хэрэглэгчид боломжтой."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        subscription = Subscription.get_active_for_agent(agent)
        usage = get_subscription_usage(agent, subscription.package if subscription else None)

        return Response(
            {
                "subscription": SubscriptionSerializer(subscription).data if subscription else None,
                "usage": SubscriptionUsageSerializer(usage).data,
                "plan": services.usage_summary(request.user),
                "pending_orders": OrderSerializer(
                    Order.objects.filter(
                        user=request.user,
                        status=Order.STATUS_PENDING,
                        order_type=Order.TYPE_SUBSCRIPTION,
                    ).select_related("package", "agent", "user")[:5],
                    many=True,
                ).data,
                "payment": services.payment_instructions(),
                "agent_type": agent.agent_type,
            }
        )


class SubscribeView(APIView):
    """Багц сонгоход төлбөрийн захиалга үүснэ; төлбөр баталгаажсаны дараа багц идэвхжинэ."""

    def post(self, request):
        agent = get_agent_for_user(request.user)
        if not agent:
            return Response(
                {"detail": "Захиалга зөвхөн агент эсвэл байгууллагын профайлтай хэрэглэгчид боломжтой."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer = SubscribeSerializer(data=request.data, context={"agent": agent})
        serializer.is_valid(raise_exception=True)
        package = serializer.context["package"]
        billing_period = serializer.validated_data["billing_period"]
        amount = package.price_for(billing_period) or 0

        if amount <= 0:
            # Free багц: төлбөртэй багцыг цуцалж Free руу шилжинэ.
            existing = Subscription.get_active_for_agent(agent)
            if existing:
                existing.status = Subscription.STATUS_CANCELLED
                existing.cancelled_at = timezone.now()
                existing.auto_renew = False
                existing.save(update_fields=["status", "cancelled_at", "auto_renew", "updated_at"])
            return Response({"message": f"«{package.name}» багц руу шилжлээ.", "order": None})

        # Өмнөх хүлээгдэж буй багцын захиалгыг цуцална (нэг л идэвхтэй нэхэмжлэх).
        Order.objects.filter(
            user=request.user,
            order_type=Order.TYPE_SUBSCRIPTION,
            status=Order.STATUS_PENDING,
        ).update(status=Order.STATUS_CANCELLED, updated_at=timezone.now())

        period_label = "жил" if billing_period == SubscriptionPackage.BILLING_YEARLY else "сар"
        order = Order.objects.create(
            user=request.user,
            agent=agent,
            order_type=Order.TYPE_SUBSCRIPTION,
            package=package,
            billing_period=billing_period,
            amount=amount,
            description=f"{package.name} багц — 1 {period_label}",
        )
        return Response(
            {
                "message": f"«{package.name}» багцын захиалга үүслээ. Төлбөр орсны дараа идэвхжинэ.",
                "order": OrderSerializer(order).data,
                "payment": services.payment_instructions(),
            },
            status=status.HTTP_201_CREATED,
        )


class CancelSubscriptionView(APIView):
    def post(self, request):
        agent = get_agent_for_user(request.user)
        if not agent:
            return Response(
                {"detail": "Захиалга олдсонгүй."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        subscription = Subscription.get_active_for_agent(agent)
        if not subscription:
            return Response(
                {"detail": "Идэвхтэй захиалга байхгүй."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        subscription.status = Subscription.STATUS_CANCELLED
        subscription.cancelled_at = timezone.now()
        subscription.auto_renew = False
        subscription.save(update_fields=["status", "cancelled_at", "auto_renew", "updated_at"])

        return Response({"message": "Захиалга амжилттай цуцлагдлаа."})


class SubscriptionHistoryView(generics.ListAPIView):
    serializer_class = SubscriptionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        agent = get_agent_for_user(self.request.user)
        if not agent:
            return Subscription.objects.none()
        return Subscription.objects.filter(agent=agent).select_related("package").order_by("-started_at")


class DashboardStatsView(APIView):
    def get(self, request):
        return Response(get_dashboard_stats(request.user))


class UsageView(APIView):
    """Нэвтэрсэн хэрэглэгчийн (эзэн, агент, байгууллага) багцын хязгаар, кредит."""

    def get(self, request):
        return Response(services.usage_summary(request.user))


class PromotionProductListView(generics.ListAPIView):
    serializer_class = PromotionProductSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None

    def get_queryset(self):
        return PromotionProduct.objects.filter(is_active=True)


class PromotionProductManageListView(generics.ListCreateAPIView):
    serializer_class = PromotionProductSerializer
    permission_classes = [IsStaffUser]
    pagination_class = None
    queryset = PromotionProduct.objects.all()


class PromotionProductManageDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = PromotionProductSerializer
    permission_classes = [IsStaffUser]
    queryset = PromotionProduct.objects.all()


class PromoteListingView(APIView):
    """
    Зар сурталчлах. Багцын эрх эсвэл худалдаж авсан кредит байвал шууд хэрэглэнэ,
    үгүй бол тухайн бүтээгдэхүүний төлбөрийн захиалга үүсгэнэ.
    Body: {property_id, kind} эсвэл {property_id, product_code}; pay=true бол кредит хэрэглэхгүй.
    """

    def post(self, request):
        from accounts.permissions import user_can_manage_property
        from properties.models import Property

        prop = Property.objects.filter(pk=request.data.get("property_id")).first()
        if not prop or not user_can_manage_property(request.user, prop):
            return Response({"detail": "Зар олдсонгүй."}, status=status.HTTP_404_NOT_FOUND)
        if not prop.is_active or prop.status != "active":
            return Response(
                {"detail": "Зөвхөн идэвхтэй зарыг сурталчилна."}, status=status.HTTP_400_BAD_REQUEST
            )

        code = request.data.get("product_code")
        kind = request.data.get("kind")
        products = PromotionProduct.objects.filter(is_active=True, quantity=1)
        product = products.filter(code=code).first() if code else products.filter(kind=kind).first()
        if not product:
            return Response({"detail": "Бүтээгдэхүүн олдсонгүй."}, status=status.HTTP_400_BAD_REQUEST)

        pay = str(request.data.get("pay", "")).lower() in ("1", "true", "yes")
        if not pay:
            promo = services.promote_with_credit(request.user, prop, product.kind)
            if promo:
                return Response(
                    {
                        "message": f"«{product.name}» амжилттай идэвхжлээ.",
                        "applied": True,
                        "order": None,
                        "usage": services.usage_summary(request.user),
                    }
                )

        order = Order.objects.create(
            user=request.user,
            agent=services.billing_agent_for_user(request.user),
            order_type=Order.TYPE_PROMOTION,
            product=product,
            property=prop,
            amount=product.price,
            description=f"{product.name} — {prop.title[:120]}",
        )
        return Response(
            {
                "message": "Төлбөрийн захиалга үүслээ. Төлбөр орсны дараа идэвхжинэ.",
                "applied": False,
                "order": OrderSerializer(order).data,
                "payment": services.payment_instructions(),
            },
            status=status.HTTP_201_CREATED,
        )


class MyOrderListCreateView(generics.ListAPIView):
    """Миний захиалгууд. POST {product_code} — кредит багц (жишээ нь Онцгой ×5) худалдаж авах."""

    serializer_class = OrderSerializer

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).select_related(
            "package", "product", "property", "agent", "user"
        )

    def post(self, request):
        product = PromotionProduct.objects.filter(
            is_active=True, code=request.data.get("product_code")
        ).first()
        if not product:
            return Response({"detail": "Бүтээгдэхүүн олдсонгүй."}, status=status.HTTP_400_BAD_REQUEST)
        order = Order.objects.create(
            user=request.user,
            agent=services.billing_agent_for_user(request.user),
            order_type=Order.TYPE_PROMOTION,
            product=product,
            amount=product.price,
            description=f"{product.name} (кредит)",
        )
        return Response(
            {"order": OrderSerializer(order).data, "payment": services.payment_instructions()},
            status=status.HTTP_201_CREATED,
        )


class MyOrderCancelView(APIView):
    def post(self, request, pk):
        order = Order.objects.filter(pk=pk, user=request.user, status=Order.STATUS_PENDING).first()
        if not order:
            return Response({"detail": "Захиалга олдсонгүй."}, status=status.HTTP_404_NOT_FOUND)
        order.status = Order.STATUS_CANCELLED
        order.save(update_fields=["status", "updated_at"])
        return Response({"message": "Захиалга цуцлагдлаа."})


class OrderManageListView(generics.ListAPIView):
    serializer_class = OrderSerializer
    permission_classes = [IsStaffUser]

    def get_queryset(self):
        from django.db.models import Q

        qs = Order.objects.select_related("package", "product", "property", "agent", "user")
        params = self.request.query_params
        if params.get("status"):
            qs = qs.filter(status=params["status"])
        if params.get("order_type"):
            qs = qs.filter(order_type=params["order_type"])
        search = (params.get("search") or "").strip()
        if search:
            qs = qs.filter(
                Q(reference__icontains=search)
                | Q(user__phone__icontains=search)
                | Q(description__icontains=search)
            )
        return qs


class OrderManageSummaryView(APIView):
    permission_classes = [IsStaffUser]

    def get(self, request):
        from django.db.models import Count, Sum

        month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        paid = Order.objects.filter(status=Order.STATUS_PAID)
        return Response(
            {
                "pending_count": Order.objects.filter(status=Order.STATUS_PENDING).count(),
                "pending_amount": Order.objects.filter(status=Order.STATUS_PENDING).aggregate(
                    s=Sum("amount")
                )["s"]
                or 0,
                "paid_this_month": paid.filter(paid_at__gte=month_start).aggregate(s=Sum("amount"))["s"]
                or 0,
                "paid_total": paid.aggregate(s=Sum("amount"))["s"] or 0,
                "active_subscriptions": Subscription.objects.filter(
                    status=Subscription.STATUS_ACTIVE, expires_at__gt=timezone.now()
                )
                .values("package__name")
                .annotate(count=Count("id"))
                .order_by("-count"),
            }
        )


class OrderManageActionView(APIView):
    """POST .../confirm/ — төлбөр орсныг баталгаажуулж биелүүлнэ; .../cancel/ — цуцална."""

    permission_classes = [IsStaffUser]
    op = "confirm"

    def post(self, request, pk):
        order = Order.objects.filter(pk=pk).first()
        if not order:
            return Response({"detail": "Захиалга олдсонгүй."}, status=status.HTTP_404_NOT_FOUND)
        note = (request.data.get("note") or "").strip()
        if self.op == "cancel":
            if order.status != Order.STATUS_PENDING:
                return Response(
                    {"detail": "Зөвхөн хүлээгдэж буй захиалгыг цуцална."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            order.status = Order.STATUS_CANCELLED
            order.staff_note = note[:255]
            order.save(update_fields=["status", "staff_note", "updated_at"])
            return Response(OrderSerializer(order).data)
        try:
            order = services.fulfill_order(order, confirmed_by=request.user, note=note)
        except services.LimitError as exc:
            return Response({"detail": exc.message}, status=status.HTTP_400_BAD_REQUEST)
        return Response(OrderSerializer(order).data)


class StaffPromoteView(APIView):
    """Админ зарыг төлбөргүй сурталчлах (кредит тооцохгүй)."""

    permission_classes = [IsStaffUser]

    def post(self, request):
        from properties.models import Property

        prop = Property.objects.filter(pk=request.data.get("property_id")).first()
        kind = request.data.get("kind")
        if not prop or kind not in services.PROMOTION_DAYS:
            return Response({"detail": "Буруу хүсэлт."}, status=status.HTTP_400_BAD_REQUEST)
        days = request.data.get("days")
        services.apply_promotion(
            prop,
            kind,
            source="staff",
            user=request.user,
            days=int(days) if days else None,
        )
        return Response({"message": "Сурталчилгаа идэвхжлээ."})


class PackageReportView(APIView):
    """Staff: нэг багцын тайлан — захиалагчид, орлого, сарын динамик."""

    permission_classes = [IsStaffUser]

    def get(self, request, pk):
        from django.db.models import Sum

        package = SubscriptionPackage.objects.filter(pk=pk).first()
        if not package:
            return Response({"detail": "Багц олдсонгүй."}, status=status.HTTP_404_NOT_FOUND)
        now = timezone.now()
        subs = Subscription.objects.filter(package=package)
        active = subs.filter(
            status__in=[Subscription.STATUS_ACTIVE, Subscription.STATUS_TRIAL], expires_at__gt=now
        )
        orders = Order.objects.filter(package=package, order_type=Order.TYPE_SUBSCRIPTION)
        paid = orders.filter(status=Order.STATUS_PAID)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        six_months_ago = (month_start - timedelta(days=150)).replace(day=1)

        # TruncMonth MySQL дээр timezone хүснэгт шаарддаг тул Python-д бүлэглэнэ.
        monthly_revenue = {}
        for paid_at, amount in paid.filter(paid_at__gte=six_months_ago).values_list("paid_at", "amount"):
            key = timezone.localtime(paid_at).strftime("%Y-%m")
            row = monthly_revenue.setdefault(key, {"amount": 0, "count": 0})
            row["amount"] += amount
            row["count"] += 1
        monthly_new = {}
        for started_at in subs.filter(started_at__gte=six_months_ago).values_list("started_at", flat=True):
            key = timezone.localtime(started_at).strftime("%Y-%m")
            monthly_new[key] = monthly_new.get(key, 0) + 1
        months = []
        cursor = six_months_ago
        while cursor <= now:
            key = cursor.strftime("%Y-%m")
            rev = monthly_revenue.get(key) or {}
            months.append(
                {
                    "month": key,
                    "revenue": rev.get("amount") or 0,
                    "paid_orders": rev.get("count") or 0,
                    "new_subscriptions": monthly_new.get(key, 0),
                }
            )
            cursor = (cursor + timedelta(days=32)).replace(day=1)

        expiring_soon = active.filter(expires_at__lte=now + timedelta(days=7)).count()
        subscribers = [
            {
                "id": s.id,
                "agent_id": s.agent_id,
                "agent_name": s.agent.get_display_label(),
                "agent_type": s.agent.agent_type,
                "phone": s.agent.phone or getattr(s.agent.user, "phone", ""),
                "billing_period": s.billing_period,
                "started_at": s.started_at,
                "expires_at": s.expires_at,
                "days_remaining": max(0, (s.expires_at - now).days),
                "active_listings": services.active_listings_qs(
                    s.agent.user, services.Plan(package=package, subscription=s, owner_agent=s.agent)
                ).count()
                if s.agent.user_id
                else 0,
            }
            for s in active.select_related("agent", "agent__user").order_by("expires_at")[:200]
        ]
        return Response(
            {
                "package": SubscriptionPackageManageSerializer(package).data,
                "stats": {
                    "active_subscribers": active.count(),
                    "yearly_subscribers": active.filter(billing_period="yearly").count(),
                    "total_subscriptions": subs.count(),
                    "cancelled": subs.filter(status=Subscription.STATUS_CANCELLED).count(),
                    "expired": subs.filter(expires_at__lte=now).exclude(status=Subscription.STATUS_CANCELLED).count(),
                    "expiring_7d": expiring_soon,
                    "revenue_total": paid.aggregate(s=Sum("amount"))["s"] or 0,
                    "revenue_this_month": paid.filter(paid_at__gte=month_start).aggregate(s=Sum("amount"))["s"] or 0,
                    "pending_orders": orders.filter(status=Order.STATUS_PENDING).count(),
                    "pending_amount": orders.filter(status=Order.STATUS_PENDING).aggregate(s=Sum("amount"))["s"] or 0,
                    "mrr": sum(
                        (package.price if s["billing_period"] != "yearly" else (package.price_yearly or 0) / 12)
                        for s in active.values("billing_period")
                    ),
                },
                "months": months,
                "subscribers": subscribers,
                "recent_orders": OrderSerializer(
                    orders.select_related("package", "product", "property", "agent", "user")[:20], many=True
                ).data,
            }
        )


class PackageAssignView(APIView):
    """Staff: агент/байгууллагад багцыг гараар оноох (төлбөрийг гадуур авсан, туршилт г.м.)."""

    permission_classes = [IsStaffUser]

    def post(self, request, pk):
        package = SubscriptionPackage.objects.filter(pk=pk).first()
        agent = Agent.objects.filter(pk=request.data.get("agent_id")).first()
        if not package or not agent:
            return Response({"detail": "Багц эсвэл агент олдсонгүй."}, status=status.HTTP_400_BAD_REQUEST)
        if agent.agent_type != package.target_type:
            return Response(
                {"detail": "Энэ багц тухайн профайлын төрөлд тохирохгүй."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        period = request.data.get("billing_period") or SubscriptionPackage.BILLING_MONTHLY
        if period not in dict(SubscriptionPackage.BILLING_CHOICES):
            period = SubscriptionPackage.BILLING_MONTHLY
        sub = services.activate_subscription(agent, package, period)
        amount = request.data.get("amount")
        Order.objects.create(
            user=agent.user or request.user,
            agent=agent,
            order_type=Order.TYPE_SUBSCRIPTION,
            package=package,
            billing_period=period,
            amount=int(amount) if str(amount or "").isdigit() else 0,
            description=f"{package.name} багц — админ оноосон",
            status=Order.STATUS_PAID,
            payment_method=Order.METHOD_MANUAL,
            paid_at=timezone.now(),
            confirmed_by=request.user,
            staff_note=(request.data.get("note") or "")[:255],
        )
        return Response(
            {
                "message": f"«{agent.get_display_label()}»-д «{package.name}» багц оноогдлоо.",
                "subscription": SubscriptionSerializer(sub).data,
            },
            status=status.HTTP_201_CREATED,
        )
