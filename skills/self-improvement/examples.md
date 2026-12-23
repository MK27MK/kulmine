# A procedure from two examples

The user shows you the same task done badly and done well, instead of listing every correction. Find the causes of the difference, and write the procedure that leads to the good version at the first attempt.

- Take BAD and GOOD from the user (two branches, two commits) or from the history: a first attempt and its corrected version.
- Compare them from START, the commit both begin at, and look for causes: one cause often explains many differences.
- Trace each bad choice to its session: `git log --notes=kulmine START..BAD` names the session of each commit, and `kulmine blame FILE:LINE`, run on BAD, the agent and the request behind a line.
- Read in the session's transcript (`~/.claude/projects/*/SESSION*`, its subagents' included) whether the agent lacked a fact, ignored one or got one wrong: each calls for a different fix.
- Write the procedure for every task of that kind, as a harness file of the project (a skill, a rule, a hook).
- Keep the solution of this task (its files, its values) out of the procedure, or the trial succeeds by copying.
- Try the procedure on two agents that have seen neither version, one with it and one without, each given the user's original request word for word.
- Give each agent its own copy of START outside the repository (`git archive`): a worktree shows both branches.
- Judge both results against GOOD: keep the procedure only if its agent avoids causes the other agent repeats.
- Show the user the causes and the two results.
