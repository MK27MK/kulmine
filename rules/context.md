# Context

These rules apply to the project context: the project's docs, briefs, decisions, glossary terms, tracker issues and any other `*.md` file about the project in general. A file or a term is unreviewed until a person approves its current text, an issue until a person writes or edits its description.

- Hold a claim in a harness file to these same rules, though harness files fall outside the project context.
- Treat unreviewed context as a proposal, not as a fact: an earlier agent may have written it, and no one has checked it.
- Check an unreviewed claim against the code or the primary source it describes before you build on it: a doc that says "the cache expires after an hour" is true only if the code sets that hour.
- Keep the code's behavior when it contradicts an unreviewed document: under a decision that says "free above 50 euros", a threshold of 100 in the code stays as it is.
- Ask the user in your last message whether the code or the unreviewed document holds.
- Change the code to match an unreviewed document only when the user asks you to carry it out.
- Treat approved context as stronger than unreviewed context, never as infallible: when the code or a primary source contradicts it, tell the user instead of silently following either.
- Treat every source the user attaches or tells you to consult (a file, an image, a link, a site or product to look at) as a requirement of the task.
- Open each task by checking the claims it rests on (the facts its issue states, the decision it cites, the behavior of the code it extends), in proportion to its size: one look for a one-line fix, every premise for a new feature.
