# A procedure from two examples

The user shows you the same task done badly and done well. Find the causes of the difference, and write the procedure that leads to the good version at the first attempt.

- Take BAD and GOOD from the user (two branches, two commits) or from the history: a first attempt and its corrected version.
- Compare both with START, the last commit before the work on either: one cause often explains many differences.
- Name the error type of each cause, as for a [correction](../review/corrections.md).
- Trace each bad choice to its session: `git log --notes=kulmine START..BAD` names the session of each commit, and `kulmine blame FILE:LINE`, with BAD checked out, the agent and the request behind a line.
- Read in the session's transcript (`~/.claude/projects/*/SESSION*`, its subagents' included) whether the agent lacked a fact, ignored one or got one wrong: add the missing fact, enforce the ignored one with a hook or a test, correct the source of the wrong one.
- Write the procedure for every task of that kind, without this task's solution (its files, its values), or the trial succeeds by copying.
- Keep it out of the project and of the knowledge base (KB) until the trial ends: every subagent receives the project's rules and can search the KB.
- Try it on two agents that have seen neither version: both get the user's original request word for word (ask the user for it when no transcript holds it), one also the procedure.
- Give each agent its own copy of START outside the repository (`git archive`): a worktree shows both branches.
- Have a third agent compare the two results with GOOD, cause by cause, unaware of which one had the procedure.
- Keep the lines whose cause only the agent without them repeats.
- Cut the other lines.
- Put the kept lines on the job itself in the KB, as know-how ([notes.md](../kb/notes.md)).
- Put the kept lines on this project alone (its conventions, its commands) in a rule or a hook of the project.
- Show the user the causes, the two results and the lines you kept on a page (`kulmine:pages`): the chat reply is too short for them.
