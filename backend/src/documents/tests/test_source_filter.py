from django.test import TestCase
from rest_framework.test import APIRequestFactory

from documents.models import Document
from documents.tests.factories import create_document, seed_sources, source
from documents.views import (
    DocumentDetailView,
    DocumentIndexView,
    SourceCategoryGroupsView,
)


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


class MultiSourceFilterTests(TestCase):
    """?source=<slug>[,slug] — filtering by one or multiple sources (#76)."""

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
            filename="listing-c.pdf",
            title="Listing C",
            source_url="https://esx.et/files/listing-c.pdf",
            category="Listing Rules",
            source=esx,
        )

    def test_multiple_slugs_return_union(self):
        response = get_index(source="esx,nbe")

        self.assertEqual(response.data["count"], 2)
        titles = {row["title"] for row in response.data["results"]}
        self.assertEqual(titles, {"Directive A", "Listing C"})

    def test_unknown_slug_in_list_matches_nothing_extra(self):
        # Fail closed: an unknown slug contributes no documents, the known
        # ones still apply.
        response = get_index(source="nbe,nope")

        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            [row["title"] for row in response.data["results"]], ["Directive A"]
        )

    def test_whitespace_and_empty_parts_are_ignored(self):
        response = get_index(source=" nbe , esx , ")

        self.assertEqual(response.data["count"], 2)

    def test_single_slug_still_works(self):
        response = get_index(source="esx")

        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            [row["title"] for row in response.data["results"]], ["Listing C"]
        )

    def test_multi_source_combines_with_category_filter(self):
        response = get_index(source="nbe,esx", category="Directives")

        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            [row["title"] for row in response.data["results"]], ["Directive A"]
        )


class SourceCategoryGroupsTests(TestCase):
    """/api/documents/categories/ — categories grouped by source (#76)."""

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
            filename="directive-b.pdf",
            title="Directive B",
            source_url="https://nbe.gov.et/files/directive-b.pdf",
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

    def get(self):
        request = APIRequestFactory().get("/api/documents/categories/")
        return SourceCategoryGroupsView.as_view()(request)

    def test_categories_grouped_under_source_headers(self):
        response = self.get()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data,
            [
                {
                    "slug": "esx",
                    "name": "Ethiopian Securities Exchange",
                    "categories": [{"name": "Listing Rules", "count": 1}],
                },
                {
                    "slug": "nbe",
                    "name": "National Bank of Ethiopia",
                    "categories": [
                        {"name": "Directives", "count": 2},
                        {"name": "Licensing", "count": 1},
                    ],
                },
            ],
        )

    def test_html_pages_are_excluded(self):
        create_document(
            filename="page.html",
            title="Vision",
            source_url="https://nbe.gov.et/vision/",
            doc_kind="html_page",
            category="About",
        )

        response = self.get()

        nbe = next(group for group in response.data if group["slug"] == "nbe")
        self.assertNotIn("About", [c["name"] for c in nbe["categories"]])

    def test_sources_without_documents_are_excluded(self):
        # Seeded but document-less (ecma, mor) stay out — same convention as
        # the index's sources facet.
        response = self.get()

        self.assertEqual([group["slug"] for group in response.data], ["esx", "nbe"])

    def test_uncategorised_documents_do_not_create_an_empty_group_entry(self):
        create_document(
            filename="misc.pdf",
            title="Misc",
            source_url="https://nbe.gov.et/files/misc.pdf",
            category="",
        )

        response = self.get()

        nbe = next(group for group in response.data if group["slug"] == "nbe")
        self.assertEqual(
            [c["name"] for c in nbe["categories"]], ["Directives", "Licensing"]
        )


class SerializerSourceTests(TestCase):
    """Document rows/detail expose their Source institution (#76)."""

    def setUp(self):
        seed_sources()
        create_document(
            filename="directive-a.pdf",
            title="Directive A",
            source_url="https://nbe.gov.et/files/directive-a.pdf",
            category="Directives",
            source=source("nbe"),
        )

    def test_index_rows_include_source_slug_and_name(self):
        response = get_index()

        row = response.data["results"][0]
        self.assertEqual(row["source_slug"], "nbe")
        self.assertEqual(row["source_name"], "National Bank of Ethiopia")

    def test_detail_includes_source_slug_and_name(self):
        document = Document.objects.get(source_url__endswith="directive-a.pdf")
        request = APIRequestFactory().get(f"/api/documents/{document.pk}/")
        response = DocumentDetailView.as_view()(request, pk=document.pk)

        self.assertEqual(response.data["source_slug"], "nbe")
        self.assertEqual(response.data["source_name"], "National Bank of Ethiopia")
