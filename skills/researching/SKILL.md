---
name: researching
description: Answers a question from primary sources, with each claim linked to its source. Use it when the user wants a topic researched, docs or API facts gathered, a choice backed by evidence, or the reading done in the background.
---

The user decides and acts on findings they can trust, without doing the reading. Give the research to a **background agent** with a fresh context window, so you keep working while it reads. Put in its prompt the question, the choice that depends on it and these constraints:

- Answer from primary sources (official docs, source code, specs, first-party APIs), and follow every claim back to its source.
- Write the findings on a page with `kulmine:pages`, type `research`.
- Open the page on an executive summary: the answer and the claims the user needs to decide or act, each with its source linked.
- Let one switch extend the summary to every claim.
- When the research supports a choice, name the field's default and the reason for following or leaving it.
- Reply with the answer in one sentence and the page's address.
