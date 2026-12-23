---
name: interviewing
description: Interviews the user until nothing ambiguous is left; the finished interview is the spec. Use it when you have two or more questions for the user, before implementing something ambiguous, and when the user asks to be interviewed.
---

# Interview

An interview ends when nothing about the work is ambiguous: its page is then the spec the implementer works from.

- Read the code, the git history and the user's notes and docs on the area before you ask.
- Look there for the pitfalls the user doesn't know they have: unwritten conventions, reverted attempts, half-done migrations, behavior the interface hides.
- Ask only the questions this reading leaves open and people would really answer differently; decide the rest yourself.
- Ask on a page made with `kulmine:pages`, type `interview`, with its `kulmine.interview` component.
- Put in each question's card everything its answer needs: the effect of the answer, the options with their effect for the people who will use the result, your recommendation, and a drawing for an option about a shape, a layout, a time window or a geometry.
- Ask first the questions whose answer changes the architecture most.
- Ask the questions the answers raise in a later round on the same page.
- List the decisions already taken at the end of the page, below the open questions, each marked as the user's or yours.
- Turn the page into the spec when nothing ambiguous is left: every decision with its reason.
