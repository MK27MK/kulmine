---
name: orchestrate
description: Splits a large task among sub-sessions that work in parallel, while this one stays free to answer the user.
disable-model-invocation: true
---

# Orchestrate

The sub-sessions do the work and you stay free to answer the user: leave the reading, the edits and the tests to them. Split the task into a few self-contained parts that run in parallel.

- Give each set of files one writer; where two areas can overlap, each sub-session works in its own worktree.
- Write each sub-session's prompt in the language of this chat, with the goal, the files to touch, the files to leave alone and the point where the work is finished: it knows nothing of this chat.
- Pass these rules on in the prompt:
  - Give independent parts to subagents in your own checkout, on different files: a worktree of their own would lack the dependencies and the build cache.
  - Have subagents run only the tests of their area, and run the full suite once, at the end, on your own branch.
  - Stop a command that doesn't finish and report it: an agent waiting on a stuck process warns nobody.
- Treat a sub-session that waits on a process for more than five minutes as stuck: have it stop the process and name the blocker.
- Bring a decision a sub-session waits for to the user at once and on its own, with AskUserQuestion: at the bottom of a status update nobody reads it.
- Check a finished part against its goal and show it while the others work, so the user's corrections reach it in time.
- List the branches when all are done, and merge them within the rules on manual steps.
- Stay silent on sub-session messages that don't concern the user.
