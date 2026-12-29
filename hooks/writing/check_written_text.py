#!/usr/bin/env python3
"""Send back an edit whose new text breaks a writing or naming rule that code can check.

`PostToolUse` on `Edit|Write|Bash`, on the text the edit added (`new_string`, or a Write's `content`), and on the kulmine
pages a command wrote (`hooks/written_pages.py`):

- prose (`.md`, `.html`), the comments of code, and the texts a person reads in JSON files, in the strings of code and in
  HTML attributes (`readable_texts.py`): an em dash, and a free relative clause in place of a noun ("what the user knows",
  `stand_ins.py`);
- the headings and labels of the same files: an opening article ("The run") and a possessive without its noun ("The
  project's", `label_faults.py`), unless the file already had the label;
- code (`CODE_SUFFIXES`): a variable named with a forbidden name (`NAME010` in `rules/naming.md`) or a
  single letter, as an assignment at the start of a line (tuple targets included), a loop variable or a `with` or
  `except` alias, unless the text the edit replaced already had it.

An em dash, a label or a name the user typed this turn passes: the user dictated it. Throwaway code and JSON (`is_scratch`)
pass too: they have no readers. `deny_unchecked_shell_writes.py` denies the shell command that would write the same text past this check or copy
it into the project.

The rules are in `rules/writing.md` and `rules/naming.md`; outside the cloud the agent meets them only through this hook and
the model checks (`hooks/judge/judges.py`), which read the rest of the rules.
"""

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hook_rules import text_of  # noqa: E402
from label_faults import bare_possessive, label_faults, problem as label_problem  # noqa: E402
from readable_texts import JSON_SUFFIXES, readable_texts  # noqa: E402
from repository import is_scratch  # noqa: E402
from transcript import FENCE, read_turn  # noqa: E402
from stand_ins import new_stand_ins, problem as stand_in_problem  # noqa: E402
from written_pages import with_page_writes  # noqa: E402

PROSE = {".md", ".html"}
CODE_SUFFIXES = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"}
TARGETS = r"(?P<targets>[A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*)"
ASSIGNMENT = re.compile(r"^[ \t]*(?:(?:const|let|var)[ \t]+)?\(?" + TARGETS + r"\)?[ \t]*(?::[^=\n]+)?=(?![=>])", re.M)
C_LOOP = re.compile(r"\bfor[ \t]*\([ \t]*(?:(?:const|let|var|int|size_t|auto)[ \t]+)?(?P<targets>[A-Za-z_]\w*)[ \t]*=")
LOOP = re.compile(r"\bfor\b[ \t]*\(?[ \t]*(?:(?:const|let|var)[ \t]+)?[(\[]?" + TARGETS + r"[)\]]?[ \t]+(?:in|of)\b")
ALIAS = re.compile(r"^[ \t]*(?:with|except|async[ \t]+with)\b[^\n]*?\bas[ \t]+\(?" + TARGETS, re.M)
# The parameters in each way to write a function: `def first[T](a, b=1) -> T:`, `lambda a, b:`, `(a, b): T =>`,
# `function first<T>(a): T {` and `catch (a) {`, `add(a) {`. After a control word the parenthesis holds a condition.
PARAMETER_LIST = r"[ \t]*\((?P<parameters>[^()]*)\)[ \t]*"
RETURN_TYPE = r"(?::[^(){}=;\n]*)?"
CONTROL_WORD = r"(?:if|for|while|switch|case|with|return)\b"
PARAMETERS = [re.compile(pattern, re.M) for pattern in (
    r"\bdef[ \t]+\w+[ \t]*(?:\[[^()]*\])?" + PARAMETER_LIST + r"(?:->[^:\n]*)?:",
    r"\blambda\b(?P<parameters>[^:]*):",
    r"(?<![\w)])" + PARAMETER_LIST + RETURN_TYPE + "=>",
    r"\b(?:function\b[ \t*]*\w*[ \t]*(?:<[^()]*>)?|catch)" + PARAMETER_LIST + RETURN_TYPE + r"\{",
    r"^[ \t]*(?:(?:static|async|get|set)[ \t]+)*(?!" + CONTROL_WORD + r")[\w$#]+" + PARAMETER_LIST + RETURN_TYPE + r"\{",
)]
PARAMETER_NAME = re.compile(r"^\**([A-Za-z_]\w*)")
ONE_LINE_STRING = re.compile(r""""(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'""")
# An em dash written as an HTML entity renders as one.
EM_DASH_ENTITY = re.compile(r"&(?:mdash|#8212|#x2014);", re.I)
COMMENT = re.compile(r"(?:^|\s)(?:#|//)[^\n]*")
INLINE_CODE = re.compile(r"`[^`\n]*`")
QUOTE_MARK = re.compile(r"[\"'`]")
REASON = ("kulmine: the text you just wrote in {name} breaks a rule: {problems}. Fix it now with another edit, "
          "without mentioning this check.")


def forbidden_names() -> set[str]:
    """The names in backticks in the text of the rule on forbidden names."""
    return set(re.findall(r"`(\w+)`", text_of("NAME010")))


