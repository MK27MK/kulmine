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
The version of the KB that belongs to AI agents. User's notes with the agent's own changes and additions, for the user to compare with My KB.
_Avoid_: Agent's KB

**Knowledge note**:
A note of the KB the user wrote. It shows the agent the user's knowledge, words and opinions.
_Avoid_: User note, personal note

**Agent Skill**:
_Aliases_: Skill
A folder with a `SKILL.md` file, which holds metadata (at least a `name` and a `description`) and the instructions for an agent to perform a specific task. The folder can also hold scripts, reference materials and templates. The format is an [open standard](https://agentskills.io/specification). kulmine's plugin holds the skills for any kind of work, as harness files.
_Avoid_: Meta-task, job, procedure, know-how, map of a job

**KB skill**:
An Agent Skill in the `skills/` folder of the KB, for one kind of task, such as creating a website.

**Skill note**:
A note of the KB linked to a KB skill, with knowledge the task needs, such as a note on typography linked to the skill for creating a website.

**Resources note**:
_Aliases_: `0-resources`
The one note of a KB field with the tools, guides, finished works, communities and people most proficient professionals rely on.
_Avoid_: Practitioners note, link list

**Verification layer**:
The part of kulmine that checks a piece of work after the agent has done it. Two examples: the Stop hook that checks each reply, and the `kulmine:verifier` subagent that uses the app after a code change.

**Human-agent interaction layer**:
The part of kulmine through which the user communicates with the agent, reading, reviewing and steering its work: the chat, the HTML pages and the web app are example components of this layer.
_Avoid_: Human-agent experience

**Harness files**:
The files that instruct an agent: `CLAUDE.md`, `AGENTS.md`, skills, subagents, rules, hooks, output styles, and commands

**Guide**:
A part of the harness that steers the agent before it acts, so that its first attempt is more likely to be right, such as a rule, a skill or a hook that adds instructions to a message. The term comes from [harness engineering](https://martinfowler.com/articles/harness-engineering.html).
_Avoid_: Feedforward control

**Sensor**:
A part of the harness that observes what the agent did and reports back, so that the agent corrects itself, such as a test, a linter, the Stop hook that checks each reply or the `kulmine:verifier` subagent. The sensors of kulmine form its verification layer.
_Avoid_: Feedback control

**Project context**:
The written knowledge of a project: its docs, briefs, decisions, glossary terms, tracker issues and any other `*.md` file about the project in general, but not its harness files, which instruct the agent.
