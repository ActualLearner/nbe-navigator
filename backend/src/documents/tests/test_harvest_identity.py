"""Every source must see who is harvesting it (#271: ESX refused a placeholder)."""

from django.test import SimpleTestCase

from documents.connectors import CONNECTOR_REGISTRY, get_connectors


class HarvestIdentityTests(SimpleTestCase):
    def test_every_connector_names_the_product_and_its_site(self):
        for slug in CONNECTOR_REGISTRY:
            for connector in get_connectors(slug):
                with self.subTest(slug=slug, connector=type(connector).__name__):
                    self.assertEqual(
                        connector.session.headers["User-Agent"],
                        "Birr-AI/1.0 (+https://birrai.tech)",
                    )
