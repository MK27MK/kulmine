# Training of a KB skill

A new version of a skill of the knowledge base (KB) replaces the one in use only after the user prefers its results to those of an agent without the skill, by the method of [measured changes](../measured-changes.md). Expect a skill to lose: written from what a model already knows, it takes choices away from the agent and adds nothing.

A round has an input (the cases), a black box (the skill on trial with the notes it links) and an output (two results per case, one from each agent). Each part is a command of `python3 scripts/training.py`, which starts isolated agents and records everything they opened. Your session starts the commands and reports to the user: it studies, writes and builds nothing itself. `--help` describes the files:

| Command | Effect |
|---|---|
| `research` | has one agent per case study finished works of its field, the recognized and the ordinary, and keeps its note with the evidence of each work |
| `write` | has one agent write the skill on trial and its notes from those studies and from the last round with a verdict, won or lost |
| `check` | prints the kinds of text an agent of each arm receives |
| `build` | freezes the black box, then has isolated agents build every case with the skill and without it |
| `judge` | asks isolated agents which result they prefer, as an opinion for the user |
| `page` | writes the page with the input, the black box and the output of every round |
| `verdict` | reads the user's choices from the page, says which side won and puts a skill that won into the KB with its notes; `--accept` does it for a skill the user takes as a win with fewer wins than it needed |

## Training folder

Keep the training in `training/` inside the folder of the skill, in the form `--help` gives: the first version as `candidate.md`, the cases, the messages to every agent, the tools, the rounds with their results, and a `README.md` with the choices of this skill, which win over this file. Create it with the user when a skill has none.

## Cases

Choose the cases with the user, from the work they do, each a brief with the materials a real client would hand over. Keep them from round to round, because results on different cases can't be compared.

A brief holds the client's facts alone. A word on style, tone or level is an instruction to both agents: it erases the difference the skill has to make, and returns in every later version as a rule. This holds for the messages to the agents too, and for the user's remarks on earlier results: they guide you, and stay out of every text an agent of the round reads.

The `field` in the frontmatter of the brief names the kind of business, such as `headphone makers`. The agent that studies gets the field alone, so its note serves every client of the field and holds no answer made for the case.

## Isolation

Let the commands start the agents. A subagent of your session also receives the user's latest messages, the project's instructions and kulmine's rules, so its work carries them along. When a command reports another text, find its source before you allow it: a text from Claude Code itself that reaches both agents is harmless, any other voids the round.

## Preparation

Run `research`, `write` and `page`, then stop: the user reads the skill on trial on the page and gives the go to `build`, which costs two full works per case. `research` costs a long study per case.

When they turn the version down, run `write` again. It starts from the same skill and the same studies, and hears nothing of their reasons, which would become rules of the skill. The version they turned down stays in the round. When they correct a fact instead, change it in the last version, in `.rounds/<number>/versions/`: the round records that someone changed it.

The messages `research.md` and `write.md` ask for facts and leave the form open. An agent needs from a skill the knowledge it lacks, and a skill of steps, measures and bans makes its results alike.

## Verdict

The user chooses on the page, without knowing which result had the skill, and sees the opinions of the judges after that. Give them the page when the results are ready, and say that their choices close the round. The page belongs to the project you run `page` in, so run `verdict` there too. The number of wins a candidate needs is in `training.json` before the round starts. Only the user can accept a skill below it, with `verdict --accept`: the round keeps the count, the number needed and their decision.

Commit the KB after a win. When the skill loses, the KB stays as it was. A skill that loses to no skill twice goes, with the agreement of the user when the words are theirs. Log each round in the training folder: the result and its limits, since the works studied and the files changed are in `preparation.json`.
