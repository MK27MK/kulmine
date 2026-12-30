# Training of a KB skill

A new version of a skill of the knowledge base (KB) replaces the one in use only after it beats an agent without the skill, by the method of [measured changes](../measured-changes.md). Expect a skill to lose: written from what a model already knows, it takes choices away from the agent and adds nothing.

## Training folder

Keep the training in `training/` inside the folder of the skill: a `README.md` with the choices of this skill, which win over this file, the next version as `candidate.md`, the cases, the tools and a log of the rounds. Keep the outputs of a round outside the KB, in a folder git ignores.

## Cases

Choose the cases with the user, from the work they do, each a brief with the materials a real client would hand over. Keep them from round to round, because scores of different cases can't be compared.

## Round

Build each case with the candidate and without any skill, each by its own agent, with the same brief, materials, tools, model and effort. Leave advice on the work and the criteria of the judges out of the brief: an instruction both agents receive erases the difference the skill has to make. A result is void when its agent read words of the skill it was meant to work without, so check the transcripts before the scores.

Start each builder where it receives its brief alone. A subagent of your session also receives the user's latest messages and the task of the session, so a remark of the user on an earlier result, or the news that judges compare it with a skill, reaches both builders. Read the attachments at the head of each transcript: a round where they hold more than the brief and the tools is void.

## Judges

Give each case to three judges who don't know which result had the skill, in an order that changes from judge to judge. Show them each result as its user would meet it.

## Verdict

State the rule of victory before the round. When the candidate wins, it replaces `SKILL.md` in one commit. When it loses, `SKILL.md` stays and the lessons go into the next candidate. A skill that loses to no skill twice goes, with the agreement of the user when the words are theirs.

## Research before each candidate

Open every round with research, before you write the candidate: without it the candidate holds only the model's memory, and rounds repeat the same attempt. Study the best finished works of the field that match the fixed cases, such as premium sites for premium clients, by [learning.md](learning.md), and keep the patterns you find as notes in the KB. Then write the candidate from those notes and from the lessons of the last round.

Name in the log the works studied for the round and the notes they changed. A candidate is a hypothesis in any form: the round keeps it or discards it.
