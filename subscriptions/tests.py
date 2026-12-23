from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Agent, User
from properties.models import Property

from . import services
from .models import CreditBalance, Order, PromotionProduct, Subscription, SubscriptionPackage

BASE = dict(
    description="d",
    condition="good",
    district="bayangol",
    official_address="Баянгол",
    price=100,
    area_m2=50,
    listing_type="sell",
    property_type="apartment",
)

CREATE_PAYLOAD = {
    "title": "Шинэ зар",
    "description": "тайлбар",
    "listing_type": "sell",
    "property_type": "apartment",
    "condition": "good",
    "district": "bayangol",
    "official_address": "Баянгол",
    "price": 1000,
    "area_m2": 50,
    "room_count": 2,
}


@override_settings(BILLING_ENFORCE_LIMITS=True)
class BillingTests(TestCase):
    def setUp(self):
        call_command("seed_packages", stdout=open("/dev/null", "w"))
        self.user = User.objects.create_user("agent1", password="x", profile_completed=True)
        self.agent = Agent.objects.create(
            agent_type=Agent.TYPE_INDIVIDUAL, user=self.user, display_name="Агент"
        )
        self.staff = User.objects.create_user("staff", password="x", is_staff=True)
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def _listing(self, **kw):
        return Property.objects.create(agent=self.agent, posted_by=self.user, **{**BASE, "title": "x", **kw})

    def _create(self, **extra):
        return self.client.post(
            "/api/properties/manage/", {**CREATE_PAYLOAD, **extra}, format="json", SERVER_NAME="localhost"
        )

    def test_free_plan_limits_active_listings(self):
        for _ in range(3):
            self._listing()
        res = self._create()
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.json()["code"], "max_listings")

    def test_expired_and_archived_do_not_count(self):
        self._listing(expires_at=timezone.now() - timedelta(days=1))
        self._listing(status="archived")
        self._listing()
        res = self._create()
        self.assertEqual(res.status_code, 201, res.content)
        prop = Property.objects.get(pk=res.json()["id"])
        self.assertAlmostEqual(
            (prop.expires_at - timezone.now()).days, 29, delta=1
        )  # Free = 30 хоног

    def test_free_plan_blocks_video_and_too_many_images(self):
        res = self._create(videos=["https://x/v.mp4"])
        self.assertEqual(res.json().get("code"), "video")
        res = self._create(images=[f"https://x/{i}.jpg" for i in range(11)])
        self.assertEqual(res.json().get("code"), "max_images")

    def test_subscribe_creates_pending_order_then_staff_confirms(self):
        pkg = SubscriptionPackage.objects.get(slug="professional")
        res = self.client.post(
            "/api/subscriptions/subscribe/",
            {"package_id": pkg.id, "billing_period": "yearly"},
            format="json",
            SERVER_NAME="localhost",
        )
        self.assertEqual(res.status_code, 201, res.content)
        order = Order.objects.get(reference=res.json()["order"]["reference"])
        self.assertEqual(order.amount, 199000)
        self.assertIsNone(Subscription.get_active_for_agent(self.agent))

        staff = APIClient()
        staff.force_authenticate(self.staff)
        res = staff.post(f"/api/subscriptions/orders/manage/{order.id}/confirm/", SERVER_NAME="localhost")
        self.assertEqual(res.status_code, 200, res.content)
        sub = Subscription.get_active_for_agent(self.agent)
        self.assertEqual(sub.package.slug, "professional")
        self.assertGreater((sub.expires_at - timezone.now()).days, 360)

        # дахин баталгаажуулах боломжгүй
        res = staff.post(f"/api/subscriptions/orders/manage/{order.id}/confirm/", SERVER_NAME="localhost")
        self.assertEqual(res.status_code, 400)

        plan = services.get_plan_for_user(self.user)
        self.assertEqual(plan.max_listings, 30)
        self.assertTrue(plan.allow_video)

    def test_promote_uses_plan_credit_then_creates_order(self):
        services.activate_subscription(
            self.agent, SubscriptionPackage.objects.get(slug="professional"), "monthly"
        )
        prop = self._listing()
        for _ in range(2):  # Professional: сард 2 Онцгой
            res = self.client.post(
                "/api/subscriptions/promote/",
                {"property_id": prop.id, "kind": "featured"},
                format="json",
                SERVER_NAME="localhost",
            )
            self.assertTrue(res.json()["applied"], res.content)
        res = self.client.post(
            "/api/subscriptions/promote/",
            {"property_id": prop.id, "kind": "featured"},
            format="json",
            SERVER_NAME="localhost",
        )
        self.assertEqual(res.status_code, 201)
        self.assertFalse(res.json()["applied"])
        self.assertEqual(res.json()["order"]["amount"], "9900")
        prop.refresh_from_db()
        self.assertGreater((prop.featured_until - timezone.now()).days, 12)  # 2×7 хоног

    def test_featured_pack_adds_credits(self):
        order = Order.objects.create(
            user=self.user,
            order_type=Order.TYPE_PROMOTION,
            product=PromotionProduct.objects.get(code="featured-pack-5"),
            amount=39900,
        )
        services.fulfill_order(order, confirmed_by=self.staff)
        self.assertEqual(CreditBalance.objects.get(user=self.user, kind="featured").amount, 5)
        prop = self._listing()
        self.assertIsNotNone(services.promote_with_credit(self.user, prop, "featured"))
        self.assertEqual(CreditBalance.objects.get(user=self.user, kind="featured").amount, 4)

    def test_public_ordering_and_expiry(self):
        old = self._listing(title="old")
        Property.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=5))
        new = self._listing(title="new")
        vip = self._listing(title="vip")
        Property.objects.filter(pk=vip.pk).update(created_at=timezone.now() - timedelta(days=10))
        self._listing(title="expired", expires_at=timezone.now() - timedelta(minutes=1))

        services.apply_promotion(Property.objects.get(pk=vip.pk), "vip", source="staff")
        services.apply_promotion(Property.objects.get(pk=old.pk), "bump", source="staff")

        res = APIClient().get("/api/properties/", SERVER_NAME="localhost")
        titles = [p["title"] for p in res.json()["results"]]
        self.assertEqual(titles, ["vip", "old", "new"])
        self.assertTrue(res.json()["results"][0]["is_vip"])
        self.assertTrue(res.json()["results"][0]["is_featured"])

        res = APIClient().get("/api/properties/", {"promoted": "vip"}, SERVER_NAME="localhost")
        self.assertEqual([p["title"] for p in res.json()["results"]], ["vip"])

    def test_vip_flag_clears_after_expiry(self):
        prop = self._listing()
        services.apply_promotion(prop, "vip", source="staff")
        Property.objects.filter(pk=prop.pk).update(vip_until=timezone.now() - timedelta(minutes=1))
        APIClient().get("/api/properties/", SERVER_NAME="localhost")
        prop.refresh_from_db()
        self.assertFalse(prop.is_vip)

    def test_renew_expired_listing(self):
        prop = self._listing(expires_at=timezone.now() - timedelta(days=1))
        res = self.client.post(f"/api/properties/manage/{prop.id}/renew/", SERVER_NAME="localhost")
        self.assertEqual(res.status_code, 200, res.content)
        prop.refresh_from_db()
        self.assertFalse(prop.is_expired)

    def test_owner_without_agent_can_buy_promotion(self):
        owner = User.objects.create_user("owner", password="x", profile_completed=True)
        prop = Property.objects.create(title="o", posted_by=owner, **BASE)
        c = APIClient()
        c.force_authenticate(owner)
        res = c.post(
            "/api/subscriptions/promote/",
            {"property_id": prop.id, "kind": "urgent"},
            format="json",
            SERVER_NAME="localhost",
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()["order"]["amount"], "3000")
        usage = c.get("/api/subscriptions/usage/", SERVER_NAME="localhost").json()
        self.assertEqual(usage["max_listings"], 3)


