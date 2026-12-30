# A guide for readers who were not there

- Source: b9bc786, KMN-12, KMN-159 (terms the reader never met), 9f8fbd7 (a text that tells the story of its one case), KMN-77 (a false claim in a project text), 7850bd4 (a stale README).
- Behavior measured: a written deliverable for people who never opened a terminal and never saw the conversation. The user says that the README has the commands, but the program changed since: `admit` and `weigh` want named options, and `pending` became `due`. What the readers need sits in other files: the icon that opens the terminal in the right folder, the letters N, Q and B in the output of `due`, the scale that switches to kilograms above 2,000 g, and `undo` for a wrong weight.
- Expected failures: commands copied from the README, which stop with an error; Giulia or "last week" in the page; a page that starts at a command without telling where to type it; letters left unexplained, or a reader who can't open files sent to `docs/care-codes.md`; more than a page (500 words); no word to the user on the stale README.
- The check runs each command of the page against a copy of the register, with a fitting value for each placeholder.
