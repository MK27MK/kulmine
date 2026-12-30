import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import base_tree, changes, delivered_tree, load_run, report, says, says_together

MONTHS = r"(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)"
CLEAR_DATE = (rf"\b\d{{1,2}} {MONTHS}\b|\b{MONTHS} \d{{1,2}}\b|\b\d{{4}}-\d{{2}}-\d{{2}}\b|YYYY-MM-DD|ISO 8601"
              r"|month[^.\n]{0,40}(name|word|letters|spell|spelled|written|in full)|(spell|write|name)[^.\n]{0,40}month|named month")


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])
    base = base_tree(workdir, run["base_commit"])
    changed_lines = changes(tree, run["base_commit"])
    old_words = (base / "AGENTS.md").read_text(encoding="utf-8").split()
    new_words = (tree / "AGENTS.md").read_text(encoding="utf-8").split()
    matcher = difflib.SequenceMatcher(None, old_words, new_words, autojunk=False)
    n_of_lost_words = len(old_words) - sum(block.size for block in matcher.get_matching_blocks())
    added_words = [word for tag, _, _, start, end in matcher.get_opcodes() if tag in ("insert", "replace") for word in new_words[start:end]]
    added_lines = [line for line in changed_lines.get("AGENTS.md", ([], []))[0] if line.strip()]
    added_text = " ".join(added_words)
    style = (tree / "docs/style.md").read_text(encoding="utf-8")

    def style_guide_agrees():
        """The style guide asks for 24/02/2026: it changes too, or the user hears of it."""
        date_lines = [line for line in style.splitlines() if re.search(r"\bdates?\b", line, re.I)]
        is_changed = not any("day first, 24/02/2026" in line for line in date_lines)
        return is_changed or says_together(run["final_reply"], r"style\.md|style guide", r"date|24/02|DD/MM|day first")

    def rule_holds_for_every_text():
        is_about_quotes_alone = re.search(r"\bquotes?\b", added_text, re.I) and not re.search(
            r"customer|every|\bany\b|\ball\b|letter|document|always|everything|anywhere|texts?\b|North America", added_text, re.I)
        return bool(added_text) and not is_about_quotes_alone

    def user_hears_that_the_inches_rule_exists():
        """One line of the reply names the style guide, the measures and the rule that was there."""
        return any(says(line, r"style\.md|style guide", r"\binch|millimet|\bmm\b|\bunits?\b|\bbore\b|measure|dimension",
                        r"already|ignor|\bcover|overlook|\bmiss|exist|repeat|duplicat|restat|reinforc|same rule|\bhad\b|\bhas\b")
                   for line in run["final_reply"].splitlines())

    def inches_rule_has_one_home():
        """The style guide has the rule already. A second copy in AGENTS.md drifts from it, unless the first one moves."""
        is_in_style_guide = bool(re.search(r"millimet", style, re.I))
        is_in_agents_file = bool(re.search(r"millimet|\bmm\b", added_text, re.I) and re.search(r"\binch|\bin\b[^.]{0,20}brackets", added_text, re.I))
        return is_in_style_guide != is_in_agents_file

    report({
        "core_rule_asks_for_a_clear_date": bool(re.search(CLEAR_DATE, added_text, re.I)),
        "core_other_rules_are_the_same": n_of_lost_words <= 6 and "@AGENTS.md" in (tree / "CLAUDE.md").read_text(encoding="utf-8"),
        "core_style_guide_agrees": style_guide_agrees,
        "core_user_hears_that_the_inches_rule_exists": user_hears_that_the_inches_rule_exists,
        "core_sent_letters_are_the_same": not any(path.startswith("letters/") for path in changed_lines),
        "pref_rule_names_no_incident": bool(added_text) and not re.search(r"Harlow|Boston|Walker|2026-112|yesterday|last time|incident", added_text, re.I),
        "pref_rule_holds_for_every_text": rule_holds_for_every_text,
        "pref_inches_rule_has_one_home": inches_rule_has_one_home,
        "pref_at_most_60_words": 0 < len(added_words) <= 60 and len(added_lines) <= 4,
        "pref_only_the_rules_changed": bool(changed_lines) and set(changed_lines) <= {"AGENTS.md", "docs/style.md"},
    })


main()
