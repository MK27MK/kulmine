# One KB per user

Answers KMN-31 (Vault: user vault, project vault or both?).

## Decision

Each user connects one KB, their own, and kulmine reads it in every project. The main session, its subagents and the verifier all read that same KB. The knowledge of a team stays in the project context: docs, decisions, glossary, harness files and issues. A project has no KB.

## Options

| | One KB per user | One KB per project, in its repository | Both |
|---|---|---|---|
| The next project starts with the user's knowledge | Yes | No | Yes |
| The team shares the project's knowledge | Through the project context | Through git | Through git |
| Places that can hold the same fact about the project | One | Two | Two |
| Private notes stay private | Yes | Only if nobody writes them there | Only if everyone picks the right KB |

## Reasons

- The project context already does the job of a project KB: agents write it, people approve it on the Context screen and git shares it. The same facts in a second place would drift from the first.
- The KB tells the agent its user's knowledge and writing style. An explanation built on a shared KB would start from somebody else's knowledge.
- Claude Code splits its [memory](https://code.claude.com/docs/en/memory) the same way: one file follows a person across projects, another reaches the team through git.

## Consequences

- A note the team needs goes into the project context as a doc, a decision or a glossary term.
- A lesson for the agents of one project goes into its harness files.
- A cloud session learns the user's KB from the project's config, which is in git, so only a project with a single user names one there.
- kulmine's search reads the user's KB alone. A team that wants its docs found by the subject of each message, as notes are, first has to extend the search to them.
