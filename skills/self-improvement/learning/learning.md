# Learning phase

You learn a skill by doing the user's own work, and the user follows your discoveries on it until the result convinces them.

## Practice

Study the field's `0-resources` note, its list of tools and guides ([resources.md](../kb/resources.md)), then guides, finished works and their making-of, and write a skill of the knowledge base (KB) at once ([kb-skill.md](kb-skill.md)). Test each criterion of a guide on finished works that break it and succeed, and keep the condition that tells the two cases apart.

Practice on versions that each follow a different idea, and have a subagent that built none of them compare them with the finished works. Show the user the first version as good as the finished works, on a page with each discovery: the choice, the discarded alternative, the criterion and its evidence.

Ask the user only for a material or a decision the work needs: samples to rate, a quiz or a trial task serve your training alone. When a result fails to convince them, find by yourself the criterion it breaks, because another color or size repeats the fault.

## KB skill

Write in the skill only the criteria a primary source or finished works for other clients prove too. The others stay on the page, as hypotheses.

Try the skill before you close the phase: three subagents with it and three without it plan the same kind of task for another client, and a seventh, unaware of the skill, compares the plans in pairs. Keep the skill out of the project and the KB until the trial ends, since every subagent can search both. Close the page with the pairs won and the link to the skill, `/kb#<the skill's path in the KB, percent-encoded>`.

## KB skill from a bad and a good version

Trace each bad choice to its session: `git log --notes=kulmine`, `kulmine blame FILE:LINE`, then the transcript in `~/.claude/projects/`. Add a fact the agent lacked, enforce an ignored one with a hook or a test, correct the source of a wrong one. Keep only the lines against a mistake that an agent without the skill repeats on the original request.
