# Learned procedures live in the KB as skills

Answers KMN-147 (Glossary: definitions of user notes and skill notes) and the user's comment that asked for this decision.

## Decision

An agent keeps the way to carry out a kind of task as a skill in the open [Agent Skills format](https://agentskills.io/specification), inside the user's knowledge base (KB). The glossary calls it a [KB skill](../../GLOSSARY.md).

- Each KB skill is a folder in `skills/`, at the top of the KB, with a `SKILL.md`: `skills/create-website/SKILL.md`.
- Its text links its skill notes, the KB's notes with the knowledge the task needs.
- Its `description` holds only the "Use when" sentence, such as "Use when creating or redoing a website."
- The id, the aliases and the author sit under `metadata`, the format's place for a client's own fields.
- The words meta-task, job, procedure and know-how no longer name it.

## Options

| | Notes in a format of kulmine's own (`meta-task/`) | Skills in the KB | Skills in `~/.claude/skills` |
|---|---|---|---|
| Agents know the format already | No | Yes | Yes |
| Other tools can use the files | No | Yes | Yes |
| They link the user's notes, and the user's notes link them | Yes | Yes | No |
| The user compares and copies them on the KB screen | Yes | Yes | No |
| They reach cloud sessions with the KB | Yes | Yes | No |
| Claude Code lists them by itself | No | No | Yes |

## Reasons

- A note with a name, a line on when to use it and instructions to read on demand is a skill. The earlier format repeated the standard under names no agent had met.
- The standard leaves open the place of the skills. In the KB they stay beside the knowledge they rest on.
- A short description costs little in each session. The content of the note is one read away.

## Consequences

- kulmine does the part of a client the standard describes: `hooks/kb/show_kb_skills.py` lists the KB skills with their paths when a session starts, and the agent opens one by reading its file. The Skill tool and the `/` menu of Claude Code leave them out.
- The skills in kulmine's plugin (`skills/` in its repository) are harness files. They serve any kind of work, while a KB skill serves one kind of task of one user.
- Every KB skill has the file name `SKILL.md`. A link to one gives its path and a name to show: `[[skills/create-website/SKILL|create website]]`.
- The KB screen shows a `SKILL.md` as a note with the skill's name. The skill's folder has a row of its own only when it holds other files.
- A rename on that screen changes the folder, the `name` field and the links. A delete, or a copy to the other side, takes the whole folder.
- A KB skill stays in `skills/`, the one folder the agent looks in. A note the user moves beside the skills becomes one.
- `kulmine kb ai skills` moves the notes of `meta-task/` in the agent's branch. kulmine reads a KB that still has that folder.
- The state file of a run, one execution of a task with several phases, sits in the project's `.kulmine/runs/`. kulmine reads the files in `.kulmine/jobs/` too.