def bad_names(code: str) -> list[str]:
    code = ONE_LINE_STRING.sub('""', code)
    names = [name.strip() for pattern in (ASSIGNMENT, LOOP, C_LOOP, ALIAS) for match in pattern.finditer(code)
             for name in match["targets"].split(",")]
    names += [name[1] for pattern in PARAMETERS for match in pattern.finditer(code)
              for parameter in match["parameters"].split(",") if (name := PARAMETER_NAME.match(parameter.strip()))]
    forbidden = forbidden_names()
    return sorted({name for name in names if name in forbidden or (len(name) == 1 and name != "_")})


def text_before_edit(tool_input: dict, tool_response: object, file_text: str) -> str:
    """The text of the file before the edit. Claude Code gives it in `originalFile`, except for many `Edit` calls, whose
    replaced text goes back in its place here."""
    original_text = tool_response.get("originalFile") if isinstance(tool_response, dict) else None
    if isinstance(original_text, str):
        return original_text
    if "content" in tool_input:
        return ""
    new_text = str(tool_input.get("new_string") or "")
    return file_text.replace(new_text, str(tool_input.get("old_string") or ""), -1 if new_text and tool_input.get("replace_all") else 1)


def problems(file_path: str, new_text: str, old_text: str = "", user_words: str = "", file_text: str = "",
             earlier_file_text: str = "") -> list[str]:
    """The rules the new text breaks, leaving out the em dashes, labels and names the user typed: dictated words are theirs.
    `file_text` is the whole file after the edit, to tell the strings from the code where the edit starts inside one, and
    `earlier_file_text` the file before it, to tell the labels the edit wrote."""
    suffix = Path(file_path).suffix.lower()
    labels = label_faults(file_path, *((file_text, earlier_file_text) if file_text else (new_text, old_text)), user_words)
    texts = "\n".join(readable_texts(file_path, new_text, file_text))
    new_text = EM_DASH_ENTITY.sub("\u2014", new_text)
    if suffix in PROSE and "—" in INLINE_CODE.sub("", FENCE.sub("", new_text)) and "—" not in user_words:
        return ["TEXT014, it uses an em dash (don't use em dashes)"]
    if suffix in CODE_SUFFIXES and "—" in "".join(COMMENT.findall(new_text)) and "—" not in user_words:
        return ["TEXT014, a comment uses an em dash (don't use em dashes)"]
    if "—" in EM_DASH_ENTITY.sub("\u2014", texts) and "—" not in user_words:
        return ["TEXT014, a text for the user has an em dash (don't use em dashes)"]
    written_prose = new_text if suffix in PROSE else "\n".join(COMMENT.findall(new_text))
    replaced_prose = old_text if suffix in PROSE else "\n".join(COMMENT.findall(old_text))
    phrases = new_stand_ins(written_prose, replaced_prose, user_words) if suffix in PROSE | CODE_SUFFIXES else []
    # The replaced text can start in the middle of a string too: every phrase it holds counts as known.
    phrases += new_stand_ins(texts, QUOTE_MARK.sub("\n", old_text), user_words)
    if phrases:
        return [f"TEXT022, {stand_in_problem(list(dict.fromkeys(phrases)))}"]
    if labels:
        broken_rules = sorted({"TEXT010" if bare_possessive(label) else "TEXT005" for label in labels})
        return [f"{', '.join(broken_rules)}, {label_problem(labels)}"]
    if suffix in CODE_SUFFIXES:
        dictated = set(re.findall(r"\w+", user_words))
        names = sorted(set(bad_names(new_text)) - set(bad_names(old_text)) - dictated)
        if names:
            broken_rules = sorted({"NAME007" if len(name) == 1 else "NAME010" for name in names})
            return [f"{', '.join(broken_rules)}, variables named {', '.join(f'`{name}`' for name in names)} (a forbidden or one-letter "
                    "name; name what the value contains)"]
    return []


def reason_to_send_back(event: dict) -> str:
    """The rules the text of this call breaks, for the agent; "" when it breaks none."""
    tool_input = event.get("tool_input") or {}
    session_folder = Path(event.get("cwd") or os.getcwd()).resolve()
    file_path = str(tool_input.get("file_path", ""))
    if not file_path:  # A command that wrote no page.
        return ""
    if Path(file_path).suffix.lower() in CODE_SUFFIXES | JSON_SUFFIXES and is_scratch(file_path, session_folder):
        return ""
    try:
        file_text = Path(file_path).read_text(encoding="utf-8")
    except (OSError, ValueError):
        file_text = ""
    new_text = str(tool_input.get("new_string") or tool_input.get("content") or "")
    user_words = read_turn(event.get("transcript_path")).words
    earlier_file_text = text_before_edit(tool_input, event.get("tool_response"), file_text)
    found = problems(file_path, new_text, str(tool_input.get("old_string") or ""), user_words, file_text, earlier_file_text)
    return REASON.format(name=Path(file_path).name, problems="; ".join(found)) if found else ""


def main() -> None:
    try:
        reasons = [reason for event in with_page_writes(json.load(sys.stdin)) if (reason := reason_to_send_back(event))]
    except (ValueError, AttributeError):
        return
    if reasons:
        print(json.dumps({"decision": "block", "reason": "\n".join(reasons)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
