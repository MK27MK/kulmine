"""The review of one section of a markdown file: the status of its elements (`elements.py`) against the text a person
approved, and the approved text after the person approves some of them or takes an approval back.

The approved texts of a section are `{"approved": …, "partly": …}`, as `.kulmine/approvals.json` keeps them under `files` and
`partly`: at most one of the two is a text. `partly` holds the approved elements of a section in its first review, until the
person has approved them all. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

import elements
from elements import Comparison, Element
from file_sections import Section

NO_TEXTS = {"approved": None, "partly": None}


def text_of(texts: dict | None) -> str | None:
    texts = texts or NO_TEXTS
    return texts.get("approved") if texts.get("approved") is not None else texts.get("partly")


@dataclass(frozen=True)
class SectionReview:
    """`compared_text` is the approved text without the parts the person disabled since, in the form the store keeps."""
    section: Section
    texts: dict
    compared_text: str | None

    @property
    def is_first_review(self) -> bool:
        return self.texts.get("approved") is None

    @property
    def is_heading_alone(self) -> bool:
        return not self.section.is_top and "\n" not in self.section.text and "\n" not in (self.compared_text or "")

    @property
    def comparisons(self) -> tuple[Comparison, ...]:
        return elements.compare(self.section.text, self.compared_text or "", self.section.is_top)

    @property
    def status(self) -> str:
        if self.compared_text is None:
            return "new"
        if self.compared_text == self.section.text or not self.is_heading_alone and all(
                comparison.status == "approved" for comparison in self.comparisons):
            return "approved"
        return "new" if self.is_first_review else "changed"


def keys_of(some_elements: Iterable[Element]) -> list[tuple[str, int, str]]:
    return [element.key for element in some_elements]


def texts_with(section: Section, kept_elements: list[Element], is_first_review: bool) -> dict:
    """The approved texts of a section that hold these elements: its own text once they are all of its elements."""
    if not kept_elements:
        return dict(NO_TEXTS)
    if keys_of(kept_elements) == keys_of(elements.read_approved(section.text, section.is_top).elements):
        return {"approved": section.text, "partly": None}
    heading, _ = elements.split_heading(section.text, section.is_top)
    text = elements.write_approved(heading, kept_elements)
    return {"approved": None, "partly": text} if is_first_review else {"approved": text, "partly": None}


def approve(review: SectionReview, element_ids: list[str] | None) -> dict:
    """The approved texts once the person approves these elements, or the whole text of the section with None."""
    if element_ids is None or not review.comparisons:
        return {"approved": review.section.text, "partly": None}
    if not element_ids:
        return review.texts
    # A moved element counts as new at its new place and as removed at the old one: one approval settles both.
    n_of_moved_by_words = Counter((comparison.current.kind, comparison.current.meaning) for comparison in review.comparisons
                                  if comparison.status == "new" and comparison.id in element_ids)
    kept_elements = []
    for comparison in review.comparisons:
        current, approved = comparison.current, comparison.approved
        if current and (comparison.status == "approved" or comparison.id in element_ids):
            kept_elements.append(current)
        elif approved and comparison.id not in element_ids:
            if comparison.status == "removed" and n_of_moved_by_words[approved.kind, approved.meaning]:
                n_of_moved_by_words[approved.kind, approved.meaning] -= 1
            else:
                kept_elements.append(approved)
    return texts_with(review.section, kept_elements, review.is_first_review)


def take_back(review: SectionReview, element_ids: list[str] | None, earlier_texts: dict | None) -> dict:
    """The approved texts once the person takes back the approval of these elements, or of the whole section with None. An
    element that `earlier_texts` hold in another version gets that version back, to compare with again."""
    section, earlier_text = review.section, text_of(earlier_texts)
    if not review.comparisons:
        return dict(NO_TEXTS) if earlier_text in (None, section.text) else {**NO_TEXTS, **(earlier_texts or {})}
    if element_ids == []:
        return review.texts
    earlier_comparisons = elements.compare(section.text, earlier_text or "", section.is_top)
    earlier_version_by_id = {comparison.id: comparison.approved for comparison in earlier_comparisons if comparison.current}
    is_first_review = review.is_first_review or (earlier_texts or NO_TEXTS).get("approved") is None
    versions: list[Element | None] = []
    for comparison in review.comparisons:
        version = comparison.approved
        if comparison.status == "approved" and (element_ids is None or comparison.id in element_ids):
            version = earlier_version_by_id.get(comparison.id)
            if version and version.key == comparison.current.key:
                # The earlier text holds the element as it reads now, so nothing is left to compare it with.
                version, is_first_review = None, True
        versions.append(version)
    kept_elements = in_place(review.comparisons, versions)
    if element_ids is None:
        waiting_keys = keys_of(comparison.approved for comparison in review.comparisons if not comparison.current)
        kept_elements += [(place, element) for place, element in in_place(
            earlier_comparisons, [None if comparison.current else comparison.approved for comparison in earlier_comparisons])
            if element.key not in waiting_keys]
    return texts_with(section, [element for _, element in sorted(kept_elements, key=lambda kept: kept[0])], is_first_review)


def in_place(comparisons: tuple[Comparison, ...], versions: list[Element | None]) -> list[tuple[float, Element]]:
    """The versions to keep of the compared elements, each with its place among the elements of the section: a removed one
    stands before the element under it."""
    placed_elements, n_of_elements_above = [], 0
    for comparison, version in zip(comparisons, versions):
        if version:
            placed_elements.append((n_of_elements_above if comparison.current else n_of_elements_above - 0.5, version))
        n_of_elements_above += comparison.current is not None
    return placed_elements
