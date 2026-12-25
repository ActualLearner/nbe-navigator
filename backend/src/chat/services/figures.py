"""Every rate and amount in an answer must stand in the text it was written from.

A model once answered "The VAT rate is 6 percent [1]" from a law that names no such
rate. A reader can't see that, and code can: the figure isn't there.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal

_UNITS = {
    word: value
    for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
_TENS = {
    word: value * 10
    for value, word in enumerate(
        "twenty thirty forty fifty sixty seventy eighty ninety".split(), start=2
    )
}
_SCALES = {
    "hundred": 100,
    "thousand": 10**3,
    "million": 10**6,
    "billion": 10**9,
    "trillion": 10**12,
}
_WORD = "|".join([*_UNITS, *_TENS, *_SCALES])
_SPELLED = rf"(?:{_WORD})(?:(?:[\s-]+(?:and\s+)?)(?:{_WORD}))*"
# "5,000,000", "5 000 000", "12.5"
_DIGITS = r"\d{1,3}(?:[, ]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_SCALED = rf"(?:{_DIGITS})(?:\s*(?:hundred|thousand|million|billion|trillion)\b)?"
_NUMBER = rf"(?<![\d.,])(?:{_SCALED})|\b(?:{_SPELLED})\b"
_PERCENT = r"%|per\s?cent(?:um|age)?\b|በመቶ|ፐርሰንት"

_ANY_NUMBER = re.compile(_NUMBER, re.IGNORECASE)
# "15 (fifteen) percent" and "fifteen percent (15%)" both say 15.
_RATE = re.compile(
    rf"(?P<number>{_NUMBER})\s*(?:\(\s*(?P<again>{_NUMBER})\s*\)\s*)?(?:{_PERCENT})",
    re.IGNORECASE,
)
_AMOUNT = re.compile(
    rf"\b(?:birr|etb)\s*(?P<after>{_NUMBER})|(?P<before>{_NUMBER})\s*(?:birr|etb)\b",
    re.IGNORECASE,
)
# A table gives the unit once, in its heading: | Rate (%) |
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$", re.MULTILINE)


def _value(number: str) -> Decimal:
    text = number.lower()
    total = current = Decimal(0)
    one = Decimal(1)
    for token in re.findall(rf"{_DIGITS}|{_WORD}", text):
        if token in _SCALES:
            scale = _SCALES[token]
            if scale == 100:
                current = (current or one) * scale
            else:
                total += (current or one) * scale
                current = Decimal(0)
        elif token in _UNITS or token in _TENS:
            current += _UNITS.get(token, 0) + _TENS.get(token, 0)
        else:
            current += Decimal(re.sub(r"[, ]", "", token))
    return total + current


def _plain(text: str) -> str:
    return re.sub(r"[\u00a0\u2007\u2009\u202f]", " ", text).replace("*", "")


def _rates(text: str) -> dict[Decimal, str]:
    return {
        _value(match[group]): match[0]
        for match in _RATE.finditer(text)
        for group in ("number", "again")
        if match[group]
    }


def _in_a_table_of_millions(text: str, known: set[Decimal]) -> bool:
    """Whether "1,234.5 million" stands as 1,234.5 under a heading "in millions".

    Shorter numbers prove nothing: a 5 is somewhere in every text.
    """
    digits = re.search(_DIGITS, text)
    if not digits or not re.search("thousand|million|billion", text, re.IGNORECASE):
        return False
    return len(re.sub(r"\D", "", digits[0])) >= 3 and _value(digits[0]) in known


def _amounts(text: str) -> dict[Decimal, str]:
    return {
        _value(match["after"] or match["before"]): match[0]
        for match in _AMOUNT.finditer(text)
    }


def unsupported_figures(answer: str, sources: Iterable[str]) -> list[str]:
    """The rates and Birr amounts in ``answer`` that no source text contains."""
    answer = _plain(answer)
    rates, amounts = _rates(answer), _amounts(answer)
    if not rates and not amounts:
        return []
    known_rates: set[Decimal] = set()
    known_numbers: set[Decimal] = set()
    for source in map(_plain, sources):
        known_numbers.update(_value(m[0]) for m in _ANY_NUMBER.finditer(source))
        known_rates.update(_rates(source))
        for row in _TABLE_ROW.finditer(source):
            known_rates.update(_value(m[0]) for m in _ANY_NUMBER.finditer(row[0]))
    return [
        text.strip() for value, text in rates.items() if value not in known_rates
    ] + [
        text.strip()
        for value, text in amounts.items()
        if value not in known_numbers
        and not _in_a_table_of_millions(text, known_numbers)
    ]
