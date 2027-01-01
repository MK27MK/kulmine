---
name: generalize-to-kulmine
description: Builds a feature you need in your current task into kulmine, for every project, in the background while you go on with the task.
argument-hint: "[feature to generalize] [model] [effort]"
disable-model-invocation: true
---

# Generalize to kulmine

The user needs this feature to go on with their task, and wants it in kulmine for every project:

$ARGUMENTS

Give it to a background subagent and go on with their task. Set its model or effort only if the user named one. It works in kulmine's checkout, where `~/.claude/skills/kulmine` points. kulmine is public, so keep the user's project out of it.

Starting this skill is the user's request to merge the feature into the local `main` once the tests pass. Then tell them how to use it in one sentence, at the end of a reply on their task.
