"""The review of one section of a markdown file: the status of its elements (`elements.py`) against the text a person
approved, and the approved text after the person approves some of them or takes an approval back.

The approved texts of a section are `{"approved": …, "partly": …}`, as `.kulmine/approvals.json` keeps them under `files` and
`partly`: at most one of the two is a text. `partly` holds the approved elements of a section in its first review, until the
person has approved them all. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Optional, Tuple

import elements
from elements import Comparison, Element
from file_sections import Section, normal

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


# An element of a section (None when the section lost it) and its approved version (None when no one approved it).
Version = Tuple[Optional[Element], Optional[Element]]


def texts_with(section: Section, versions: list[Version], is_first_review: bool) -> dict:
    """The approved texts of a section from the approved version of each of its elements: its own text once they are all
    approved."""
    kept_elements = [approved for _, approved in versions if approved]
    if not kept_elements:
        return dict(NO_TEXTS)
    if keys_of(kept_elements) == keys_of(elements.read_approved(section.text, section.is_top).elements):
        return {"approved": section.text, "partly": None}
    heading, _ = elements.split_heading(section.text, section.is_top)
    text = elements.write_approved(heading, kept_elements)
    are_approved = [approved is not None and approved.key == current.key for current, approved in versions if current]
    if are_approved != [comparison.status == "approved" for comparison in elements.compare(section.text, normal(text), section.is_top)
                        if comparison.current]:
        # Of two equal elements a person approved one: the unapproved one goes in the text too, to keep its place.
        kept_keys = keys_of(kept_elements)
        text = elements.write_approved(heading, [approved or replace(current, is_approved=False) for current, approved in versions
                                                 if approved or current.key in kept_keys])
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
    versions: list[Version] = []
    for comparison in review.comparisons:
        current, approved = comparison.current, comparison.approved
        if current:
            is_approved = comparison.status == "approved" or comparison.id in element_ids
            versions.append((current, current if is_approved else approved))
        elif n_of_moved_by_words[approved.kind, approved.meaning]:
            n_of_moved_by_words[approved.kind, approved.meaning] -= 1
        elif comparison.id not in element_ids:
            versions.append((None, approved))
    if not versions:
        # The section lost all its elements, and the person approved the loss of each: its heading is left.
        return {"approved": review.section.text, "partly": None}
    return texts_with(review.section, versions, review.is_first_review)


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
    versions: list[Version] = []
    for comparison in review.comparisons:
        approved = comparison.approved
        if comparison.status == "approved" and (element_ids is None or comparison.id in element_ids):
            approved = earlier_version_by_id.get(comparison.id)
            if approved and approved.key == comparison.current.key:
                # The earlier text holds the element as it reads now, so nothing is left to compare it with.
                approved, is_first_review = None, True
        versions.append((comparison.current, approved))
    placed_versions = in_place(versions)
    if element_ids is None:
        waiting_keys = keys_of(comparison.approved for comparison in review.comparisons if not comparison.current)
        placed_versions += [(place, (current, approved)) for place, (current, approved) in in_place(
            [(comparison.current, comparison.approved) for comparison in earlier_comparisons])
            if not current and approved.key not in waiting_keys]
    return texts_with(section, [version for _, version in sorted(placed_versions, key=lambda placed: placed[0])], is_first_review)


def in_place(versions: list[Version]) -> list[tuple[float, Version]]:
    """Each version with its place among the elements of the section: a lost element stands before the one under it."""
    placed_versions, n_of_elements_above = [], 0
    for current, approved in versions:
        placed_versions.append((n_of_elements_above if current else n_of_elements_above - 0.5, (current, approved)))
        n_of_elements_above += current is not None
    return placed_versions
