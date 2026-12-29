---
name: domain-modeling
description: Use when discussing the terminology of a project and when writing, editing or opening its GLOSSARY.md.
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/glossary.py" *)
---

# Domain modeling

Each thing in the project has one name, defined in the `GLOSSARY.md` at its root. A `GLOSSARY-MAP.md` there means one glossary per context, at the paths it lists.

- Point out at once a term used against its definition or against the code, and ask which of the two holds.
- Propose one precise term for a vague or overloaded one, and test its boundary on an edge case.
- Write a term the moment it is settled, in the format of [GLOSSARY-FORMAT.md](./GLOSSARY-FORMAT.md).
- Give the user the address `python3 "${CLAUDE_SKILL_DIR}/scripts/glossary.py" open --no-open --root <repo>` prints: there they edit, comment on and approve the terms.
- Answer the comments on terms with `kulmine:self-improvement`.
