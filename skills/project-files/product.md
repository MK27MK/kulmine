# PRODUCT.md

Keep it to a page or two, since every session loads it whole. Use these headings, in this order:

```markdown
# Product

## Vision

### Destination

### Target user

### Milestone

### Out of scope

## Ranking

## Scale
```

- **Destination:** the product at its full success, and its difference from the tools people use today.
- **Target user:** one kind of person, with their skills and the job they want done.
- **Milestone:** the one result that ranks the current work, with a test for reaching it. A destination alone settles no choice between two tasks.
- **Out of scope:** the features the project refuses and the ones it defers, each with its reason. Each line saves the agent from designing for a feature nobody will build.
- **Ranking:** the priorities in a numbered list, the winner of a conflict above the loser. Two priorities without an order contradict each other the first time they meet. Add an example conflict to a priority when the user or the sources give one.
- **Scale:** the amount to build ahead of growth.

## Scale

Write the section in the project's own words, anywhere between "build only today's need" and "build for the final size". Three facts make it precise:

- the size (users, records, requests, teams) to judge a design against;
- the part of that size to build today;
- the event to wait for before building the rest.

An example for the ordering site of a bakery:

```markdown
## Scale

Judge a design against a hundred bakeries, and build the version one bakery needs. A choice that would force us to
rewrite the orders later is wrong today: each order carries the ID of its bakery from the first day. Accounts for several
bakeries wait for the second paying one, and a queue for the emails waits for a day with a thousand orders.
```

- Ask the user about two or three real choices of the project (a table's key, a cache, a plugin system).
- Write the rule their answers share.
- Keep the heading `Scale` and at most 2,000 characters under it: kulmine hands the section to every agent in place of its own rules on solutions, also to the subagents that start without `CLAUDE.md`.

### An earlier choice of MVP

A project with `settings.solutions` at `mvp` in the `.kulmine/config.json` of its main checkout has chosen the rules in [mvp.md](mvp.md), which hold until the section exists.

- Start the section from those rules.
- Ask the user for the three facts.
- Leave the `solutions` key until the section is on the default branch, then delete it: every worktree reads that one file, and a worktree without the section would lose the user's choice.
