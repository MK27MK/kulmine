"""The approvals of a file when the user disables a part of it, or enables the part again (`disabled.py`): an approved element
stays approved, an unapproved one stays to review, and the approvals of the text cut out wait on the part for its return.

The part keeps them in `approvals`:

- `texts_before` and `texts_after`: the approved texts (`section_review.py`), before and after the cut, of the sections that
  the cut changed, by key. While the sections still have `texts_after`, the return of the part puts `texts_before` back;
- `sections`, for a part that returns after other approvals: the approved texts of the elements cut out and the
  `is_first_review` of their section, first for the section the cut begins in (None when the cut begins the file), then for each
  section whose heading went with the cut;
- `is_start_approved` and `is_end_approved`: whether the element cut in two at each end of the part was approved.

A part disabled before kulmine kept them has no `approvals`. Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import disabled
import elements
from elements import Comparison, Element
from file_sections import HEADING, Section, line_numbers, line_ranges, sections
from section_review import NO_TEXTS, SectionReview, Version, text_of, texts_with

LINE_BREAK = re.compile(r"\r\n|\r|\n")


@dataclass(frozen=True)
class Edit:
    """The replacement of `n_of_removed` characters at the offset `start` of a file by `n_of_inserted` others."""
    start: int
    n_of_removed: int
    n_of_inserted: int

    def new_offset(self, old_offset: int) -> int:
        """Where the end of a text that stood before `old_offset` is now."""
        if old_offset <= self.start:
            return old_offset
        return max(old_offset - self.n_of_removed, self.start) + self.n_of_inserted

    def old_ranges(self, first: int, end: int) -> list[tuple[int, int]]:
        """The old offsets of the characters from `first` to `end` of the new text, without the inserted ones."""
        n_of_added = self.n_of_inserted - self.n_of_removed
        ranges = [(first, min(end, self.start)), (max(first, self.start + self.n_of_inserted) - n_of_added, end - n_of_added)]
        return [(range_first, range_end) for range_first, range_end in ranges if range_first < range_end]

    def is_inserted(self, new_offset: int) -> bool:
        return self.start <= new_offset < self.start + self.n_of_inserted

    def is_removed(self, old_offset: int) -> bool:
        return self.start <= old_offset < self.start + self.n_of_removed


@dataclass(frozen=True)
class PlacedElement:
    """An element of a file and the offsets of its lines. `comparison` is None in the text after the edit."""
    element: Element
    first: int
    end: int
    comparison: Comparison | None = None


class PlacedSection:
    """A section of a file with the offset of its first line and its elements."""

    def __init__(self, section: Section, line_places: list[tuple[int, int]], numbers: list[int], review: SectionReview | None) -> None:
        self.section, self.review = section, review
        self.first, self.heading_end = line_places[section.line - 1]
        self.elements: list[PlacedElement] = []
        # An approved element that the section lost, and the end of the text it stood after.
        self.removed_elements: list[tuple[int, Element]] = []
        end_above = self.first if section.is_top else self.heading_end
        comparisons = review.comparisons if review else [
            Comparison("", "new", element, None) for element in elements.read_approved(section.text, section.is_top).elements]
        for comparison in comparisons:
            if comparison.current is None:
                self.removed_elements.append((end_above, comparison.approved))
                continue
            first = line_places[numbers[comparison.current.first] - 1][0]
            end_above = line_places[numbers[comparison.current.last] - 1][1]
            self.elements.append(PlacedElement(comparison.current, first, end_above, comparison if review else None))


def placed_sections(source: str, reviews: list[SectionReview] | None = None) -> list[PlacedSection]:
    """The sections of a file from its text with its own line breaks, each with its review when `reviews` has them."""
    line_places, first = [], 0
    for line_break in LINE_BREAK.finditer(source):
        line_places.append((first, line_break.start()))
        first = line_break.end()
    line_places.append((first, len(source)))
    source_lines = LINE_BREAK.sub("\n", source).split("\n")
    found_sections = [review.section for review in reviews] if reviews is not None else sections("\n".join(source_lines))
    return [PlacedSection(section, line_places, line_numbers(source_lines, first_line, end_line), review)
            for section, (first_line, end_line), review in zip(
                found_sections, line_ranges(found_sections, len(source_lines)), reviews or [None] * len(found_sections))]


def section_at(placed: list[PlacedSection], offset: int) -> PlacedSection | None:
    """The section that holds the character before `offset`."""
    return next((section for section in reversed(placed) if section.first < offset or section.section.is_top), None)


def has_words(source: str, ranges: list[tuple[int, int]], first: int, end: int) -> bool:
    return any(source[max(first, range_first):min(end, range_end)].strip() for range_first, range_end in ranges
               if range_first < end and first < range_end)


@dataclass(frozen=True)
class Carrying:
    """An edit of a file: its text before with the reviews of its sections, and its text after."""
    old_source: str
    new_source: str
    edit: Edit
    old_sections: list[PlacedSection]
    new_sections: list[PlacedSection]

    def counterpart(self, new_section: PlacedSection) -> PlacedSection | None:
        """The old section whose heading the new one has."""
        if new_section.section.is_top:
            return next((section for section in self.old_sections if section.section.is_top), None)
        old_ranges = self.edit.old_ranges(new_section.first, new_section.first + 1)
        return next((section for section in self.old_sections if not section.section.is_top
                     and old_ranges and section.first == old_ranges[0][0]), None)

    def sources(self, new_element: PlacedElement) -> list[PlacedElement]:
        """The old elements whose words the new one has."""
        old_ranges = self.edit.old_ranges(new_element.first, new_element.end)
        return [old_element for section in self.old_sections for old_element in section.elements
                if has_words(self.old_source, old_ranges, old_element.first, old_element.end)]

    def is_touched(self, new_element: PlacedElement) -> bool:
        """Whether the element has words of the inserted text."""
        inserted_range = (self.edit.start, self.edit.start + self.edit.n_of_inserted)
        return has_words(self.new_source, [inserted_range], new_element.first, new_element.end)

    def carried_removals(self, new_section: PlacedSection) -> list[tuple[int, Element]]:
        """The approved elements that the file had lost before the edit and that now belong to `new_section`."""
        return [(self.edit.new_offset(offset), element) for section in self.old_sections for offset, element in section.removed_elements
                if section_at(self.new_sections, self.edit.new_offset(offset)) is new_section
                and not self.goes_with_cut(section, offset)]

    def goes_with_cut(self, old_section: PlacedSection, removal_offset: int) -> bool:
        """Whether an element that a section had lost goes with the cut: the cut holds the heading and the text above it."""
        return (not old_section.section.is_top and self.edit.is_removed(old_section.first)
                and self.edit.start < removal_offset <= self.edit.start + self.edit.n_of_removed)


class Versions:
    """The approved versions for the new elements of one section, each used once."""

    def __init__(self) -> None:
        self.placed_versions: list[tuple[int, Version]] = []
        self.used_elements: list[Element] = []

    def add(self, new_element: PlacedElement, is_approved: bool, approved_elements: list[Element | None]) -> None:
        """Give the new element itself as its approved version when it is approved, otherwise the first of these left."""
        approved_element = new_element.element if is_approved else next(
            (element for element in approved_elements if element and not any(element is used for used in self.used_elements)), None)
        self.placed_versions.append((new_element.first, (new_element.element, approved_element)))
        self.used_elements += [approved_element] if approved_element else []

    def add_removed(self, removed_elements: list[tuple[int, Element]]) -> None:
        """Keep approved elements that the section lost, each at an offset."""
        self.placed_versions += [(offset, (None, element)) for offset, element in removed_elements]

    def texts(self, new_section: PlacedSection, is_first_review: bool, is_approved: bool) -> dict:
        """The approved texts of the section. `is_approved` counts for one without elements, its heading alone."""
        if not new_section.elements and not self.placed_versions:
            return {"approved": new_section.section.text, "partly": None} if is_approved else dict(NO_TEXTS)
        versions = [version for _, version in sorted(self.placed_versions, key=lambda placed_version: placed_version[0])]
        return texts_with(new_section.section, versions, is_first_review)


def are_approved(old_elements: list[PlacedElement]) -> bool:
    return all(old_element.comparison.status == "approved" for old_element in old_elements)


def after_disable(old_source: str, new_source: str, start: int, reviews: list[SectionReview], part: dict) -> tuple[dict[str, dict], dict]:
    """The approved texts of each section once `part` is cut out at the offset `start`, and the `approvals` of the part."""
    edit = Edit(start, len(old_source) - len(new_source), 0)
    carrying = Carrying(old_source, new_source, edit, placed_sections(old_source, reviews), placed_sections(new_source))
    cut_range = [(start, start + edit.n_of_removed)]
    texts_before = {section.section.key: section.review.texts for section in carrying.old_sections}
    texts_by_key, texts_after = {}, {}
    for new_section in carrying.new_sections:
        old_section = carrying.counterpart(new_section)
        if old_section and old_section.section.text == new_section.section.text:
            texts_by_key[new_section.section.key] = texts_before.pop(old_section.section.key)
            continue
        versions = Versions()
        for new_element in new_section.elements:
            sources = carrying.sources(new_element)
            versions.add(new_element, bool(sources) and are_approved(sources), [
                without_part(source.comparison.approved, part) if has_words(old_source, cut_range, source.first, source.end)
                else source.comparison.approved for source in sources])
        versions.add_removed(carrying.carried_removals(new_section))
        texts_after[new_section.section.key] = versions.texts(
            new_section, old_section is None or old_section.review.is_first_review,
            old_section is not None and old_section.review.status == "approved")
    return {**texts_by_key, **texts_after}, {
        "texts_before": texts_before, "texts_after": texts_after, **approvals_of_cut(carrying, cut_range)}


def without_part(version: Element | None, part: dict) -> Element | None:
    """The approved version of an element without the words of the part, or as it was when it lacks them."""
    if version is None:
        return None
    text = disabled.without_part(version.text, part)
    if not text.strip() or text == version.text:
        return version
    return elements.element_from(text, version.kind, version.depth, version.margin_columns)


def approvals_of_cut(carrying: Carrying, cut_range: list[tuple[int, int]]) -> dict:
    """The approvals of the elements that an edit cuts out, whole or in part."""
    edit, [(cut_start, cut_end)] = carrying.edit, cut_range
    first_section = section_at(carrying.old_sections, cut_start)
    cut_elements = [old_element for section in carrying.old_sections for old_element in section.elements
                    if has_words(carrying.old_source, cut_range, old_element.first, old_element.end)]
    split_at_start = [old_element for old_element in cut_elements if carrying.old_source[old_element.first:cut_start].strip()]
    split_at_end = [old_element for old_element in cut_elements if carrying.old_source[cut_end:old_element.end].strip()]

    def cut_texts(section: PlacedSection) -> dict:
        versions = Versions()
        for old_element in section.elements:
            if old_element in cut_elements and old_element not in split_at_start and old_element not in split_at_end:
                versions.add(old_element, False, [old_element.comparison.approved])
        versions.add_removed([(offset, element) for offset, element in section.removed_elements
                              if carrying.goes_with_cut(section, offset)])
        return {**versions.texts(section, section.review.is_first_review, section.review.status == "approved"),
                "is_first_review": section.review.is_first_review}

    sections_in_part = [section for section in carrying.old_sections if section is not first_section and edit.is_removed(section.first)]
    return {"sections": [cut_texts(first_section) if first_section else None, *map(cut_texts, sections_in_part)],
            # Without a split element, the text around the part may still grow into one before the part returns.
            "is_start_approved": are_approved(split_at_start or cut_elements),
            "is_end_approved": are_approved(split_at_end or cut_elements)}


def after_enable(old_source: str, new_source: str, start: int, reviews: list[SectionReview], part: dict,
                 is_same_place: bool) -> dict[str, dict]:
    """The approved texts of each section once `part` is back at the offset `start`. `is_same_place` is no when the user chose
    a new place for it."""
    edit = Edit(start, 0, len(new_source) - len(old_source))
    carrying = Carrying(old_source, new_source, edit, placed_sections(old_source, reviews), placed_sections(new_source))
    first_section = section_at(carrying.new_sections, start)
    sections_in_part = [section for section in carrying.new_sections if section is not first_section and edit.is_inserted(section.first)]
    approvals = part.get("approvals")
    is_as_cut = approvals is not None and is_same_place and is_unchanged_since(approvals, carrying.old_sections)
    texts_to_restore = approvals["texts_before"] if is_as_cut else {}
    part_texts_by_key = {section.section.key: texts for section, texts in zip([first_section, *sections_in_part], approvals["sections"])
                         if section} if approvals else {}
    texts_by_key = {}
    for new_section in carrying.new_sections:
        old_section = carrying.counterpart(new_section)
        old_texts = old_section.review.texts if old_section else dict(NO_TEXTS)
        key = new_section.section.key
        if old_section and old_section.section.text == new_section.section.text:
            texts_by_key[key] = old_texts
            continue
        if key in texts_to_restore:
            texts_by_key[key] = texts_to_restore[key]
            continue
        is_old_approved = old_section is not None and old_section.review.status == "approved"
        if approvals is None and not is_old_approved and holds_part(old_texts, part):
            texts_by_key[key] = old_texts
            continue
        texts_by_key[key] = enabled_texts(carrying, new_section, old_section, part_texts_by_key.get(key), approvals or {
            "is_start_approved": is_old_approved, "is_end_approved": is_old_approved}, approvals is None and is_old_approved)
    return texts_by_key


def is_unchanged_since(approvals: dict, current_sections: list[PlacedSection]) -> bool:
    """Whether the sections that the cut changed still have the approved texts that the cut left."""
    current_texts_by_key = {section.section.key: section.review.texts for section in current_sections}
    return all(current_texts_by_key.get(key, NO_TEXTS) == approvals["texts_after"].get(key, NO_TEXTS)
               for key in {**approvals["texts_before"], **approvals["texts_after"]})


def holds_part(texts: dict, part: dict) -> bool:
    approved_text = text_of(texts)
    return approved_text is not None and disabled.without_part(approved_text, part) != approved_text


def enabled_texts(carrying: Carrying, new_section: PlacedSection, old_section: PlacedSection | None, part_texts: dict | None,
                  approvals: dict, is_part_approved: bool) -> dict:
    """The approved texts of a section that got back a part, or a piece of one. `part_texts` are the ones the part kept for it,
    and `is_part_approved` says that all its elements are approved without them."""
    edit, versions, inserted_elements = carrying.edit, Versions(), []
    for new_element in new_section.elements:
        sources = carrying.sources(new_element)
        if not sources:
            inserted_elements.append(new_element)
            continue
        is_new_text_approved = True
        if carrying.is_touched(new_element):
            is_new_text_approved = ((new_element.first >= edit.start or approvals["is_start_approved"])
                                    and (new_element.end <= edit.start + edit.n_of_inserted or approvals["is_end_approved"]))
        versions.add(new_element, is_new_text_approved and are_approved(sources), [source.comparison.approved for source in sources])
    part_text = text_of(part_texts) or ""
    part_elements = elements.read_approved(part_text, not HEADING.match(part_text.partition("\n")[0])).elements if part_text else ()
    inserted_element_by_position, offset = iter(inserted_elements), edit.start
    for comparison in elements.compare_elements(tuple(inserted.element for inserted in inserted_elements), part_elements):
        if comparison.current is None:
            versions.add_removed([(offset, comparison.approved)])
            continue
        inserted_element = next(inserted_element_by_position)
        versions.add(inserted_element, is_part_approved or comparison.status == "approved", [comparison.approved])
        offset = inserted_element.end
    versions.add_removed(carrying.carried_removals(new_section))
    if old_section:
        return versions.texts(new_section, old_section.review.is_first_review, old_section.review.status == "approved")
    return versions.texts(new_section, part_texts is None or part_texts["is_first_review"],
                          part_texts is not None and part_texts["approved"] is not None)
