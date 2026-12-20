---
name: interviewing
description: Interviews the user until nothing ambiguous is left; the finished interview is the spec. Use it when you have two or more questions for the user, before implementing something ambiguous, and when the user asks to be interviewed.
---

# Interview

An interview ends when nothing about the work is ambiguous: its page is then the spec the implementer works from.

- Read the code, the git history and the user's notes and docs on the area before you ask.
- Look there for the pitfalls the user doesn't know they have: unwritten conventions, reverted attempts, half-done migrations, behavior the interface hides.
- Ask only the questions the code and the history leave open.
- Ask on a page made with the `kulmine:pages` skill, type `interview`, and show the questions with its `kulmine.interview` component, one at a time.
- Ask a question only when people would really pick different answers; decide the rest yourself and tell the user.
- Put in each question's card everything its answer needs: the effect of the answer, the options with their effect for the people who will use the result, your recommendation, and a drawing for an option about a shape, a layout, a time window or a geometry.
- Ask first the questions whose answer changes the architecture most.
- Ask the questions the answers raise in a later round on the same page.
- Turn the page into the spec when nothing ambiguous is left: the decisions with their reasons and the implementation prompt.