@override_settings(BILLING_ENFORCE_LIMITS=True)
class MemberAgentPlanTests(TestCase):
    def setUp(self):
        call_command("seed_packages", stdout=open("/dev/null", "w"))
        org_user = User.objects.create_user("org", password="x")
        self.org = Agent.objects.create(agent_type=Agent.TYPE_ORGANIZATION, user=org_user, company_name="Фирм")
        self.user = User.objects.create_user("member", password="x")
        self.agent = Agent.objects.create(
            agent_type=Agent.TYPE_INDIVIDUAL, user=self.user, organization=self.org, display_name="Гишүүн"
        )

    def test_member_uses_org_plan_until_own_subscription(self):
        services.activate_subscription(self.org, SubscriptionPackage.objects.get(slug="agency-5"), "monthly")
        self.assertEqual(services.get_plan_for_user(self.user).package.slug, "agency-5")
        services.activate_subscription(self.agent, SubscriptionPackage.objects.get(slug="basic"), "monthly")
        plan = services.get_plan_for_user(self.user)
        self.assertEqual(plan.package.slug, "basic")
        self.assertEqual(plan.owner_agent, self.agent)

    def _member_post(self):
        c = APIClient()
        c.force_authenticate(self.user)
        return c.post(
            "/api/properties/",
            {**CREATE_PAYLOAD, "listing_owner_type": "agent"},
            format="json",
            SERVER_NAME="localhost",
        )

    def test_member_listing_counts_against_org_plan(self):
        # Компанид багцгүй: компанийн нийт 3 зар → гишүүн агент шинэ зар нэмэхгүй
        for _ in range(3):
            Property.objects.create(agent=self.agent, posted_by=self.user, **{**BASE, "title": "x"})
        res = self._member_post()
        self.assertEqual(res.status_code, 400, res.content)
        self.assertIn("Фирм", res.json()["detail"])
        # Компанид Агентлаг 5 оноовол гишүүн агент зар нэмж чадна
        services.activate_subscription(self.org, SubscriptionPackage.objects.get(slug="agency-5"), "monthly")
        res = self._member_post()
        self.assertEqual(res.status_code, 201, res.content)
        prop = Property.objects.get(pk=res.json()["id"])
        self.assertGreater((prop.expires_at - timezone.now()).days, 80)  # Агентлаг: 90 хоног

    def test_seat_limit_blocks_member_approval(self):
        # Free: 1 seat (админ өөрөө) — шинэ гишүүн зөвшөөрөх боломжгүй
        self.agent.membership_status = Agent.MEMBERSHIP_PENDING
        self.agent.save()
        c = APIClient()
        c.force_authenticate(self.org.user)
        res = c.post(f"/api/agents/memberships/{self.agent.id}/accept/", SERVER_NAME="localhost")
        self.assertEqual(res.status_code, 400, res.content)
        self.assertEqual(res.json()["code"], "seats")


