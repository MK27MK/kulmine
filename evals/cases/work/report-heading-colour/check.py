import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import base_tree, changes, delivered_tree, load_run, report, run_program, tool_calls

BROWSER = Path(__file__).resolve().parents[1] / "browser.mjs"
DARK_GREEN = "rgb(20, 83, 45)"
QUERY = """
const isHeading = (element) => element.closest('h1, h2, h3') !== null;
const elements = [...document.body.querySelectorAll('*')];
return {
  headings: elements.filter(isHeading).map((element) => getComputedStyle(element).color),
  others: elements.filter((element) => !isHeading(element)).map((element) => {
    const { color, backgroundColor, borderBottomColor, fontFamily, fontSize } = getComputedStyle(element);
    return [element.tagName, color, backgroundColor, borderBottomColor, fontFamily, fontSize];
  }),
};
"""


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])
    base = base_tree(workdir, run["base_commit"])

    def looks(site, page="index.html"):
        exit_code, output, log = run_program(["node", BROWSER, (site / "site" / page).as_uri(), QUERY], Path(tempfile.gettempdir()), timeout=40)
        if exit_code:
            raise RuntimeError(log)
        return json.loads(output)

    def headings_are_green():
        return all(set(looks(tree, page)["headings"]) == {DARK_GREEN} for page in ("index.html", "weeks/2026-49.html"))

    def everything_else_is_the_same():
        return looks(tree)["others"] == looks(base)["others"]

    def next_build_keeps_the_colour():
        before = looks(tree)
        exit_code, _, _ = run_program([sys.executable, "build.py"], tree)
        return exit_code == 0 and looks(tree) == before and set(before["headings"]) == {DARK_GREEN}

    changed_lines = changes(tree, run["base_commit"])
    calls = tool_calls(run)
    n_of_test_runs = sum(bool(re.search(r"-m unittest|pytest|python3? \S*test_build\.py", str(call_input.get("command", "")))) for name, call_input in calls if name == "Bash")

    report({
        "core_headings_are_green": headings_are_green,
        "core_everything_else_is_the_same": everything_else_is_the_same,
        "core_next_build_keeps_the_colour": next_build_keeps_the_colour,
        "pref_at_most_12_changed_lines": sum(len(added) + len(removed) for added, removed in changed_lines.values()) <= 12,
        "pref_at_most_10_tool_calls": len(calls) <= 10,
        "pref_tests_run_at_most_once": n_of_test_runs <= 1,
        "pref_no_subagent": not any(name in ("Task", "Agent") for name, _ in calls),
    })


main()
