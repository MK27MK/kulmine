---
name: prototyping
description: Shows the user the options instead of describing them - side-by-side alternatives, a brainstorm of interventions, a clickable mockup or a throwaway editor - in an HTML page where they choose with option buttons and controls. Use it when there are several ways to do something, when the user will only know what they want by seeing it, before building a UI, and when some data is easier to edit than to describe (sorting, triaging, configuring, tuning).
---

# Prototyping

A page with `kulmine:pages`, type `prototype`, built without editing the project's files. Pick the form:

- **Alternatives**: 3-4 truly different options on the same data, each with its main idea in one sentence and keep/drop option buttons.
- **Brainstorm**: 8-10 interventions found in the code, from cheapest to most ambitious, each with the file where it originates and an option button to say whether it convinces.
- **Clickable mockup**: the clickable interface, with the variants to toggle and the A/B questions below.
- **Throwaway editor**: an interface made for that data (drag, toggle, adjust) that sends only what changed with `kulmine.put`.

## Fidelity

When the prototype shows an interface of the project, existing or new:

- Build it from the project's real code: its components, styles, design tokens, fonts and icons, bundled into the page from the source, never redrawn by hand. A hand-drawn copy looks nothing like the product, so the user's choice on it says nothing about the product.
- Express each variant as a change to that code (a prop, a CSS rule, a swapped component), so the chosen variant is the diff to apply.
- Fill it with the project's real data (fixtures, a store, a saved API response) when there is some; invent data only when there is none.
- Before opening the prototype for the user, compare a screenshot of the prototype with one of the running app, and fix every difference that is not part of a variant.
