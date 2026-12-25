"""The LaTeX snippets of the note editor: the ones the user wrote for Obsidian's Latex Suite plugin, or their own file
`.kulmine/latex-snippets.js` in the knowledge base (KB) once they edit them in kulmine.

The file is a JavaScript module in the plugin's format: `export default` with the list of snippets, `export const
variables` with the shorthands their triggers use. The editor (`latex_snippets.js`) runs it. Standard library only,
Python 3.9 or later.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from kb_ids import write_text

HERE = Path(__file__).resolve().parent
OWN_FILE = Path(".kulmine") / "latex-snippets.js"
PLUGIN_FILE = Path(".obsidian") / "plugins" / "obsidian-latex-suite" / "data.json"
DEFAULT_FILE = HERE / "latex_default_snippets.js"
EXPORT_DEFAULT = re.compile(r"\A\s*export\s+default\s+")


def of_kb(kb: Path) -> dict[str, str]:
    """The module's `source` and its `origin`: `kulmine`, `obsidian` or `default`."""
    own_file = kb / OWN_FILE
    if own_file.is_file():
        return {"source": own_file.read_text(encoding="utf-8"), "origin": "kulmine"}
    try:
        plugin_settings = json.loads((kb / PLUGIN_FILE).read_text(encoding="utf-8"))
        snippets, variables = plugin_settings["snippets"], plugin_settings.get("snippetVariables") or ""
    except (OSError, ValueError, KeyError, TypeError):
        return {"source": DEFAULT_FILE.read_text(encoding="utf-8"), "origin": "default"}
    return {"source": f"{as_default_export(snippets)}\n{as_variables(variables)}", "origin": "obsidian"}


def as_default_export(snippets: str) -> str:
    """The plugin also accepts the bare list."""
    return snippets if EXPORT_DEFAULT.match(snippets) else f"export default {snippets}"


def as_variables(variables: str) -> str:
    bare_variables = EXPORT_DEFAULT.sub("", variables).strip()
    return f"\nexport const variables = {bare_variables}\n" if bare_variables else ""


def save(kb: Path, source: str) -> None:
    write_text(kb / OWN_FILE, source)
