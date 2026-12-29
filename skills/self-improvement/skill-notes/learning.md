# Learning phase

The phase starts when the user asks to learn a skill together and ends when its result convinces them. You learn the skill by doing the task, and the user follows your discoveries on the work itself.

There are often several good ways to carry out a task, so learn it through its choices and the deciding criterion of each choice. A task with several phases also has a state file: [run.md](run.md).

## Result first

- Learn on the user's own work, so that you show only versions they could use.
- Learn every skill yourself: a user who has to learn them all too becomes the bottleneck.
- Ask the user only for a material or a decision the work needs: a step that serves your training alone (samples to rate, a quiz, a second task as a trial, the reasons behind a judgment) takes their time and moves no work forward.

## Study and practice

- List the task's phases and their smaller tasks before the first version, down to the ones the user has never reached.
- Write them as a skill note with phases as soon as you have studied them ([notes.md](../kb/notes.md)).
- Read the skill note for each smaller task in the knowledge base (KB).
- Read the field's `0-resources` note ([resources.md](../kb/resources.md)).
- Study the tasks without a skill note: a guide gives the criteria, a finished work the choices a professional made, its making-of the technique.
- Test each criterion of a guide on finished works that break it and succeed.
- Keep the condition that separates the two cases.
- Practice on versions that each follow a different idea.
- Compare each version side by side with the finished works, at the size and on the device its audience uses.
- Before you pick a version, even among rough drafts, have a subagent that built none of them judge them against the goal and the finished works.
- Have a subagent judge the finished version the same way.
- Show the user the first version as good as the finished works.

## User's part

- Show your discoveries on the page that shows the result (`kulmine:pages`), so the user understands the choices behind it.
- Give each discovery the choice it decided, the discarded alternative, the criterion, and its evidence beside it: a finished work, a measurement, the two versions.
- Start each discovery where the user's knowledge ends ([page.md](../kb/page.md)).
- Answer the user's comments on a discovery as part of the work.
- Change each choice the user overturns.

## Unconvincing result

- Find the cause yourself by comparing the rejected version with the finished works.
- Name the smaller task the rejected version fails.
- Study and practice it before the next version, until you find a criterion the rejected version breaks.
- Build the next version from that criterion: the rejected version in another color or size repeats its fault.
- Have the subagent confirm that the new version meets the criterion before the user sees it.

## Skill note

- Write a criterion in the KB once a primary source or finished works for other clients prove it too ([notes.md](../kb/notes.md)).
- Try the note before you close the phase: three subagents with the note and three without it plan a task of the same kind for another client.
- Have a seventh subagent, unaware of the note, compare the plans in pairs, one of each kind.
- Ask it for the reasons of each verdict.
- When the note's plans lose most pairs, rewrite the note from the reasons valid for any client.
- Try the rewritten note on a task for a third client.
- Move the criteria of a note that loses again to the page, as hypotheses.
- Keep on the page, as a hypothesis, each discovery only this task proves.
- Leave the task's measurements, defects and story on the page and in the project.
- Close the page with the criteria you wrote in the KB, the pairs their note won and the link to the note, `/kb#<the note's path in the KB, percent-encoded>`: the user learns the change without asking.
- Update the `0-resources` note with each resource that helped.
- Remove each misleading resource from that note.
