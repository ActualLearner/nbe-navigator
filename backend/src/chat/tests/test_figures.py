"""An answer's rates and amounts must stand in the excerpts it was written from."""

from django.test import SimpleTestCase, TransactionTestCase

from chat.services.figures import unsupported_figures
from chat.services.rag_chain import RagChatBot
from core.document import Chunk
from core.llm import RESTART, FakeLLMClient, LLMUnavailableError
from documents.tests import factories

from .helpers import drain
from .test_orchestrator import FakeVectorAdapter

VAT = "6/ Article 21 (6) is replaced. The tax withheld shall be 50 percent of the tax."


class UnsupportedFiguresTests(SimpleTestCase):
    def test_a_rate_that_no_source_gives(self):
        # 6 is there, as the number of an article.
        self.assertEqual(
            unsupported_figures("The VAT rate is\u202f6\u202fpercent [1]", [VAT]),
            ["6 percent"],
        )

    def test_the_same_rate_in_other_words(self):
        for source in (
            "at the rate of 15%",
            "fifteen percent",
            "15 (fifteen) per cent",
            "fifteen percent (15%)",
            "15 በመቶ",
            "| Goods | Rate (%) |\n|---|---|\n| All | 15 |",
        ):
            with self.subTest(source):
                self.assertEqual(unsupported_figures("It is **15 %**.", [source]), [])

    def test_the_same_amount_in_other_words(self):
        for source in (
            "Birr 5,000,000,000",
            "Birr 5 billion",
            "five billion Birr",
            "5 000 000 000",
        ):
            with self.subTest(source):
                self.assertEqual(
                    unsupported_figures("At least Birr 5 Billion.", [source]), []
                )
        self.assertEqual(
            unsupported_figures("At least Birr 5 billion.", ["Birr 500 million"]),
            ["Birr 5 billion"],
        )

    def test_compound_numbers(self):
        source = "two hundred and fifty thousand Birr and 12.5 percent"
        self.assertEqual(unsupported_figures("Birr 250,000, plus 12.5%", [source]), [])

    def test_a_table_in_millions(self):
        table = "Government deposits, in millions of Birr\n| 2025 | 1,234.5 | 5 |"
        self.assertEqual(
            unsupported_figures("They were Birr 1,234.5 million.", [table]), []
        )
        self.assertEqual(
            unsupported_figures("They were Birr 5 million.", [table]),
            ["Birr 5 million"],
        )

    def test_other_numbers_are_left_alone(self):
        self.assertEqual(
            unsupported_figures("Directive SBB/88/2024 gives 30 days [2].", [""]), []
        )


class FailsSecond(FakeLLMClient):
    async def astream(self, messages):
        if len(messages) > 2:
            raise LLMUnavailableError("limit reached")
        async for token in super().astream(messages):
            yield token


class Recorder(FakeLLMClient):
    prompt = ""

    async def astream(self, messages):
        self.prompt = self.prompt or str([m["content"] for m in messages])
        async for token in super().astream(messages):
            yield token


class CheckedAnswerTests(TransactionTestCase):
    def setUp(self):
        factories.seed_sources()

    def ask(self, llm, question="What is the VAT rate?", text=VAT):
        docs = [Chunk(page_content=text, metadata={"source_url": "https://a.et/v.pdf"})]
        bot = RagChatBot(FakeVectorAdapter(docs), llm)
        events = drain(bot.stream_answer(question, history=[]))
        return list(events)

    def test_an_invented_rate_is_answered_again(self):
        events = self.ask(
            FakeLLMClient(["VAT is 6 percent [1].", "I couldn't find the VAT rate."])
        )
        self.assertEqual(sum("restart" in event for event in events), 1)
        self.assertEqual(events[-1]["result"].answer, "I couldn't find the VAT rate.")
        self.assertNotIn(RESTART, "".join(event.get("token", "") for event in events))

    def test_a_second_invented_rate_carries_a_warning(self):
        events = self.ask(FakeLLMClient(["It is 6 percent [1].", "It is 7% [1]."]))
        answer = events[-1]["result"].answer
        self.assertTrue(answer.startswith("It is 7% [1]."))
        self.assertIn("I couldn't find 7% in the documents", answer)

    def test_the_first_answer_stays_with_a_warning_when_no_model_is_left(self):
        answer = self.ask(FailsSecond(["It is 6 percent [1]."]))[-1]["result"].answer
        self.assertTrue(answer.startswith("It is 6 percent [1]."))
        self.assertIn("I couldn't find 6 percent in the documents", answer)

    def test_an_english_question_is_not_answered_in_amharic(self):
        amharic = "የተጨማሪ እሴት ታክስ መጣኔ 50 በመቶ ነው [1]."
        events = self.ask(FakeLLMClient([amharic, "It is 50 percent [1]."]))
        self.assertEqual(events[-1]["result"].answer, "It is 50 percent [1].")

        for question in (
            "የታክስ መጣኔ ስንት ነው?",
            "What is the VAT rate? Answer in Amharic.",
        ):
            with self.subTest(question):
                events = self.ask(FakeLLMClient([amharic]), question)
                self.assertFalse(any("restart" in event for event in events))

    def test_only_a_question_in_amharic_gets_the_amharic_lines(self):
        amharic = "የሚከፈለው ታክስ ሃምሳ በመቶ ነው"
        for question, shown in (
            ("What is the VAT rate?", False),
            ("የታክስ መጣኔ ስንት ነው?", True),
        ):
            with self.subTest(question):
                llm = Recorder(["It is 50 percent [1]."])
                self.ask(llm, question, text=f"{amharic}\n{VAT}")
                self.assertIn(VAT, llm.prompt)
                self.assertEqual(amharic in llm.prompt, shown)

    def test_the_last_passages_go_when_the_first_model_cannot_read_them_all(self):
        passages = [f"Passage {n}. " + "banking policy " * 110 for n in range(10)]
        docs = [
            Chunk(page_content=text, metadata={"source_url": f"https://a.et/{n}.pdf"})
            for n, text in enumerate(passages)
        ]
        for question, read in (("What is the policy?", 7), ("ፖሊሲው ምንድን ነው?", 10)):
            with self.subTest(question):
                llm = Recorder(["It is a policy [1]."])
                bot = RagChatBot(FakeVectorAdapter(docs), llm)
                drain(bot.stream_answer(question, history=[]))
                shown = [n for n in range(10) if f"Passage {n}." in llm.prompt]
                self.assertEqual(shown, list(range(read)))

    def test_a_right_answer_is_written_once(self):
        events = self.ask(FakeLLMClient(["Half of it, 50% of the tax [1]."]))
        self.assertFalse(any("restart" in event for event in events))
        self.assertEqual(events[-1]["result"].answer, "Half of it, 50% of the tax [1].")
