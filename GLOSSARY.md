# kulmine

The words kulmine's harness, docs and sessions use.

## Language

**Self-improvement layer**:
The part of kulmine that makes the user and the agent better session after session: the KB keeps the knowledge of both, and past mistakes improve kulmine's own harness files.

**Knowledge Base**:
_Aliases_: KB
The notes the user and the agent share across sessions: the user's own, and the agent's branch of them. The KB acts as a second brain for both, allowing agents to be truly stateful.
_Avoid_: Vault

**My KB**:
The user's own version of the KB: the notes only the user writes.
_Avoid_: Your KB

**AI KB**:
The agent's version of the KB: the user's notes with the agent's own changes and additions, for the user to compare with My KB.
_Avoid_: Agent's KB

**Meta-task**:
The procedure for carrying out a task. When the task is to create a website, the meta-task is your way of creating it. Often, there is no single "right" way to perform a meta-task.
_Avoid_: Subtask

**Resources note**:
_Aliases_: `0-resources`
The one note of a KB field with the tools, guides, finished works, communities and people its professionals rely on.
_Avoid_: Practitioners note, link list

**Verification layer**:
The part of kulmine that checks a piece of work after the agent has done it. Two examples: the Stop hook that checks each reply, and the `kulmine:verifier` subagent that uses the app after a code change.

**Human-agent interaction layer**:
The part of kulmine through which the user communicates with the agent, reading, reviewing and steering its work: the chat, the HTML pages and the web app are example components of this layer.
_Avoid_: Human-agent experience

**Harness files**:
The files that instruct an agent: `CLAUDE.md`, `AGENTS.md`, skills, subagents, rules, hooks, output styles, and commands

**Project context**:
The written knowledge of a project: its docs, briefs, decisions, glossary terms, tracker issues and any other `*.md` file about the project in general, but not its harness files, which instruct the agent.
