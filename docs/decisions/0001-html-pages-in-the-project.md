# HTML pages in the project and in the KB

Answers KMN-16 (Pages: keep them in the repo or in the vault?). The user reopened it with KMN-83 (Knowledge base (KB): manage your notes and the agent's without Obsidian), once kulmine's own KB screen could show HTML, and with KMN-109 (local mode: the pages go in a section git ignores).

## Decision

A page belongs with the thing it is about:

- A page about the project's work (a spec, a plan, a review) is an HTML file in the project, outside git, opened through kulmine's local web app. In a project with an issue tracker that file is a working copy in `.kulmine/pages/`, and the agent keeps the page in its issue. Without a tracker the page stays in `.kulmine/local/`.
- A page that teaches a field is born in the project too, and moves into the user's KB when they press "Keep in my KB" on the KB screen. It becomes a note written in HTML, in the folder they choose.

The KB screen lists the pages of every project under the user's notes, so both kinds are one search away. A single passage of a page can still become a markdown note.

## Options

| Place of the page | Readers who find it again | App that opens it |
|---|---|---|
| An artifact on claude.ai | Anyone with access to the link, on any device | A browser, online |
| The project | The next session, a subagent or a reviewer, beside the code the page is about | A browser on the computer that holds the project |
| The issue in a project with a tracker | Anyone who works on the issue, on any device | A browser, after a download |
| The KB | The user and the agent, from every project | The KB screen of kulmine's web app; [Obsidian opens no HTML](https://obsidian.md/help/file-formats) |

## Reasons

- Plans, specs and reviews are about one project, so the people and agents working on it look for them there: in the issue when the project has a tracker, beside the code otherwise.
- A page served by the local web app shows the user's notes, saves new ones and collects comments. An artifact on claude.ai can't reach the KB on the user's computer.
- The KB screen shows a page beside the markdown notes, and kulmine's search reads the words of both, so a page in the KB is as easy to find as a note.
- A page about the work goes out of date with the code it describes, while an explanation of a field stays true. Keeping only the second in the KB separates the two.

## Consequences

- To read a page on another device, the user needs the file itself.
- Without a tracker, a page written in a cloud session or in a worktree goes away with it.
- The pages an earlier version of kulmine put in `.kulmine/pages/` of a project without a tracker stay there, in git if the project committed them, and the web app lists both folders.
- A page kept in the KB leaves the project. Its id, a `<meta>` line in its head, ties it to its comments and replies, and its old address leads to the new one.
- The agent changes a kept page in its own version of the KB, and the user copies the change from the KB screen.
- Replies and comments stay on the computer where they were written, outside the page's file.
