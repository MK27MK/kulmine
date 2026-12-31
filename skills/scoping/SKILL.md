---
name: scoping
description: Use before implementing something ambiguous, when you have two or more questions for the user, and when the user asks to scope a piece of work, to align on it or to be interviewed. The argument no-questions settles the scope without asking the user anything.
argument-hint: "[no-questions] [work]"
---

# Scoping

Scoping aligns you with the user before the work starts, so that you both expect the same result. It ends with the scope: the goal, the expected result, what stays out, and every decision with its reason and its author, the user or you.

Settle each point from the project sources, and decide yourself the ones on which people would hardly differ. Questions are optional: ask only about the points left, and when none is left, state the scope and go on with the work the user asked for. Write a scope too long for the chat on a page made with `kulmine:pages`, type `spec`.

## No questions

Arguments of this call: `$ARGUMENTS`

With `no-questions` among them, ask the user nothing, in the chat or on a page, until this work ends. Take the option you would have recommended for each point left. List each of these decisions in the message that ends your turn, even past its length limit, with the alternative you discarded, so that the user can correct it.

## Interview

Ask on a page made with `kulmine:pages`, type `interview`, with its `kulmine.interview` component. Give each option its effect on the people who will use the result, and name the one you recommend. Ask the questions the answers raise in a later round, and list the user's decisions so far at the end of the page, below the open questions. When every part of the work is clear, the page becomes the scope.
