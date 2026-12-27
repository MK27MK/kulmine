---
name: domain-modeling
description: Gives each thing in the project one name, defined in GLOSSARY.md. Use it when discussing the codebase's terminology and when writing or editing a GLOSSARY.md.
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/glossary.py" *)
---

# Domain Modeling

People and agents understand each other when each thing in the project has one name, defined in the `GLOSSARY.md` at its root. A `GLOSSARY-MAP.md` there means one glossary per context, at the paths it lists.

- Point out at once a term used against its definition: "Your glossary defines a cancellation as the whole order, and you seem to mean one item. Which is it?"
- Propose one precise term for a vague or overloaded one: "By 'account', do you mean the Customer or the User?"
- Test the relationship between two terms on a concrete edge case that forces a precise boundary.
- Compare the user's account of the project with the code and raise a contradiction: "Your code cancels entire orders, and you said a partial cancellation is possible. Which is right?"
- Write a term in the glossary the moment it is settled, in the format of [GLOSSARY-FORMAT.md](./GLOSSARY-FORMAT.md); the first term creates the file.
- Keep implementation details, specs and decisions out of the glossary.

## The glossary in the web app

The user edits, comments on and approves the terms of the root `GLOSSARY.md` on the Context screen (`/context#GLOSSARY.md` of kulmine's web app).

- **Open.** When the user asks to see or review the glossary, run `python3 "${CLAUDE_SKILL_DIR}/scripts/glossary.py" open --no-open --root <repo>` and give the user the address it prints. If binding a local port fails, run it outside the sandbox.
- **Comments.** Answer the user's open comments on terms with `kulmine:self-improvement`.
- A term you add or change shows as To review until the user approves it.
