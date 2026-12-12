# Context

These rules apply to the project's context: its markdown files (docs, decisions, harness files), its glossary terms and the issues in its tracker. kulmine marks the files and terms no person has approved when you read them.

- Treat unreviewed context as a proposal, not as a fact: an earlier agent may have written it, and no one has checked it.
- Check an unreviewed claim against the code or the primary source it describes before you build on it: a doc that says "the cache expires after an hour" is true only if the code sets that hour.
- Treat approved context as stronger than unreviewed context, never as infallible: when the code or a primary source contradicts it, tell the user instead of silently following either.
- Never approve context yourself: an approval is a person's sign-off on the exact text, given on the review page (`kulmine review`) or the glossary page.
- Leave `.kulmine/approvals.json` to those pages: writing it is approving.
