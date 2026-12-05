---
name: writing-fix
description: Rewrites the project's text to follow kulmine's writing rules. Use it when the user asks to fix, clean up or rewrite the writing of a repo, a folder or some files.
argument-hint: "[paths]"
disable-model-invocation: false
---

# Writing fix

The rules are `rules/writing.md` at the plugin root (`${CLAUDE_SKILL_DIR}/../../rules/writing.md`); read it before starting.

1. **Scope.** The paths in `$ARGUMENTS`; with none, every Markdown file tracked by git (`git ls-files '*.md' '*.mdx'`). Skip vendored copies, generated files and `.kulmine/pages/`.
2. **Rewrite** each file in place: read it whole and rewrite every sentence that breaks a rule, keeping its meaning. Leave quotations, code blocks and examples of the wrong form alone.
3. **Leave** every change uncommitted.
