"""The tree of an open file under review: the state of each ring, the stops of the keys and the texts an approval sends. node runs
the functions of `context_tree.js`. Run with `python3 -m unittest`."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "context_tree.js"


def element(element_id: str, status: str, depth: int = 0) -> dict[str, object]:
    return {"id": element_id, "status": status, "depth": depth}


def section(key: str, parent: str | None, elements: list[dict[str, object]], status: str = "new", has_own_text: bool = True) -> dict[str, object]:
    return {"key": key, "parent": parent, "elements": elements, "status": status, "hasOwnText": has_own_text, "text": f"text of {key}"}


# An approved introduction, a list approved in part, a heading over two sections, and a heading with nothing under it.
SECTIONS = [
    section("Shop", None, [element("intro", "approved")], "approved"),
    section("Steps", "Shop", [element("pick", "approved"), element("standard", "changed", 1), element("express", "approved", 1), element("pay", "new"), element("card", "new", 1)], "changed"),
    section("Rules", "Shop", [], "new", has_own_text=False),
    section("Refunds", "Rules", [element("days", "new"), element("label", "new")]),
    section("Notes", "Rules", []),
]


@unittest.skipUnless(shutil.which("node"), "node runs the script")
class ContextTree(unittest.TestCase):
    def value_of(self, expression: str) -> object:
        script = f"""const {{ReviewTree}} = await import({json.dumps(SCRIPT.as_uri())});
            const tree = new ReviewTree({json.dumps(SECTIONS)}), nodeAt = (key, id) => tree.nodeAt(key, id), nameOf = node => node && [node.key, node.id].filter(Boolean).join("/");
            console.log(JSON.stringify({expression} ?? null));"""
        node_run = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=False)
        self.assertEqual(node_run.returncode, 0, node_run.stderr)
        return json.loads(node_run.stdout)

    def test_a_ring_shows_the_state_of_all_the_text_under_it(self) -> None:
        self.assertEqual(self.value_of("Object.fromEntries(tree.nodes.map(node => [nameOf(node), node.state]))"), {
            "Shop": "partly", "Shop/intro": "approved",
            "Steps": "partly", "Steps/pick": "partly", "Steps/standard": "waiting", "Steps/express": "approved", "Steps/pay": "waiting", "Steps/card": "waiting",
            "Rules": "waiting", "Refunds": "waiting", "Refunds/days": "waiting", "Refunds/label": "waiting", "Notes": "waiting",
        })

    def test_the_keys_stop_at_the_highest_text_that_waits_whole(self) -> None:
        self.assertEqual(self.value_of("tree.stopsAround(null).map(nameOf)"), ["Steps/standard", "Steps/pay", "Rules"])
        self.assertEqual(self.value_of("""[tree.nextStop(null, 1), tree.nextStop(nodeAt("Steps", "standard"), 1), tree.nextStop(nodeAt("Rules"), 1),
            tree.nextStop(nodeAt("Steps", "pay"), -1), tree.nextStop(nodeAt("Steps", "standard"), -1)].map(nameOf)"""),
            ["Steps/standard", "Steps/pay", "Steps/standard", "Steps/standard", None])

    def test_the_keys_go_on_inside_the_text_the_user_entered(self) -> None:
        self.assertEqual(self.value_of("""[tree.nextStop(nodeAt("Refunds", "days"), 1), tree.nextStop(nodeAt("Refunds", "label"), 1)].map(nameOf)"""),
                         ["Refunds/label", "Notes"])

    def test_the_arrows_go_in_out_and_along(self) -> None:
        self.assertEqual(self.value_of("""[["Steps", "", "ArrowRight"], ["Steps", "standard", "ArrowLeft"], ["Steps", "standard", "ArrowDown"], ["Steps", "express", "ArrowDown"],
            ["Steps", "pay", "ArrowUp"], ["Shop", "", "ArrowLeft"]].map(([key, id, arrowKey]) => nameOf(tree.neighbourOf(nodeAt(key, id), arrowKey)))"""),
            ["Steps/pick", "Steps/pick", "Steps/express", None, "Steps/pick", None])

    def test_an_approval_sends_only_the_text_that_waits(self) -> None:
        self.assertEqual(self.value_of("""tree.textsOf([nodeAt("Shop")], true)"""), {
            "Steps": {"text": "text of Steps", "elements": None}, "Refunds": {"text": "text of Refunds", "elements": None},
            "Notes": {"text": "text of Notes", "elements": None}})
        self.assertEqual(self.value_of("""tree.textsOf([nodeAt("Steps", "pick")], true)"""), {"Steps": {"text": "text of Steps", "elements": ["standard"]}})

    def test_taking_an_approval_back_sends_all_the_text_under_the_ring(self) -> None:
        self.assertEqual(self.value_of("""tree.textsOf([nodeAt("Steps", "pick")], false)"""), {
            "Steps": {"text": "text of Steps", "elements": ["pick", "standard", "express"]}})


if __name__ == "__main__":
    unittest.main()
