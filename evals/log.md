# Log of the measured changes

Each entry is one idea, tested by the method of [measured changes](../skills/self-improvement/measured-changes.md). "Solved" is the share of runs that pass every core check of their case, "taste" the share of the checks of the user's taste that pass. Cost, in dollars, and minutes are means per run.

## 30 December 2026: groups of rules and checks

Ten working cases built from corrections of the user, with 2 runs per case on Opus 5.6 and 3 on Haiku 5.5. The lean version is kulmine without any group of the table; each other version adds one group to it.

| Version | Opus solved | Opus taste | Opus cost | Opus minutes | Haiku solved | Haiku cost |
|---|---|---|---|---|---|---|
| No kulmine | 85% | 64% | 0.28 | 0.6 | 30% | 0.011 |
| kulmine before the test | 80% | 78% | 0.66 | 2.2 | 33% | 0.032 |
| Lean | 75% | 68% | 0.32 | 0.8 | 23% | 0.013 |
| Lean, judgment and solutions rules | 80% | 93% | 0.33 | 0.8 | 27% | 0.013 |
| Lean, forced verification | 80% | 66% | 0.58 | 1.8 | 43% | 0.025 |
| Lean, checks of the reply | | | | | 37% | 0.017 |
| Lean, checks of texts, sources, instructions, commits, and marks of unapproved texts | | | | | 23% | 0.013 |

- **Kept: the judgment and solutions rules.** With them the agent repairs every case of a fault and not only the reported one, on both models, and keeps correct code beside a false text of the project.
- **Deleted: forced verification at the end of a turn.** On Haiku it solved more cases, 6 won and none lost; on Opus it won one case for 1.8 times the cost. A user of Haiku should test it again.
- **Deleted: the checks of the reply.** The text of `rules/replies.md` alone brings the median reply on Opus from 1,460 characters to about 400, and the checks to 290, for a rewrite of the message at the end of the turn. They were not tested alone on Opus.
- **Deleted: the other checks.** No difference on Haiku; not tested alone on Opus.

## 30 December 2026: ideas on top of the lean version with its rules

| Version | Opus solved | Opus taste | Opus cost | Haiku solved |
|---|---|---|---|---|
| Lean, judgment and solutions rules | 80% | 93% | 0.33 | 27% |
| The same, facts exempt from the length of a reply | 100% | 96% | 0.35 | 33% |
| The same, without the judgment rules | 85% | 98% | 0.35 | 40% |
| The same, with "use the program as its user would before you report" | | | | 23% |

- **Kept: facts exempt from the length of a reply.** The limit of 300 characters made the agent leave out findings, such as a rule that already existed.
- **Kept: the judgment rules.** Without them Opus follows a false text of the project against the code, 2 runs of 2, as the lean version does. Haiku shows no such difference.
- **Rejected: "use the program as its user would before you report".** It won no case on Haiku and lost two, at a slightly higher cost.
