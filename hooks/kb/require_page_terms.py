#!/usr/bin/env python3
"""Send back a self-improvement page that lacks its terms, so each one links to the user's note on it.

`PostToolUse` on `Edit|Write|Bash`: with a KB connected, a page under `self-improvement/` (or `domain-expansion/`,
the skill's former name) in `.kulmine/pages/` or `.kulmine/local/` must hold the `<script type="application/json" id="kulmine-terms">` block
and load `/terms.js`, which links every term to the user's note, or to the note the agent proposes. A missing piece is
sent back to the agent, and so is a proposed note with math between `\\(…\\)` or `\\[…\\]` instead of Obsidian's `$…$`
and `$$…$$`. Silent with no KB connected.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import kb  # noqa: E402
import page_data  # noqa: E402
from written_pages import with_page_writes  # noqa: E402

PAGE_FOLDERS = {folder.parts for folder in page_data.FOLDER_BY_PREFIX.values()}
PAGE_TYPES = {"self-improvement", "domain-expansion"}
TERMS_BLOCK = 'id="kulmine-terms"'
TERMS_SCRIPT = '<script src="/terms.js"></script>'
REASON = ("kulmine: {ids} {name} has no {missing}. List the page's technical terms from the simplest to the most advanced "
          'in `<script type="application/json" id="kulmine-terms">`, each `{{"name", "aliases", "folder", "note"}}`: '
          "`note` is the markdown note you propose, `folder` the KB folder it belongs in. End the body with "
          f"`{TERMS_SCRIPT}`.")


def is_self_improvement_page(path: Path) -> bool:
    parts = path.parts
    return path.suffix == ".html" and any(parts[index:index + 2] in PAGE_FOLDERS and parts[index + 2] in PAGE_TYPES
                                          for index in range(len(parts) - 2))


def reason_to_send_back(page: Path) -> str:
    """The message on the pieces the page lacks; "" for a complete page."""
    if not is_self_improvement_page(page) or kb.connected() is None:
        return ""
    try:
        html = page.read_text(encoding="utf-8")
    except OSError:
        return ""
    missing_pieces = [(rule_id, label) for rule_id, label, marker in [
        ("KB020", "`kulmine-terms` block", TERMS_BLOCK), ("KB021", f"`{TERMS_SCRIPT}`", TERMS_SCRIPT)] if marker not in html]
    if missing_pieces:
        rule_ids, labels = zip(*missing_pieces)
        return REASON.format(ids=", ".join(rule_ids), name=page.name, missing=" and no ".join(labels))
    names_with_page_math = terms_with_page_math(html)
    return MATH_REASON.format(name=page.name, terms=", ".join(names_with_page_math)) if names_with_page_math else ""


def main() -> None:
    try:
        events = with_page_writes(json.load(sys.stdin))
    except (OSError, ValueError):
        return
    pages = [Path(str((event.get("tool_input") or {}).get("file_path") or "")) for event in events]
    reasons = [reason for page in pages if (reason := reason_to_send_back(page))]
    if reasons:
        print(json.dumps({"decision": "block", "reason": "\n".join(reasons)}))


TERMS_JSON = re.compile(r'<script[^>]*id="kulmine-terms"[^>]*>(.*?)</script>', re.S)
# A page's own math delimiters, which Obsidian shows as plain text in a note.
PAGE_MATH = re.compile(r"\\[(\[]")
MATH_REASON = ("kulmine: KB022 In {name}, the `note` of {terms} writes math between `\\(…\\)` or `\\[…\\]`, which Obsidian "
               "leaves as text. Write it as `$…$` inline and `$$…$$` on lines of their own.")


def terms_with_page_math(html: str) -> list[str]:
    """The terms whose proposed note writes math the way a page does instead of the way Obsidian reads it."""
    block = TERMS_JSON.search(html)
    try:
        terms = json.loads(block[1]) if block else []
    except ValueError:
        return []
    return [str(term.get("name")) for term in terms
            if isinstance(term, dict) and PAGE_MATH.search(str(term.get("note") or ""))]


if __name__ == "__main__":
    main()
