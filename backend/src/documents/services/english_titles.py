"""English titles for documents whose institution names them in Amharic only.

``title`` is what the library, search, chat sources and emails show, so it becomes the
English one. The institution's own title moves to ``original_title``.
"""

from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from itertools import batched
from typing import TypeGuard

from django.conf import settings

from core.llm import LLMUnavailableError, build_llm
from documents.models import Document
from documents.services.language_filter import ethiopic_ratio

logger = logging.getLogger(__name__)

TITLES_PER_REQUEST = 20
MAX_TITLE_LENGTH = 250

# "(No. 1395)" or "(No. 201, 2019 E.C.)" at the end. Kept as it is, so a translation
# can't change a law's number, and issues of a newspaper share one translation.
_NUMBER = re.compile(r"\s*(\(No\. [^()]*\))\s*$")

_INSTRUCTIONS = """\
You translate the titles of official Ethiopian tax, customs and finance documents from \
Amharic to English, for a library used by business owners.

Use the terms of the English versions of Ethiopian laws:
አዋጅ Proclamation; ደንብ Regulation; መመሪያ Directive; ረቂቅ Draft; ማሻሻያ Amendment; \
ቅጽ Form, but Volume before a number; ማሳወቂያ Declaration; ጋዜጣ Newspaper; የሚኒስትሮች ምክር ቤት Council of Ministers; \
መጽሄት Magazine; የገቢዎች ሚኒስቴር Ministry of Revenues; የተጨማሪ እሴት ታክስ Value Added Tax; \
ተርን ኦቨር ታክስ Turnover Tax; ኤክሳይዝ ታክስ Excise Tax; የቴምብር ቀረጥ Stamp Duty; ጫት Khat; \
የወጪ መጋራት Cost Sharing; የሽያጭ መመዝገቢያ መሣሪያ Cash Register Machine; \
ደረሰኝ Receipt; በማስተላለፊያ ዋጋ የሚደረግ ግብይት Transfer Pricing; \
የጋራ ኢንቨስትመንት ፈንድ Collective Investment Fund; በጀት ዓመት Fiscal Year; ሪፖርት Report; ዕቅድ Plan; ቁጥር No.; \
ገቢ ለልማት Revenue for Development; ገቢያችን ህልውናችን Our Revenue, Our Existence.

Rules:
- Translate names too; never spell Amharic words in Latin letters.
- Name the subject first and the kind of document last: "Excise Tax (Amendment) \
Proclamation", "Tax Agent Licensing Directive". Name a kind only if the title does, once.
- Title case, with small words (and, for, of, the) in lower case.
- Be exact and short. Leave out that the document was issued, and to what end: \
"የሽያጭ መመዝገቢያ መሣሪያ አጠቃቀምን በሚመለከት የወጣ መመሪያ" is "Cash Register Machine Usage Directive".
- Keep every number exactly as it is written. A year on its own is in the Ethiopian \
calendar: never convert it, and mark it: "2015 E.C. Fiscal Year Plan", "2016-2018 E.C.".
- The category in square brackets is context and may be wrong. Do not repeat it.

Answer with one JSON object that maps each line's number to its English title."""


def is_amharic(title: str) -> bool:
    return ethiopic_ratio(title) > 0


def _split_number(title: str) -> tuple[str, str]:
    match = _NUMBER.search(title)
    return (title[: match.start()], f" {match[1]}") if match else (title, "")


def _is_sound(english: object, original: str) -> TypeGuard[str]:
    """A translation in Latin script that has the same numbers as the original."""
    if not isinstance(english, str) or is_amharic(english):
        return False
    # "2015 Fiscal Year" alone reads as 2015, and means 2022/23.
    if "በጀት ዓመት" in original and "E.C." not in english:
        return False
    # Amharic writes the disease without its number.
    numbers = re.findall(r"\d+", english.replace("COVID-19", "COVID"))
    return 3 <= len(english.strip()) <= MAX_TITLE_LENGTH and sorted(numbers) == sorted(
        re.findall(r"\d+", original)
    )


def translate(names: dict[str, str]) -> dict[str, str]:
    """English for each Amharic name (name -> category), without those that failed."""
    # Only Gemini: the models on Groq don't know enough Amharic. gpt-oss-20b called a
    # third of the library "Income Tax (Amendment) Proclamation". Late beats wrong.
    chain = [
        e for e in settings.LLM_CHAIN.split(",") if e.strip().startswith("gemini:")
    ]
    llm = build_llm(chain, model_kwargs={"response_format": {"type": "json_object"}})
    english: dict[str, str] = {}
    for batch in batched(names.items(), TITLES_PER_REQUEST):
        lines = "\n".join(
            f"{n}. [{category}] {name}" for n, (name, category) in enumerate(batch, 1)
        )
        prompt = [
            {"role": "system", "content": _INSTRUCTIONS},
            {"role": "user", "content": lines},
        ]
        try:
            answer = llm.invoke(prompt)
        except LLMUnavailableError as exc:
            logger.warning("No model to translate titles; the next run tries: %s", exc)
            break
        try:
            translated = json.loads(answer.content)
        except ValueError:
            logger.warning("Title translation was not JSON: %.80s", answer.content)
            continue
        for n, (name, _) in enumerate(batch, 1):
            candidate: object = (
                translated.get(str(n)) if isinstance(translated, dict) else None
            )
            if _is_sound(candidate, name):
                english[name] = candidate.strip()
            else:
                logger.warning("Title not translated: %s -> %.120r", name, candidate)
    return english


def translate_titles() -> tuple[int, int]:
    """Name every Amharic-titled document in English; return (renamed, left)."""
    waiting: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    categories: dict[str, str] = {}
    known: dict[str, str] = {}
    documents = Document.objects.publications()
    for pk, title, original, category in documents.values_list(
        "pk", "title", "original_title", "category"
    ):
        if is_amharic(title):
            name, number = _split_number(title)
            waiting[name].append((pk, title, number))
            categories[name] = category
        elif original:
            known[_split_number(original)[0]] = _split_number(title)[0]

    unknown = {name: categories[name] for name in waiting if name not in known}
    if unknown:
        known |= translate(unknown)

    renamed = 0
    for name, rows in waiting.items():
        if name not in known:
            continue
        for pk, title, number in rows:
            documents.filter(pk=pk, title=title).update(
                title=known[name] + number, original_title=title
            )
            renamed += 1
    return renamed, sum(map(len, waiting.values())) - renamed
