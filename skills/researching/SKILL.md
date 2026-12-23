---
name: researching
description: Investigate a question against high-trust primary sources and capture the findings as an HTML page in the repo. Use when the user wants a topic researched, docs or API facts gathered, or reading legwork delegated to a background agent.
---

Use a **background agent** to do the research, so you keep working while it reads. Start it with a fresh context window.

Its job:

1. Investigate the question against **primary sources** (official docs, source code, specs, first-party APIs), not a secondary write-up of them. Follow every claim back to its source.
2. Write the findings as a page following `${CLAUDE_PLUGIN_ROOT}/skills/pages/SKILL.md`, at the path its `path` command gives for type `research`: the answer first, then each claim with its source linked. The page has two reading modes, switched by a toggle at the top and again in the sticky sidebar or bar: **Executive summary**, the default, shows in the same sections only the claims the reader needs to decide or act, each still with its source; **Extended** shows every claim. Mark the summary claims in the markup (a class) so one file serves both modes; a section with no summary claim disappears from the summary and its table of contents, and a link to a claim hidden in the summary switches to Extended.
3. When the research supports a choice, name the field's default and your reason for following or leaving it.

When it finishes, open the page following `kulmine:pages` and give the user its address.
