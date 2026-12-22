"""Amharic titles get an English one; the institution's own stays on record."""

import json
from unittest.mock import patch

from django.test import TestCase, override_settings

from core.llm import LLMUnavailableError
from core.prompts import AIMessage
from documents.connectors.base import DiscoveredItem
from documents.models import Document
from documents.services.english_titles import translate_titles
from documents.services.pdf_harvester import register_document
from documents.tests import factories

VAT = "የተጨማሪ እሴት ታክስ አዋጅ (No. 1341)"
NEWSPAPER = "ገቢ ለልማት ጋዜጣ"


def create_document(title: str) -> Document:
    return factories.create_document(title=title, source_url=f"https://x/{title}")


class FakeModel:
    """Answers with prepared titles and remembers what it was asked."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def invoke(self, messages):
        self.asked.append(messages[-1]["content"])
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return AIMessage(content=json.dumps(answer))


class EnglishTitleTests(TestCase):
    def _translate(self, *answers) -> tuple[FakeModel, tuple[int, int]]:
        model = FakeModel(*answers)
        with patch(
            "documents.services.english_titles.build_llm", return_value=model
        ) as build:
            result = translate_titles()
        self.chain = build.call_args.args[0] if build.called else None
        return model, result

    def _titles(self, document: Document) -> tuple[str, str]:
        document.refresh_from_db()
        return document.title, document.original_title

    def test_the_english_title_replaces_the_amharic_one(self):
        law = create_document(title=VAT)
        english = create_document(title="Licensing Directive")

        model, result = self._translate({"1": "Value Added Tax Proclamation"})

        self.assertEqual(result, (1, 0))
        self.assertEqual(
            self._titles(law), ("Value Added Tax Proclamation (No. 1341)", VAT)
        )
        self.assertEqual(self._titles(english), ("Licensing Directive", ""))
        self.assertNotIn("Licensing", model.asked[0])

    def test_issues_of_a_newspaper_share_one_translation(self):
        first = create_document(title=f"{NEWSPAPER} (No. 75, 2007 E.C.)")
        self._translate({"1": "Revenue for Development Newspaper"})
        later = create_document(title=f"{NEWSPAPER} (No. 201, 2019 E.C.)")

        model, result = self._translate()

        self.assertEqual((model.asked, result), ([], (1, 0)))
        name = "Revenue for Development Newspaper"
        self.assertEqual(self._titles(first)[0], f"{name} (No. 75, 2007 E.C.)")
        self.assertEqual(self._titles(later)[0], f"{name} (No. 201, 2019 E.C.)")

    def test_a_translation_with_another_year_is_refused(self):
        title = "የ2015 በጀት ዓመት ዕቅድ"
        for wrong in (
            "2022/23 E.C. Fiscal Year Plan",
            "E.C. Fiscal Year Plan",
            "2015 Fiscal Year Plan",  # would read as the Gregorian year
            "የ2015 E.C. Plan",
            7,
        ):
            with self.subTest(wrong=wrong):
                Document.objects.all().delete()
                plan = create_document(title=title)
                _, result = self._translate({"1": wrong})
                self.assertEqual(result, (0, 1))
                self.assertEqual(self._titles(plan), (title, ""))

        _, result = self._translate({"1": "2015 E.C. Fiscal Year Plan"})
        self.assertEqual(result, (1, 0))

    @override_settings(LLM_CHAIN="groq:a,gemini:b,gemini:c,groq:d")
    def test_only_gemini_translates(self):
        create_document(title=VAT)
        _, result = self._translate(LLMUnavailableError("busy"))
        self.assertEqual(self.chain, ["gemini:b", "gemini:c"])
        self.assertEqual(result, (0, 1))

    @patch("documents.services.english_titles.TITLES_PER_REQUEST", 1)
    def test_what_was_translated_before_the_models_gave_out_is_kept(self):
        create_document(title=VAT)
        create_document(title=NEWSPAPER)
        _, result = self._translate({"1": "One Title"}, LLMUnavailableError("busy"))
        self.assertEqual(result, (1, 1))

    def test_a_harvest_keeps_the_translation_until_the_title_changes(self):
        law = create_document(title=VAT)
        self._translate({"1": "Value Added Tax Proclamation"})

        def harvest(title: str) -> tuple[str, str]:
            item = DiscoveredItem(
                law.source_url, title, law.category, law.source_page, None, None
            )
            register_document(item, source=law.source)
            return self._titles(law)

        self.assertEqual(harvest(VAT), ("Value Added Tax Proclamation (No. 1341)", VAT))
        renamed = "የተጨማሪ እሴት ታክስ (ማሻሻያ) አዋጅ (No. 1341)"
        self.assertEqual(harvest(renamed), (renamed, ""))