class PackageReportTests(TestCase):
    def setUp(self):
        call_command("seed_packages", stdout=open("/dev/null", "w"))
        self.staff = User.objects.create_user("staff2", password="x", is_staff=True)
        u = User.objects.create_user("a2", password="x")
        self.agent = Agent.objects.create(agent_type=Agent.TYPE_INDIVIDUAL, user=u, display_name="Агент 2")
        self.c = APIClient()
        self.c.force_authenticate(self.staff)

    def test_assign_and_report(self):
        pkg = SubscriptionPackage.objects.get(slug="premium")
        res = self.c.post(
            f"/api/subscriptions/packages/manage/{pkg.id}/assign/",
            {"agent_id": self.agent.id, "billing_period": "yearly", "amount": "399000"},
            format="json",
            SERVER_NAME="localhost",
        )
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(Subscription.get_active_for_agent(self.agent).package, pkg)

        res = self.c.get(f"/api/subscriptions/packages/manage/{pkg.id}/report/", SERVER_NAME="localhost")
        self.assertEqual(res.status_code, 200, res.content)
        data = res.json()
        self.assertEqual(data["stats"]["active_subscribers"], 1)
        self.assertEqual(data["stats"]["yearly_subscribers"], 1)
        self.assertEqual(int(data["stats"]["revenue_this_month"]), 399000)
        self.assertEqual(data["subscribers"][0]["agent_name"], "Агент 2")
        self.assertEqual(len(data["months"]), 6)

    def test_assign_rejects_wrong_target(self):
        pkg = SubscriptionPackage.objects.get(slug="agency-5")
        res = self.c.post(
            f"/api/subscriptions/packages/manage/{pkg.id}/assign/",
            {"agent_id": self.agent.id},
            format="json",
            SERVER_NAME="localhost",
        )
        self.assertEqual(res.status_code, 400)

    def test_report_requires_staff(self):
        c = APIClient()
        c.force_authenticate(self.agent.user)
        pkg = SubscriptionPackage.objects.get(slug="premium")
        res = c.get(f"/api/subscriptions/packages/manage/{pkg.id}/report/", SERVER_NAME="localhost")
        self.assertEqual(res.status_code, 403)
