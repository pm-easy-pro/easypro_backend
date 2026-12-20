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
