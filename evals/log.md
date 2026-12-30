# Log of the measured changes

Each entry is one idea, tested by the method of [measured changes](../skills/self-improvement/measured-changes.md). "Solved" is the share of runs that pass every core check of their case, "taste" the share of the checks of the user's taste that pass. Cost, in dollars, and minutes are means per run.

## 30 December 2026: groups of rules and checks

Ten working cases built from corrections of the user, with 2 runs per case on Opus 5.6 and 3 on Haiku 5.5. The lean version is kulmine without any group of the table; each other version adds one group to it.

| Version | Opus solved | Opus taste | Opus cost | Opus minutes | Haiku solved | Haiku cost |
|---|---|---|---|---|---|---|
| No kulmine | 85% | 64% | 0.28 | 0.6 | 30% | 0.011 |
| kulmine before the test | 85% | 78% | 0.66 | 2.2 | 33% | 0.032 |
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

The first four versions ran on the ten working cases, the last two on the five of them where the reply matters, with 2 runs per case on Opus. "Reply" is the median number of characters outside code blocks on those five cases.

| Version | Opus solved | Opus taste | Opus cost | Reply | Haiku solved |
|---|---|---|---|---|---|
| Lean, judgment and solutions rules | 80% | 93% | 0.33 | 446 | 27% |
| The same, facts exempt from the limits of a reply | 100% | 96% | 0.35 | 1,086 | 33% |
| The same, without the judgment rules | 85% | 98% | 0.35 | 1,033 | 40% |
| The second, with "use the program as its user would before you report" | | | | | 27% |
| Lean with its rules, facts first within 300 characters | 90% of 5 cases | | 0.34 | 405 | |
| Lean with its rules, facts first within 500 characters | 90% of 5 cases | | 0.43 | 473 | |

- **Kept: facts first within the limit of 300 characters.** The bare limit made the agent leave out findings, such as a rule that already existed. Ranking the content keeps them without a longer reply.
- **Rejected: facts exempt from the limits.** It kept the same facts, and more than doubled the length of the reply against the user's preference. The working cases had no check of the length, so the fault came out only on the held-out ones.
- **Rejected: a limit of 500 characters.** It solved as many cases as 300, with a longer reply.
- **Kept: the judgment rules.** Without them Opus follows a false text of the project against the code, 2 runs of 2, as the lean version does. Haiku shows no such difference.
- **Rejected: "use the program as its user would before you report".** On Haiku it solved fewer cases than the same version without it.

## 30 December 2026: verification before a merge

The final reply rule, on eleven working cases with 2 runs per case on Opus. A sentence in `rules/manual-steps.md` still asked for the pass of the verifier before the agent merged a change in behavior.

| Version | Opus solved | Opus taste | Opus cost | Reply |
|---|---|---|---|---|
| With the sentence | 95% | 93% | 0.45 | 403 |
| Without the sentence | 91% | 88% | 0.34 | 429 |

- **Deleted: the verification before a merge.** It ran in two of the eleven cases. There both versions passed every check, and the cost went from 0.40 to 0.20 dollars and from 1.29 to 0.37. The one run that failed is in a case where neither version verified, so it is chance. In one case the verifier also led the agent to fix the layout on a phone, which no check measures.

## 30 December 2026: final comparison on the held-out cases

Eight cases nobody read while writing the changes, on Opus, with 4 runs per case, 2 without kulmine. On these totals an earlier version showed the replies that had doubled in length, so they steered one change of the reply rule. The rule itself was written and chosen on the working cases.

| Version | Solved | Taste | Cost | Minutes | Reply |
|---|---|---|---|---|---|
| No kulmine | 81% | 41% | 0.24 | 0.6 | 1,386 |
| kulmine before the test | 97% | 92% | 0.65 | 2.2 | 400 |
| New, with the verification before a merge | 84% | 91% | 0.47 | 1.2 | 379 |
| New | 94% | 97% | 0.32 | 0.7 | 346 |

