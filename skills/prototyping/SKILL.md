---
name: prototyping
description: Shows the user the options instead of describing them, so they see each one, try it and choose. Use it when there are several ways to do something or the user will only know the right one by seeing it (alternatives, a mockup, a brainstorm of ideas), before building a UI, and when data is easier to edit than to describe (sorting, triaging, configuring, tuning).
---

# Prototyping

The user decides by seeing and trying, so give the decision the form that shows it best: options side by side, an interface to click through, ideas to keep or drop, an editor made for the data.

- Build it on a page with `kulmine:pages`, type `prototype`, without editing the project's files.
- Make the options differ in their main idea, each said in one sentence.
- Show the options on the same data, so the idea is the only difference.
- Take the ideas for improving a project from its code, each with the file behind it, from the cheapest to the most ambitious.

## An interface of the project, existing or new

- Bundle the project's own components, styles, design tokens, fonts and icons into the page: on a copy redrawn by hand, the user's choice says nothing about the product.
- Express each variant as a change to that code (a prop, a CSS rule, a swapped component), so the chosen variant is the diff to apply.
- Fill it with the project's real data (fixtures, a store, a saved API response); invent data only when there is none.
- Before you open it for the user, compare its screenshot with one of the running app and fix every difference outside the variants.
