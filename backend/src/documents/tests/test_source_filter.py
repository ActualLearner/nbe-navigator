from django.test import TestCase
from documents.tests.factories import create_document, seed_sources, source
from documents.views import DocumentIndexView
from rest_framework.test import APIRequestFactory


def get_index(**params):
    request = APIRequestFactory().get("/api/documents/", params)
    return DocumentIndexView.as_view()(request)


class SourceFilterTests(TestCase):
    def setUp(self):
        seed_sources()
        nbe = source("nbe")
        esx = source("esx")
        create_document(
            filename="directive-a.pdf",
            title="Directive A",
            source_url="https://nbe.gov.et/files/directive-a.pdf",
            category="Directives",
            source=nbe,
        )
        create_document(
            filename="license-b.pdf",
            title="License B",
            source_url="https://nbe.gov.et/files/license-b.pdf",
            category="Licensing",
            source=nbe,
        )
        create_document(
            filename="listing-c.pdf",
            title="Listing C",
            source_url="https://esx.et/files/listing-c.pdf",
            category="Listing Rules",
            source=esx,
        )

    def test_source_filter_narrows_results(self):
        response = get_index(source="esx")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        titles = [row["title"] for row in response.data["results"]]
        self.assertEqual(titles, ["Listing C"])

    def test_unknown_source_slug_matches_nothing(self):
        response = get_index(source="nope")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_source_combines_with_category_filter(self):
        response = get_index(source="nbe", category="Licensing")

        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            [row["title"] for row in response.data["results"]], ["License B"]
        )

    def test_source_combines_with_search_query(self):
        response = get_index(source="nbe", q="listing")

        self.assertEqual(response.data["count"], 0)

    def test_sources_facet_lists_only_sources_with_documents(self):
        response = get_index()

        slugs = [row["slug"] for row in response.data["sources"]]
        self.assertEqual(slugs, ["esx", "nbe"])
        by_slug = {row["slug"]: row for row in response.data["sources"]}
        self.assertEqual(by_slug["nbe"]["name"], "National Bank of Ethiopia")
        self.assertEqual(by_slug["nbe"]["count"], 2)
        self.assertEqual(by_slug["esx"]["count"], 1)
        # Seeded but document-less sources stay out of the facet.
        self.assertNotIn("ecma", slugs)

    def test_sources_facet_counts_stable_under_source_selection(self):
        response = get_index(source="esx")

        by_slug = {row["slug"]: row for row in response.data["sources"]}
        self.assertEqual(by_slug["nbe"]["count"], 2)
        self.assertEqual(by_slug["esx"]["count"], 1)

    def test_category_facets_narrow_under_source_selection(self):
        response = get_index(source="esx")

        self.assertEqual(response.data["categories"], ["Listing Rules"])
        self.assertEqual(response.data["category_counts"], {"Listing Rules": 1})

    def test_category_facets_widen_when_source_cleared(self):
        narrowed = get_index(source="esx")
        cleared = get_index()

        self.assertEqual(narrowed.data["categories"], ["Listing Rules"])
        self.assertEqual(
            sorted(cleared.data["categories"]),
            [
                "Directives",
                "Licensing",
                "Listing Rules",
            ],
        )
