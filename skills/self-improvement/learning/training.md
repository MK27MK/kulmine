# Training of a KB skill

A new version of a skill of the knowledge base (KB) replaces the one in use only after the user prefers its results to those of an agent without the skill, by the method of [measured changes](../measured-changes.md). Expect a skill to lose: written from what a model already knows, it takes choices away from the agent and adds nothing.

A round has an input (the cases), a black box (the skill on trial with the notes it links) and an output (two results per case, one from each agent). `python3 scripts/training.py` runs each part, and its `--help` describes the files:

| Command | Effect |
|---|---|
| `check` | prints the kinds of text an agent of each arm receives |
| `build` | freezes the black box, then has isolated agents build every case with the skill and without it |
| `judge` | asks isolated agents which result they prefer, as an opinion for the user |
| `page` | writes the page with the input, the black box and the output of every round |
| `verdict` | reads the user's choices from the page and says which side won |

## Training folder

Keep the training in `training/` inside the folder of the skill, in the form `--help` gives: the next version as `candidate.md`, the cases, the messages to builders and judges, the tools, the rounds with their results, and a `README.md` with the choices of this skill, which win over this file. Create it with the user when a skill has none.

## Cases

Choose the cases with the user, from the work they do, each a brief with the materials a real client would hand over. Keep them from round to round, because results on different cases can't be compared.

A brief holds the client's facts alone. A word on style, tone or level is an instruction to both agents: it erases the difference the skill has to make, and returns in every later version as a rule. This holds for the messages to builders and judges too, and for the user's remarks on earlier results: they guide you, and stay out of every text an agent of the round reads.

## Isolation

Let `build` start the builders. A subagent of your session also receives the user's latest messages, the project's instructions and kulmine's rules, so its result measures them together with the skill. When `check` or `build` reports another text, find its source before you allow it: a text from Claude Code itself that reaches both agents is harmless, any other voids the round.

## Research before each candidate

A request to prepare a round ends before `build`, with the candidate on the page: a build costs two full works per case.

Open every round with research, before you write the candidate: without it the candidate holds only the model's memory, and rounds repeat the same attempt. Study finished works of the field of each case by [learning.md](learning.md), and keep what you find as notes in the KB. A note reports what the works do: an order in it, or a preference of the user, reaches the agent as a rule of the skill.

## Candidate

Write the candidate from the notes and from the results of the last round, in any form. Give the agent knowledge it lacks and leave the choices to it wherever a case has more than one right answer: steps, measures and bans make its results alike.

## Verdict

The user chooses on the page, without knowing which result had the skill, and sees the opinions of the judges after that. Give them the page when the results are ready, and say that their choices close the round. The page belongs to the project you run `page` in, so run `verdict` there too. The number of wins a candidate needs is in `training.json` before the round starts.

A candidate that wins replaces `SKILL.md` in one commit. When it loses, `SKILL.md` stays. A skill that loses to no skill twice goes, with the agreement of the user when the words are theirs. Log each round in the training folder: the works studied, the notes changed, the result and its limits.
