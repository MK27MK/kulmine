---
name: generalize-to-kulmine
description: Builds a feature you need in your current task into kulmine, for every project, in a background subagent while you go on with the task.
argument-hint: "[feature to generalize] [model] [effort]"
disable-model-invocation: true
---

# Generalize to kulmine

The user needs a feature to go on with their current task, and wants it in kulmine because other projects would use it too. The feature, with the model and the effort if they named them, or else the one they last asked for in this conversation:

$ARGUMENTS

## Subagent

Give the feature to one background subagent, with the model and the effort the user named, and go on with their task here. When the task can't wait for the feature, get its result by hand this once.

The subagent doesn't see this conversation. Put in its prompt the need behind the feature, the case that raised it as one example among many, and the path of kulmine's checkout (where `~/.claude/skills/kulmine` points), whose `AGENTS.md` it reads first. kulmine is public: describe the case without names, data or paths of the user's project.

It works in a worktree of the checkout, on a branch of its own. Starting this skill is the user's request to merge that branch into the local `main` once the tests pass, so that they can use the feature at once. The push stays with them.

## Delivery

When the subagent ends, use the feature in the task yourself if it applies. Tell the user in one or two sentences, at the end of your next reply, how to use it, with `/reload-plugins` if this session needs it to load the feature, and the push command. If the branch isn't merged, give the reason and the merge command instead.
