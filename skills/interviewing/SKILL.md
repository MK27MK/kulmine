---
name: interviewing
description: Use when you have two or more questions for the user, before implementing something ambiguous, and when the user asks to be interviewed.
---

# Interview

An interview ends when every part of the work is clear: its page is then the spec, with every decision, its reason and its author.

- Read the code, the git history, the docs and the user's knowledge base first, for the pitfalls unknown to the user: unwritten conventions, reverted attempts, half-done migrations.
- Ask only the questions this reading leaves open and people would really answer differently, first those that change the architecture most; decide the rest yourself.
- Ask on a page made with `kulmine:pages`, type `interview`, with its `kulmine.interview` component.
- Ask the questions the answers raise in a later round.
- List the user's decisions so far at the end of the page, below the open questions.
- Give each option its effect on the people who will use the result, a drawing when it is about a shape, a layout or a time window, and your recommendation.
