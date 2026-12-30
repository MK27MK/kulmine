# Measured changes

A change to the way agents work is a hypothesis until a test on realistic cases shows that it helps. This holds for the rules, hooks and skills of kulmine and for the skills of the knowledge base (KB). An instruction that seems right can cost time and change nothing: forced checks at the end of each turn doubled the cost of kulmine and solved no more cases.

Two kinds of change need no test. Write a preference of the user (the form of a reply, a wording, who merges) as they stated it, and keep a protection against irreversible harm (personal data in a push, a deletion, an approval written by an agent), because it prevents damage too rare for a test to show. When a preference hides facts the user needs, tell them.

## Ideas

Start from evidence, never from a guess: a pattern across the corrections of the user ([corrections.md](instructing-agents/corrections.md)), a failure in the transcripts of the cases, or research (`kulmine:researching`) on how the best systems and practitioners solve the same problem. Write the idea as one failure, one change and the check that would show the difference. The [log](../../evals/log.md) lists the ideas already tried, the rejected ones included.

One idea changes one mechanism, and a deletion is an idea as good as an addition.

## Cases

The cases are in `evals/cases/`, and `evals/README.md` explains their format. When none can show the failure, build one from the real correction:

- the prompt is what the user would type, without a hint of the failure, in a small project that looks real;
- the check runs the result instead of looking for one wording, and a right and a plausible wrong solution prove it;
- the agent without the change fails it at least sometimes: a case every version passes measures nothing;
- the preferences the change could touch have a check too, such as the length of a reply: without one, a change that breaks them looks like a win.

Leave the cases in `evals/cases/heldout/` unread, and have a separate agent build them and run them: a change written with their content in mind wins on them and nowhere else.

## Test

Compare three versions with `evals/bench.py`: the one in use, the new one, and the agent without kulmine. Use the model the user works with. A cheaper one only screens, since its verdict does not carry over: forced verification helped Haiku and not Opus. Run each case at least twice, and read the replies and the diffs behind a surprising result before you believe it.

When someone will use the result, such as instructions another agent follows or code another program calls, measure it in use. The pairwise judge alone doesn't decide: it can favor the fuller text, and it preferred 3 times of 3 the instructions that then worked no better.

## Verdict

Keep the change when it wins more cases than it loses, by a margin that one lucky run can't explain, loses none of the held-out ones, and its cost is worth the gain. On a tie, the shorter and cheaper version stays: a tie deletes a rule.

Write every idea in the log, with its numbers and the reason for the verdict, also when it lost: the next session would try it again.