- **Kept: the new version.** Against the one before it solves one run less out of 32, passes more checks of taste, 4 cases won and none lost, and halves the cost. Against no kulmine it wins 3 cases and loses 1.
- **Limit of the test.** Eight cases show large effects only: a difference of a few points in the solved runs is chance.
- **Haiku.** With 3 runs per case, a version with facts exempt from the limits solved 46%, kulmine before the test 50%, no kulmine 38%, at about half the cost of kulmine before the test. The last version was not tested on it.

## 30 December 2026: a rule that asks for research before the work

Five tasks that rest on expertise (review of a backtest, libraries a browser replaces, payment webhooks, an email to subscribers, instructions for a weaker model), on Opus with 2 runs per case. A judge that doesn't know the versions compares the results of each pair by the criteria of the case.

| Version | Opus solved | Pairs won, lost, tied | Opus cost |
|---|---|---|---|
| New | 90% | | 0.47 |
| New, with the rule | 100% | 4, 4, 2 | 0.52 |

- **Rejected: a rule that asks to read how the best practitioners do a task before starting it.** The agent opened or searched a source in 4 runs of 10 with the rule, and in 2 without it: it judges that it knows the subject already. The rule invites to research and does not bring its result into the work.
- **Limit of the cases.** Opus passes nearly every check of these cases by itself, so the judge decides. Six checks refused right wordings or a choice the request allows. They were corrected before the verdict.

## 30 December 2026: skills written from expert sources

The same five tasks, on Opus with 3 runs per case. Five agents, blind to the cases, each wrote the skill for one task from the sources of its experts. Five others wrote the same skills from memory, to separate the value of the research from the value of having a skill. Every agent opened the skill of its task.

| Version | Opus solved | Preference checks | Opus cost | Pairs against New: won, lost |
|---|---|---|---|---|
| New | 87% | 100% | 0.47 | |
| New, with skills from expert sources | 67% | 57% | 0.61 | 14, 1 |
| New, with skills from memory | 53% | 61% | 0.57 | 13, 2 |

Between the two kinds of skill, the one from expert sources won 6 pairs, lost 8 and tied 1.

- **Rejected: a skill from expert research for every task.** The judge prefers the longer and fuller results of both kinds of skill, which break more checks: an email over the length asked, instructions over 80 lines, tools changed without a request. Research adds nothing to a skill from memory.
- **Most expert advice was known already.** Of 280 pieces of advice in the five researched skills, counted by a model, 58% are in the skill from memory, 23% in part and 19% are new. Of the 35 new ones that fit the tasks, 12 show in at least two results of three. The strongest advice on instructions for a weaker model, to try them on it, is what all nine agents did, the ones without a skill included.
- **The win on the libraries a browser replaces, 3 pairs of 3, doesn't come from fresher facts.** All nine agents looked up current browser support by themselves. In two pairs it comes from one choice, native positioning with the old library as the fallback, which an agent without a skill also made once.
- **Little room to improve.** Opus alone already solved 87% of these runs and passed every preference check. The next test of research needs cases where Opus fails without it.
- **The preference of the judge did not hold in use.** It preferred the instructions for a weaker model written with the expert skill 3 times of 3. Haiku then followed the six sets of instructions on new lecture notes: it passed every check in 6 runs of 12 with the skill and in 10 of 12 without. A wrong date in the notes causes all six failures with the skill: Haiku merged the lesson into the old one with that date, or stopped to ask. With the right date both pass 6 of 6. Three sets for each version can't prove that the skill does harm, only that its advantage is not there.
- **Limit of the sources.** The network let the agents read repositories, papers and search extracts, and few pages of the experts themselves.

## Texts without a test

The skills an agent opens for one kind of task, and the rules on names in code, manual steps and Git, have no measured win yet. KMN-184 tracks them.

One check of a working case refused a right wording. It was corrected, and every run of these tables was graded again.
