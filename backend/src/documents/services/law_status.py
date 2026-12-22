"""Whether a law still applies: which later laws replaced or amended it, or a draft.

Worked out on read from the references stored with each document, so a law
harvested today changes the status of the ones it replaces at once.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from django.db.models import Case, Q, When

from documents.models import Document
from documents.services.library import with_publication_parts

# How the institutions mark what they publish for comment, in the title, the file name
# or the category. The text is no help: bank drafts are in many directives.
_DRAFT = r"(^|[^a-z])draft([^a-z]|$)|public.consultation|ረቂቅ"


@dataclass(frozen=True, slots=True)
class Law:
    id: int
    title: str
    reference: str
    repeals: tuple[str, ...]
    amends: tuple[str, ...]
    issued: tuple[int, int, int]
    draft: bool = False

    def as_link(self) -> dict:
        return {"id": self.id, "title": self.title, "reference": self.reference}


@dataclass(frozen=True, slots=True)
class LawStatus:
    replaced_by: tuple[Law, ...] = ()
    amended_by: tuple[Law, ...] = ()
    replaces: tuple[Law, ...] = ()
    amends: tuple[Law, ...] = ()
    draft: bool = False

    @property
    def label(self) -> str:
        if self.draft:
            return "draft"
        if self.replaced_by:
            return "replaced"
        return "amended" if self.amended_by else ""

    @property
    def note(self) -> str:
        """The status in words, for the model that answers questions."""
        if self.draft:
            return "Draft: published for comment and not in force."
        if self.replaced_by:
            names = "; ".join(law.title for law in self.replaced_by)
            return f"No longer in force: replaced by {names}."
        if self.amended_by:
            return f"Amended by {'; '.join(law.title for law in self.amended_by)}."
        return ""


def _order(reference: str) -> tuple[str, int]:
    """What can be compared: proclamations by number, directives by year."""
    kind = "number" if reference.startswith("PROCLAMATION/") else "year"
    return kind, int(reference.rsplit("/", 1)[1])


def _names(law: Law, listed: tuple[str, ...], target: Law) -> bool:
    """Whether ``law`` names ``target`` in ``listed`` and can be the later one."""
    if not target.reference or law.reference == target.reference:
        return False
    for reference in listed:
        series, _, year = reference.partition("/*/")
        if year:
            # Every law of the series issued before this one.
            if target.reference.startswith(f"{series}/"):
                kind, target_year = _order(target.reference)
                if kind == "year" and target_year < int(year):
                    return True
                if target_year == int(year) and target.issued < law.issued:
                    return True
        elif reference == target.reference:
            if not law.reference:
                return True
            (kind, own), (target_kind, other) = (
                _order(law.reference),
                _order(target.reference),
            )
            # A misread number must not let an older law replace a newer one.
            return kind != target_kind or own >= other
    return False


def _once(laws: list[Law]) -> tuple[Law, ...]:
    """One law per reference: some are published as several files. Newest first."""
    kept: dict[str, Law] = {}
    for law in sorted(laws, key=lambda law: (law.issued, law.id), reverse=True):
        kept.setdefault(law.reference or str(law.id), law)
    return tuple(kept.values())


class LawBook:
    """Every law in the library that names itself or another law, and every draft."""

    def __init__(self, laws: list[Law]):
        self._laws = laws
        self._by_id = {law.id: law for law in laws}

    @classmethod
    def load(cls) -> LawBook:
        draft = (
            Q(title__iregex=_DRAFT)
            | Q(filename__iregex=_DRAFT)
            | Q(category__iregex=_DRAFT)
        )
        rows = (
            with_publication_parts(Document.objects.publications())
            .annotate(draft=Case(When(draft, then=True), default=False))
            .exclude(Q(reference="") & Q(repeals=[]) & Q(amends=[]) & Q(draft=False))
            .values_list(
                "id",
                "title",
                "filename",
                "reference",
                "repeals",
                "amends",
                "pub_year",
                "pub_month",
                "pub_day",
                "draft",
            )
        )
        return cls(
            [
                Law(
                    id=pk,
                    title=title or filename,
                    reference=reference,
                    # What a draft would replace still applies.
                    repeals=() if is_draft else tuple(repeals),
                    amends=() if is_draft else tuple(amends),
                    issued=(year or 0, month or 0, day or 0),
                    draft=is_draft,
                )
                for (
                    pk,
                    title,
                    filename,
                    reference,
                    repeals,
                    amends,
                    year,
                    month,
                    day,
                    is_draft,
                ) in rows
            ]
        )

    def _replacing(self, target: Law) -> list[Law]:
        return [law for law in self._laws if _names(law, law.repeals, target)]

    def replaced_ids(self) -> list[int]:
        """The laws that are no longer in force."""
        return [law.id for law in self._laws if self._replacing(law)]

    def later_ids(self, document_ids: Iterable[int]) -> set[int]:
        """The laws in force that replaced or amended these, also through another law."""
        found: set[int] = set()
        todo = list(document_ids)
        while todo:
            law = self._by_id.get(todo.pop())
            if law is None:
                continue
            for other in self._laws:
                if other.id not in found and _names(
                    other, other.repeals + other.amends, law
                ):
                    found.add(other.id)
                    todo.append(other.id)
        return found.difference(self.replaced_ids())

    def status(self, document_id: int) -> LawStatus:
        law = self._by_id.get(document_id)
        if law is None:
            return LawStatus()
        if law.draft:
            return LawStatus(draft=True)
        replaced_by = _once(self._replacing(law))
        # An amendment that was itself replaced no longer changes anything.
        amended_by = _once(
            [
                other
                for other in self._laws
                if _names(other, other.amends, law) and not self._replacing(other)
            ]
        )
        return LawStatus(
            replaced_by=replaced_by,
            amended_by=() if replaced_by else amended_by,
            replaces=_once([o for o in self._laws if _names(law, law.repeals, o)]),
            amends=_once([o for o in self._laws if _names(law, law.amends, o)]),
        )


def later_law_urls(source_urls: Iterable[str]) -> list[str]:
    """Other files, one per law, that replaced or amended the laws in these files."""
    documents = Document.objects.publications()
    found = documents.filter(source_url__in=list(source_urls))
    known = dict(found.values_list("pk", "reference"))
    later = LawBook.load().later_ids(known) - known.keys()
    searchable = documents.filter(pk__in=later, embedded=True).order_by("pk")
    by_law = {
        reference or url: url
        for reference, url in searchable.values_list("reference", "source_url")
        if not reference or reference not in known.values()
    }
    return list(by_law.values())
