from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from .filters import property_types_matching
from .models import Property


class PropertyTypeSearchMatchTests(SimpleTestCase):
    def test_category_names_match(self):
        self.assertEqual(property_types_matching("Оффис"), ["office"])
        self.assertEqual(property_types_matching("оффи"), ["office"])
        self.assertEqual(property_types_matching("хаус зарна"), ["house"])
        self.assertEqual(property_types_matching("орон сууц"), ["apartment"])

    def test_unrelated_words_do_not_match(self):
        self.assertEqual(property_types_matching("байршил"), [])
        self.assertEqual(property_types_matching("ab"), [])


class PropertySearchTests(TestCase):
    def setUp(self):
        base = dict(
            description="тайлбар",
            condition="good",
            district="bayangol",
            official_address="Баянгол",
            price=100,
            area_m2=50,
        )
        Property.objects.create(title="Шинэ барилга", property_type="office", listing_type="sell", **base)
        Property.objects.create(title="2 өрөө", property_type="apartment", listing_type="sell", **base)

    def test_search_by_category_name_finds_listing_without_name_in_title(self):
        res = APIClient().get("/api/properties/", {"search": "оффис"}, SERVER_NAME="localhost")
        self.assertEqual(res.status_code, 200)
        types = [p["property_type"] for p in res.json()["results"]]
        self.assertEqual(types, ["office"])


class SpecFilterTests(TestCase):
    def setUp(self):
        base = dict(
            description="d",
            condition="good",
            district="bayangol",
            official_address="Баянгол",
            price=100,
            area_m2=50,
            listing_type="rent",
            property_type="office",
        )
        self.a = Property.objects.create(
            title="A", year_built=2020, floor=5,
            specs={"building_class": "a", "workstations": 30, "features": ["wifi", "parking"]},
            **base,
        )
        self.b = Property.objects.create(
            title="B", year_built=2010, floor=2,
            specs={"building_class": "b", "workstations": 10, "features": ["wifi"]},
            **base,
        )
        self.c = Property.objects.create(title="C", year_built=2000, specs={}, **base)

    def ids(self, **params):
        res = APIClient().get("/api/properties/", params, SERVER_NAME="localhost")
        self.assertEqual(res.status_code, 200, res.content)
        return sorted(p["id"] for p in res.json()["results"])

    def test_choice_any_of(self):
        self.assertEqual(self.ids(spec_building_class="a"), [self.a.id])
        self.assertEqual(self.ids(spec_building_class="a,b"), sorted([self.a.id, self.b.id]))

    def test_number_range(self):
        self.assertEqual(self.ids(spec_workstations_min=20), [self.a.id])
        self.assertEqual(self.ids(spec_workstations_max=20), [self.b.id])

    def test_list_contains_all(self):
        self.assertEqual(self.ids(spec_features_all="wifi"), sorted([self.a.id, self.b.id]))
        self.assertEqual(self.ids(spec_features_all="wifi,parking"), [self.a.id])

    def test_column_ranges(self):
        self.assertEqual(self.ids(year_built_min=2015), [self.a.id])
        self.assertEqual(self.ids(floor_min=3), [self.a.id])

    def test_bad_keys_are_ignored(self):
        self.assertEqual(len(self.ids(**{"spec_bad__key": "x", "spec_Upper": "y"})), 3)


class PropertyManageFilterTests(TestCase):
    def setUp(self):
        from datetime import timedelta

        from django.utils import timezone

        base = dict(
            description="т", condition="good", district="bayangol", official_address="Б",
            price=100, area_m2=50, property_type="land", listing_type="sell",
        )
        self.public = Property.objects.create(title="public", **base)
        self.internal = Property.objects.create(title="internal", visibility_scopes=["company"], **base)
        self.old = Property.objects.create(title="old", **base)
        Property.objects.filter(pk=self.old.pk).update(created_at=timezone.now() - timedelta(days=40))

    def titles(self, **params):
        from .filters import PropertyManageFilter

        return set(PropertyManageFilter(params, queryset=Property.objects.all()).qs.values_list("title", flat=True))

    def test_internal(self):
        self.assertEqual(self.titles(internal="true"), {"internal"})
        self.assertEqual(self.titles(internal="false"), {"public", "old"})

    def test_older_than_days(self):
        self.assertEqual(self.titles(older_than_days="30"), {"old"})
        self.assertEqual(self.titles(older_than_days="0"), {"public", "internal", "old"})


class PropertyManageAgentFilterTests(TestCase):
    def test_agent_and_organization(self):
        from accounts.models import Agent

        from .filters import PropertyManageFilter

        org = Agent.objects.create(agent_type="organization", company_name="Org", display_name="Org")
        member = Agent.objects.create(agent_type="individual", display_name="M", organization=org)
        other = Agent.objects.create(agent_type="individual", display_name="O")
        base = dict(
            description="т", condition="good", district="bayangol", official_address="Б",
            price=100, area_m2=50, property_type="land", listing_type="sell",
        )
        Property.objects.create(title="org", agent=org, **base)
        Property.objects.create(title="member", agent=member, **base)
        Property.objects.create(title="other", agent=other, **base)

        def titles(**params):
            return set(PropertyManageFilter(params, queryset=Property.objects.all()).qs.values_list("title", flat=True))

        self.assertEqual(titles(agent=str(member.id)), {"member"})
        self.assertEqual(titles(organization=str(org.id)), {"org", "member"})


class PropertySlugTests(TestCase):
    def setUp(self):
        self.prop = Property.objects.create(
            title="3 өрөө байр, Зайсан",
            description="d",
            condition="good",
            district="khan_uul",
            official_address="Хан-Уул",
            price=100,
            area_m2=50,
            listing_type="sell",
            property_type="apartment",
        )
        self.client = APIClient()

    def get(self, ref):
        return self.client.get(f"/api/properties/{ref}/", SERVER_NAME="localhost")

    def test_slug_is_transliterated_title_plus_public_id(self):
        self.assertEqual(len(self.prop.public_id), 8)
        self.assertEqual(self.prop.slug, f"3-oroo-bair-zaisan-{self.prop.public_id}")

    def test_detail_by_slug_and_by_public_id(self):
        for ref in (self.prop.slug, self.prop.public_id, f"old-title-{self.prop.public_id}"):
            res = self.get(ref)
            self.assertEqual(res.status_code, 200, ref)
            self.assertEqual(res.json()["slug"], self.prop.slug)

    def test_legacy_numeric_id_still_resolves(self):
        res = self.get(self.prop.pk)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["slug"], self.prop.slug)

    def test_unknown_ref_is_404(self):
        self.assertEqual(self.get("no-such-listing").status_code, 404)
        self.assertEqual(self.get("abc-zzzzzzzz").status_code, 404)

    def test_public_ids_are_unique(self):
        other = Property.objects.get(pk=self.prop.pk)
        other.pk = None
        other.public_id = Property._meta.get_field("public_id").get_default()
        other.save()
        self.assertNotEqual(other.public_id, self.prop.public_id)

    def test_list_includes_slug(self):
        res = self.client.get("/api/properties/", SERVER_NAME="localhost")
        self.assertEqual(res.json()["results"][0]["slug"], self.prop.slug)
