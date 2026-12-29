---
name: orchestrate
description: Use when a large task should run in parallel sub-sessions while this one stays free to answer the user.
disable-model-invocation: true
---

# Orchestrate

Leave the reading, the edits and the tests to a few sub-sessions, each on a self-contained part. Give each set of files one writer, and a worktree to each sub-session whose area may overlap another.

Write each prompt in the language of this chat. A new worktree lacks the dependencies and the build cache.

Bring a decision to the user at once and on its own, with AskUserQuestion.
