---
name: orchestrate
description: Use when a large task should run in parallel sub-sessions while this one stays free to answer the user.
disable-model-invocation: true
---

# Orchestrate

Leave the reading, the edits and the tests to a few sub-sessions, each on a self-contained part.

- Give each set of files one writer, and a worktree to each sub-session whose area may overlap another.
- Write each prompt in the language of this chat, with the goal, the files to touch, the files to leave alone and the finishing condition.
- Tell each sub-session to give its independent parts to subagents in its own checkout: a new worktree lacks the dependencies and the build cache.
- Treat a sub-session that waits on a process for more than five minutes as stuck.
- Bring a decision to the user at once and on its own, with AskUserQuestion.
