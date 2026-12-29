# Training of a KB skill

Training improves a skill of the knowledge base (KB) by measured rounds: a new version replaces the one in use only after it beats an agent without the skill, on the same cases, before judges who cannot tell the two apart. A version that only looks better to its author changes nothing.

## Training folder

Keep the training of a skill in `training/` inside its folder, so any session finds it with the skill: a `README.md` with the choices of this skill, the candidate version as `candidate.md`, the cases, the tools and a log of the rounds. Read that `README.md` first when the skill has one, and follow its choices where they differ from this file. Keep the outputs of a round outside the KB, in a folder of the project that git ignores, because they are large and the log holds their result.

## Fixed cases

Choose the cases with the user, from the kind of work they do, and keep them from round to round, because scores of different cases are incomparable. Each case is a brief of a client and the materials a real client would hand over, such as photos, the same for every agent. Change the set only when the user asks, and record the change in the log.

## Round

Build each case twice, once by the candidate and once without any skill, each by its own agent. Give both the same brief, materials, tools and limits, and the model and effort in skill `metadata`, which you pass when you start each agent, so the skill is the only difference. Assign the two results of a case to neutral folders at random.

Keep the brief for the builders in a file of the training folder and send it word for word to both, except for one line that names the skill or tells the agent to work without the KB. Put in it the case, the delivery and the tools, and leave out advice on the work, the criteria of the judges and the faults to avoid: an instruction both agents receive erases the difference the skill has to make.

Before you read any score, check in each agent transcript its model, the files it opened and the text it received: a result of the agent without the skill is void when words of the skill or of the user's notes reached it. Record the check in the log, with the hooks that corrected the builders' files, since they act on both results.

## Judges

Give each case to three judges on the model of the builders, who get the brief, the two results under neutral labels in an order that differs from judge to judge, and the criteria with an anchor for each score level. Show them the results as a user of the result would meet them, which you capture again after delivery, and nothing about which agent had the skill.

## Verdict

State the rule of victory in the `README.md` of the training folder before the round, on the mean score and on the number of cases won. When the candidate wins, it replaces `SKILL.md`, the file that holds the skill, in one commit. When it loses, `SKILL.md` stays, and the lessons of the round go into the next candidate.

Write each round in the log: date, candidate, scores by case and by criterion, lessons, limits.

## Learning between rounds

Write the next candidate from the lessons of the last round and from study of the best finished works of the field, by [learning.md](learning.md). A candidate is a hypothesis in any form: the round keeps it or discards it.
