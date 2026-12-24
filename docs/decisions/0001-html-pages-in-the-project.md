# HTML pages in the project

Answers KMN-16 (Pages: keep them in the repo or in the vault?).

## Decision

A kulmine page is an HTML file in the project's `.kulmine/pages/`, opened through kulmine's local web app. In a project with an issue tracker that file is a working copy outside git, and the agent keeps a work page (a spec, a plan, a review) in its issue. Any part of a page the user wants to keep for good becomes a note in their KB.

## Options

| Place of the page | Readers who find it again | App that opens it |
|---|---|---|
| An artifact on claude.ai | Anyone with access to the link, on any device | A browser, online |
| The project | The next session, a subagent or a reviewer, beside the code the page is about | A browser on the computer that holds the project |
| The issue in a project with a tracker | Anyone who works on the issue, on any device | A browser, after a download |
| The KB | The user, from every project | A browser: HTML is not among the [formats Obsidian opens](https://obsidian.md/help/file-formats) |

## Reasons

- Plans, specs and reviews are about one project, so the people and agents working on it look for them there: in the issue when the project has a tracker, beside the code otherwise.
- A page served by the local web app shows the user's notes, saves new ones and collects comments. An artifact on claude.ai can't reach the KB on the user's computer.
- The KB is made of markdown notes, for Obsidian and for kulmine's search. A page stored there would be invisible to both.
- A page goes out of date with the code it describes, while a note about a field stays true. Saving a passage as a note separates the two.

## Consequences

- To read a page on another device, the user needs the file itself.
- A page that explains a field stays in the project where the user asked for it. Its notes follow the user to every project.
- Replies and comments stay on the computer where they were written, outside the page's file.
