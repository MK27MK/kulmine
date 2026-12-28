#!/usr/bin/env python3
"""The elements of a section and their comparison with its approved text. Run with
`python3 -I -m unittest discover -p 'test_*.py'`."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import elements  # noqa: E402

GUIDE = """## Shipping

Free above 50 euros,
in every country.

- Standard takes five days.
  Weekends do not count.
  - Italy takes three.
  - France takes four.

  Both by train.
- Express takes one day.

---

| Method | Price |
|---|---:|
| Standard | 5 euros |
| Express | 9 euros |

> A coupon never lowers the cost.

```sh
# not a heading
- not an item
```

<details>

Hidden words.
</details>

1. Pack.
2. Send.
"""


def outline(text: str, is_top_of_file: bool = False) -> list[tuple[str, int, str]]:
    return [(element.kind, element.depth, element.name) for element in elements.read_approved(text, is_top_of_file).elements]


def statuses(text: str, approved_text: str, is_top_of_file: bool = False) -> list[tuple[str, str]]:
    return [((comparison.current or comparison.approved).name, comparison.status)
            for comparison in elements.compare(text, approved_text, is_top_of_file)]


class Reading(unittest.TestCase):
    def test_every_kind_of_element(self) -> None:
        self.assertEqual(outline(GUIDE), [
            ("paragraph", 0, "Free above 50 euros, in every country."),
            ("item", 0, "Standard takes five days. Weekends do not count."),
            ("item", 1, "Italy takes three."), ("item", 1, "France takes four."), ("paragraph", 1, "Both by train."),
            ("item", 0, "Express takes one day."),
            ("row", 0, "Method, Price"), ("row", 0, "Standard, 5 euros"), ("row", 0, "Express, 9 euros"),
            ("quote", 0, "A coupon never lowers the cost."), ("code", 0, "# not a heading"), ("html", 0, "Hidden words."),
            ("item", 0, "Pack."), ("item", 0, "Send.")])

    def test_the_elements_hold_every_line_with_words_once(self) -> None:
        guide_elements = elements.read_approved(GUIDE, False).elements
        numbers = [number for element in guide_elements for number in range(element.first, element.last + 1)]
        self.assertEqual(len(numbers), len(set(numbers)))
        self.assertEqual([number for number, line in enumerate(GUIDE.split("\n")) if line.strip() and number not in numbers], [0])

    def test_an_html_block_ends_at_its_own_closing_tag(self) -> None:
        for example in ("```html\n</details>\n```", "- Pack.\n\n    ```html\n    </details>\n    ```", "Write `</details>` last."):
            text = f"\n<details>\n\n{example}\n\nHidden words.\n\n</details>\n\nShown words."
            self.assertEqual([(element.kind, element.last) for element in elements.read_approved(text, False).elements],
                             [("html", text.count("\n") - 2), ("paragraph", text.count("\n"))], example)

    def test_tags_that_show_nothing_belong_to_the_element_beside_them(self) -> None:
        text = '\n<div align="center">\n\nCeramics by post.\n\n</div>\n\nOpen every day.'
        self.assertEqual([(element.name, element.first, element.last) for element in elements.read_approved(text, False).elements],
                         [("Ceramics by post.", 1, 5), ("Open every day.", 7, 7)])
        self.assertEqual(statuses(text.replace("center", "right"), text), [("Ceramics by post.", "changed"), ("Open every day.", "approved")])

    def test_html_is_named_by_the_words_it_shows(self) -> None:
        for text, name in (('<p align="center">\n  <img src="shelf.png"\n       alt="A wide shelf">\n</p>', "A wide shelf"),
                           ("H<sub>2</sub>O and <kbd>Ctrl</kbd> + <kbd>K</kbd> &amp; more", "H2O and Ctrl + K & more"),
                           ("Run kulmine blame <name> now", "Run kulmine blame <name> now"),
                           ("Write `<details>` first", "Write <details> first"),
                           ("[![Build](badge.png)](https://example.com) of today", "Build of today"),
                           ("<table><tr><td>Post</td><td>5 euros</td></tr></table>", "Post 5 euros")):
            self.assertEqual([element.name for element in elements.read_approved(f"\n{text}", False).elements], [name])

    def test_the_front_matter_is_read_property_by_property(self) -> None:
        self.assertEqual(outline("---\nname: release\npaths:\n  - src/**\n---\n\nRun the tests.", True), [
            ("property", 0, "name: release"), ("property", 0, "paths: src/**"), ("paragraph", 0, "Run the tests.")])
        self.assertEqual([kind for kind, _, _ in outline("## Notes\n\n---\nname: release\n---")], ["paragraph"])

    def test_a_long_name_ends_between_two_words(self) -> None:
        [(_, _, name)] = outline("## Notes\n\n" + "Every parcel leaves on the day of its order. " * 3)
        self.assertEqual(name, "Every parcel leaves on the day of its order. Every parcel…")


class Comparing(unittest.TestCase):
    def test_an_item_inserted_removed_and_reworded(self) -> None:
        approved = "## Rules\n\n- Run the tests.\n- Never push to main.\n- Write commits in English."
        current = "## Rules\n\n- Lint first.\n- Run the tests.\n- Write commits in plain English."
        self.assertEqual(statuses(current, approved), [
            ("Lint first.", "new"), ("Run the tests.", "approved"), ("Never push to main.", "removed"),
            ("Write commits in plain English.", "changed")])

    def test_a_moved_item_is_new_at_its_new_place_alone(self) -> None:
        self.assertEqual(statuses("## Rules\n\n- Two.\n- Three.\n- One.", "## Rules\n\n- One.\n- Two.\n- Three."), [
            ("One.", "removed"), ("Two.", "approved"), ("Three.", "approved"), ("One.", "new")])

    def test_a_renumbered_list_stays_approved(self) -> None:
        self.assertEqual(statuses("## Steps\n\n1. Lint.\n2. Pack.\n3. Send.", "## Steps\n\n1. Pack.\n2. Send."), [
            ("Lint.", "new"), ("Pack.", "approved"), ("Send.", "approved")])

    def test_a_padded_table_changes_row_by_row(self) -> None:
        approved = "## Costs\n\n| Method | Price |\n|---|---|\n| Standard | 5 |\n| Express | 9 |\n| Pickup | 0 |"
        current = ("## Costs\n\n| Method      | Price |\n|-------------|-------|\n| Standard    | 6     |\n| Express     | 9     |\n"
                   "| Same day    | 20    |")
        self.assertEqual(statuses(current, approved), [
            ("Method, Price", "approved"), ("Standard, 6", "changed"), ("Express, 9", "approved"), ("Pickup, 0", "removed"),
            ("Same day, 20", "new")])

    def test_a_nested_item_that_changes_level_is_changed(self) -> None:
        self.assertEqual(statuses("## Rules\n\n- One.\n- Two.", "## Rules\n\n- One.\n  - Two."), [("One.", "approved"), ("Two.", "changed")])

    def test_equal_elements_have_different_ids(self) -> None:
        comparisons = elements.compare("## Notes\n\nSame.\n\nOther.\n\nSame.", "", False)
        self.assertEqual(len({comparison.id for comparison in comparisons}), 3)


class Storing(unittest.TestCase):
    def test_some_elements_read_back_as_they_were(self) -> None:
        guide_elements = elements.read_approved(GUIDE, False).elements
        for kept_elements in ([guide_elements[2]], [guide_elements[7]], list(guide_elements[1:5]), list(guide_elements[::2]),
                              list(guide_elements[1::3])):
            with self.subTest(names=[element.name for element in kept_elements]):
                stored_text = elements.write_approved("## Shipping", kept_elements)
                approved_text = elements.read_approved(stored_text, False)
                self.assertEqual([element.key for element in approved_text.elements], [element.key for element in kept_elements])
                self.assertNotIn("<!-- approved", approved_text.text)
                for element in approved_text.elements:
                    self.assertEqual("\n".join(approved_text.text.split("\n")[element.first:element.last + 1]), element.text)

    def test_a_text_that_reads_the_same_as_markdown_stays_plain(self) -> None:
        guide_elements = elements.read_approved(GUIDE, False).elements
        self.assertEqual(elements.write_approved("## Shipping", [guide_elements[0], guide_elements[9]]),
                         "## Shipping\n\nFree above 50 euros,\nin every country.\n\n> A coupon never lowers the cost.")


if __name__ == "__main__":
    unittest.main()
