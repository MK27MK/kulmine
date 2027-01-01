# kulmine

<p align="center">
  <img src="docs/images/wanderer-above-the-sea-of-fog.jpg" alt="Wanderer above the Sea of Fog by Caspar David Friedrich: a man in a dark coat stands on a rocky summit, his back to the viewer, looking out over a sea of fog" width="420">
  <br>
  <sub><i>Wanderer above the Sea of Fog</i>, Caspar David Friedrich, c. 1818.</sub>
</p>

<blockquote>
  <dl>
    <dt><b>culmine</b> &nbsp;/ˈkul.mi.ne/&nbsp; <code>KOOL-mee-neh</code> &nbsp;<i>noun, masculine (Italian)</i></dt>
    <dd>1. The highest point of something physical; the summit, peak or top of a mountain or building.</dd>
    <dd>2. <i>Figurative.</i> The height or climax of something: the point of greatest intensity, success or perfection.</dd>
    <dd><sub>From Latin <i>culmen, culminis</i>, “top, summit, roof-ridge”; related to English <i>culminate</i>.</sub></dd>
  </dl>
</blockquote>

kulmine puts you on the summit: you hold the vision, Claude Code does the climbing.

It gets you there through the method of Thariq ([@trq212](https://x.com/trq212)), from the Claude Code team: *thin prompts, thick artifacts + context, thin skills*. The agent answers in short, well-formatted chat replies and puts everything long or interactive on an HTML page. It also drops the habits that drag you back down into the details: agreeing with you, asking you useless stuff, grading its own work.

- [Using Claude Code: the unreasonable effectiveness of HTML](https://claude.dev/blog/using-claude-code-the-unreasonable-effectiveness-of-html/)
- [The examples](https://thariqs.github.io/html-effectiveness/)

## Paradigm shift: your first climb

One person can now do the work of a dozen roles without having trained for any of them. The danger is doing it blind. Say you need a pricing page and have never touched marketing, design or billing.

You describe what you want, and `self-improvement` answers the way a pricing consultant would. It gives you the words you were missing, *anchoring*, *decoy tier*, *proration*, so your next prompt sounds like you've done this before. The idea comes from Felix Rieseberg's [How to be more ambitious](https://felixrieseberg.com/how-to-be-more-ambitious-a-tutorial-for-humans-with-models/). Each field of your KB has one `0-resources` note with the tools, guides, finished works, communities and people its professionals rely on, each opened before it is listed, with its use and the phase of the work it serves. You and the agent open that note first during the work.

The agent keeps a KB skill for each kind of task it learns, in the open [Agent Skills](https://agentskills.io) format, in the `skills` folder at the top of its branch, so any agent that reads the format can use it. For a task with several phases, like creating a website, each phase has its questions, its output and the decisions that are yours, and links the smaller KB skills it uses, such as copywriting, which other tasks use too. The decisions of each run stay in your project, in `.kulmine/runs/`, so the next session picks up where the last one stopped and asks you nothing twice.

Ask the agent to learn a skill together ("let's learn to make product photos") and it learns on your own work: it studies the finished works of professionals, practices, compares its versions with theirs and shows you the first one that holds up, with the discoveries behind each choice. When the result fails to convince you, it studies and practices again before the next version. The KB skill keeps the lesson: the choices with no single right answer, each with its deciding criterion.

Before an ambiguous piece of work, `scoping` defines the goal of the session with you. If the agent has two or more questions, they arrive as one page. Type `/kulmine:scoping no-questions` and it defines the goal itself, without questions. Three ways to lay out the tiers? `prototyping` draws all three and you click the one you want.

While it builds, the chat stays short: the result, followed by the link when there is a page, filed in its Linear issue by `config` (or in `.kulmine/local/`, which git ignores, if you don't use a tracker). The rules are in `rules/`, one file for each subject, or in the skill for one kind of work. A harness file (`CLAUDE.md`, a skill, a rule) gets the guide on harness files on its first edit of the session, and `self-improvement` reviews all of them together. The rules on judgment, solutions, your knowledge base, manual steps, replies, writing, names in code and commits go into the session up front. A few hooks block: two or more questions in the chat, a page without its terms, a scheduled task that does more than invoke a skill, and a write to your branch of the KB or to your approvals.

`kulmine:verifier` is an agent that gets your request but never the diff, starts the app and uses what you asked for. It runs when you ask for a check, and on each issue of an unattended run. It follows the project's `.claude/skills/verify/SKILL.md`. Without that skill it finds the app's start command on its own, and the setup proposes to write the skill.

Every change lands in a commit, and the commit leads back to its agent. The agent commits its own changes, on a new branch when you are on the default one. On your computer a git note names the session and the subagent behind each commit (`git log --notes=kulmine`), except for the commits of a quiet script or a background command. The commit message stays as written, and the notes stay on your computer. `kulmine blame FILE:LINE` goes from a line of code to its session, your request behind it and the command to reopen the session. It traces older commits too, for as long as Claude Code keeps the transcripts: 30 days, unless you raise `cleanupPeriodDays` in its settings.

"Manual steps" on the Architecture screen decides who merges, pushes and deploys the finished work. With "Adaptive", the default, the agent merges a small, tested change into the default branch on your computer, and gives you the command for every larger merge, push and deploy. With "Never" it takes those too, and with "Always" each one waits for you. The choice also holds for the nightly Todo run and for maintenance. Under every choice you keep the steps only you can take, the irreversible ones, the messages to other people and the steps Claude Code's permissions deny the agent.

A push to a public repository stops when it would publish personal data: a private email address, a secret, a path of your home folder, or a word from your own list, such as the name of a client or of another project. The check reads the files, the message, the author and the committer of every commit the push would publish, and names the commit, the file and the line to fix. Git itself runs it, from the repository's `pre-push` hook, so it holds for the pushes you type in a terminal too. The first session in a repository installs it there and keeps the hook the repository already has. Fill the list once with "Private names", in the setup on the Architecture screen: the form proposes the names of your private projects, and the list stays in `~/.config/kulmine/private-words.txt`, on your computer. A clean push says so in one line, a push to a private repository goes through unread, and `kulmine privacy allow CODE` lets a false alarm through. kulmine's own refs, the session notes among them, never reach a public repository, even with `--mirror`.

Project context no person approved (docs, decisions, issues, glossary terms) counts as a proposal, and the agent checks its claims against the code before building on them. You approve a whole section or one of its paragraphs, items or rows, compare it with the text you approved before, or leave a comment for the agent in kulmine's web app (`kulmine review`, or ask the agent to open the file). Harness files get the same review.

`/kulmine:maintenance` keeps all of it true while the code moves on. It checks the docs, decisions, glossary, harness files and issues against the code and commits the fixes on a branch, which it merges itself or leaves to you by your choice on manual steps. It checks the issues that wait for your review too, and commits the fixes of their docs on their own branches. With a KB connected it also restructures the notes in AI KB, so a search finds each subject in one place, for you to take with one click. In your other projects it moves the text of each `CLAUDE.md` into its `AGENTS.md`, on a branch `agents-md` for you to merge, and leaves alone the files you or a session are changing. It deletes the branches of merged work, on your computer and on GitHub, and their worktrees after a week without use, and lists the command that brings each one back within 30 days. It asks you nothing: it settles by itself the fate of a branch nobody merged and the rule against a mistake the agent keeps making, and lists them on one page with the other changes. Type `/kulmine:config maintenance` once in the Claude desktop app, and it runs by itself every two days while the app is open.

All of it lives in one app on your computer, with your projects in the sidebar. The **Open kulmine** button above the prompt opens the app on the project of the session, and so does `kulmine open` in a terminal. Beside it the row proposes the next step of the setup, until you have taken or skipped them all, then any part your project gives a reason for, such as a threat model once the code has a login. The **Comment** button opens a field for a comment on the agent's last reply, on an earlier one or on the passage you selected: the agent gets no message, and its turn goes on. Another button counts your comments on the project, from the app and from its sessions, and puts the request to answer them in your prompt box. The answers to your comments on a session appear in the row until you mark them as read. Two menus hold the project's choices on the agent's work, from your next message on: **Steps**, who merges, pushes and deploys, and **Work on**, whether it commits on a branch, in a worktree or on main.

A project joins the sidebar the first time you open it, or when you press **+** and choose its folder. The button at the top left of the window, or the `[` key, hides the sidebar. The cross beside a project takes it out of the sidebar and leaves its files where they are.

The app opens in your browser. On macOS it can have a window of its own, where each page opens in a tab and ⌘1 to ⌘9 switch between projects:

```bash
kulmine app
```

The command builds the desktop app on your computer with the Command Line Tools for Xcode and puts it in `/Applications`, where Spotlight finds it like any other app. From then on **Open kulmine** and `kulmine open` open it instead of the browser, unless you set the `BROWSER` environment variable. The first time, macOS asks you to let kulmine read the folders that hold your projects.

The desktop app follows every update of kulmine by itself:

- An app that is closed updates when you open it, in about ten seconds.
- In an app that is open, a new version of a screen loads where you were, once it has no unsaved text and no open panel, such as **Comments**.
- When the app itself changed, it asks you to restart as you come back to it, then reopens your projects and pages. After **Later**, the restart waits in the **kulmine** menu.

The dock, in the middle at the bottom of the window, leads to the four sections of the project:

- **Pages** shows the project's kulmine pages as cards, which you open, pin before the others, rename or delete.
- **Context** holds the project context (docs, decisions and every other markdown file outside the harness files) in a folder tree on the left and the open file on the right, for you to approve, comment on or delete. The glossary is one of them, with its terms to approve, add, edit and delete. One search covers files, sections and terms, and the Search tab (⇧⌘F) lists every passage of their text with the words you type. One press closes or opens all the folders.
- **KB** is your knowledge base (KB), the folder of notes you and the agent share.
- **Architecture** holds your project's harness files in the same tree on the left, with the open file on the right. Its map shows the layers of kulmine, each file at its part and at the moment of a session in which it acts, and has [the switches](#switches) that disable them. The Rules view of the map lists the rules the hooks hold the agent to, each with an id, as a linter does: which hook checks it and whether it is on in your project. The Setup view lists the parts to set up, each with its state and its button. Open a harness file to approve it, compare it with the text you approved, comment on it, disable a part or delete the file.

Connect the KB once with `kulmine kb connect`, which offers the folders Obsidian has opened, or from the app. Any folder of markdown notes works, and Obsidian can still open it. kulmine reads every note in it, which `self-improvement` builds on before it explains something, except the folders you exclude, like health records or a diary (`kulmine kb exclude FOLDER`, or from the app). A self-improvement page links each technical term to your note on it: hover to read and edit the note, follow its links to other notes and go back, save it into the KB, or keep the note the agent proposes when you have none.

With no time for a passage of a page (a paragraph, a section, a table row, a definition), mark it for later: the For later panel, on every page and on the Pages screen, searches all your marks and takes you from one to the next. Save any passage as a note too: the note editor opens with its text in Markdown and a link back to the page, you choose the title and the folder, and under an existing title the passage goes at the end of that note.

The KB works as an [LLM wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) whose notes you write yourself. On each of your messages a hook searches it (`kulmine kb search`) and hands the agent the notes it calls for. When you ask for a task, the KB skill for it comes first, with only the notes your message names; each session also starts with the list of the KB skills, so the agent finds the right one when your message puts the task in other words. When you ask for an explanation, your notes on the concept come first, so the agent builds on them in your words. The agent never writes into your branch of the KB: it proposes on a page each note you would learn by writing, and you save it. It keeps its own branch, `ai`, in the AI copy, a git worktree beside the KB: there it keeps its KB skills up to date, restructures and links the notes, one commit per change, without asking, and it brings in your latest notes before each piece of work (`kulmine kb ai path`). The hook reads your knowledge from your branch only, and lists the agent's own notes on each message apart, as weaker than yours. Each note you save from a page lands in `.kulmine/log.md` (`kulmine kb log`), and `kulmine kb lint [FOLDER]` lists the stubs and the links to notes you have yet to write.

The KB screen is where you write your notes, My KB, and compare them with the agent's version, AI KB. Several notes stay open side by side in tiles, laid out by [Dragon](https://github.com/MK27MK/dragon): drag a note from the tree to a side of the open one, or ⌘-click it, then drag a tile by its bar and resize the gaps. The next visit opens the same tiles. One tree holds both, each note once, arranged by the folders of either, and one press closes or opens all its folders. The path over a note leads to each of its folders. ⌘F finds and replaces words in the open note, and the Search tab beside the tree (⇧⌘F) lists every passage of your notes with the words you type, except in private notes. A mark on a note says how the two versions differ: in the text, in the name, in the folder, in the links, in the summary and aliases, or because only one KB has it. A renamed note or folder shows its old and new name, and a moved one its old and new folder. An open note shows the two versions side by side, both editable, and an arrow copies a passage, a name or a folder either way. "Copy all to My KB" takes every change of the agent in one click and keeps your latest edits. "Ignore" hides a difference until one side changes again. Every change has an undo. Select some words of either version to comment on them: the agent gets the comment with the note and the words, and answers in its thread. The comments stay on your computer, outside the KB and its git history, and a private note takes none.

- **Ids.** A line `id:` in each note's properties keeps the two versions together when you or the agent rename or move them. `kulmine kb ids`, or a button on the screen, gives one to every note in a single commit you can revert; new notes get theirs by themselves.
- **Notes.** The editor shows markdown as you write it, with math, callouts, pasted images, embedded PDF and HTML pages, `[[` completion and LaTeX snippets in the format of Obsidian's Latex Suite, taken from its settings the first time. A rename or a move updates the links to the note.
- **Pages.** The pages of every project sit under the notes. "Move to My KB" moves the ones that teach a field into a folder of yours, with their comments.
- **Private folders.** You read and write there the folders you exclude, while no session of the agent opens them.
- **Backup.** While the app is open it commits your notes at the interval you choose, takes the ones you changed on another computer and pushes yours, in place of the Obsidian Git plugin.

Each correction you make teaches the agent. A correction is a comment on a page, a note of the KB, a section, a term, a screen or a reply in a session, a change to a note of AI KB, a glossary term you rewrite, a page you rename or delete, a markdown file you delete, an instruction you turn off, or an objection in the chat. After each change in the web app, a small field beside it asks you the reason: write it, or ignore it and carry on. The agent answers your comments in their threads when you ask it to, and `/kulmine:maintenance` reads the rest: it groups the corrections with the same cause and fixes the instruction behind them, so you make each one once. `kulmine corrections` lists the open ones.

The agent learns from its mistakes too. Show it the same task done badly and done well, as two branches or two commits, and `self-improvement` finds the causes in the sessions behind the bad one and writes the KB skill that avoids them. Two fresh agents then redo the task, one with the skill and one without, and only the lines that made the difference stay.

For the rest of the climb there's `researching` (primary sources), `domain-modeling` (a `GLOSSARY.md` with its own interactive page), `wait-what` (for a reply that didn't land), `handoff` (the brief for the next session, without what its instructions already say), `implement-todos` (your Todo issues in Linear, done several at a time while you are away, each merged or on a branch for you to review), `critique` (an honest opinion on your last idea), `orchestrate` (jobs too big for one agent) and `generalize-to-kulmine` (a feature your task needs, built into your clone of kulmine in the background for every project). The first three are adapted from Matt Pocock's [skills](https://github.com/mattpocock/skills). You start `wait-what`, `critique`, `orchestrate` and `generalize-to-kulmine` yourself, as in `/kulmine:critique`. `implement-todos` starts when you or a scheduled task asks for it, and the agent starts the others when they fit.

## Installation

You need Claude Code, `git` and `python3` ≥ 3.9.

```bash
claude plugin marketplace add MK27MK/kulmine
```

```bash
claude plugin install kulmine@kulmine
```

Add `--scope local` for a single project. Update: `claude plugin update kulmine@kulmine`.

In a new session, follow the step above the prompt or type `/kulmine:config`. `kulmine open 'architecture#setup'` and `kulmine setup` show every part this project can use.

Skills alone, for other agents: `npx skills add MK27MK/kulmine`.

To contribute: [CONTRIBUTING.md](CONTRIBUTING.md).

## Configuration

The Architecture screen holds the parts to set up and the switches. Claude runs the `kulmine` commands of this page when you ask. To type them in your own terminal, link the plugin's `bin/kulmine` into your `PATH`.

The project's choices are in `.kulmine/config.json` at the root of the repository, for its worktrees too. You can write it by hand, and every key is optional:

```json
{
  "language": {"tracker": "en", "work": "en", "chat": "adaptive"},
  "tracker": {"kind": "linear", "team": "ENG", "workspace": "acme"},
  "settings": {"manual_steps": "never", "commits": "off"},
  "reviews": "project",
  "setup": {"skipped": ["glossary"]}
}
```

- `language` takes a language code for the issues (`tracker`), for code, docs, commits and pull requests (`work`), and for the chat and the pages (`chat`). `adaptive` follows your last message.
- `tracker` names your Linear team and its workspace. After you write the team, `kulmine linear` signs in from a terminal and fills in the workspace, for [a Linear user of the agent's own or for yours](skills/config/linear-configuration.md).
- `settings` holds who takes the [manual steps](rules/manual-steps.md) (`manual_steps`: `never`, `adaptive` or `always`), where the agent [commits](rules/git.md) (`work_place`: `branch`, `worktree` or `main`) and your choice on each [switch](#switches), `on` or `off`.
- `reviews` set to `project` keeps the approvals, the comments on files and the disabled parts in `.kulmine/`, for a team to share in git. Without it they are [in your KB](#your-reviews-and-comments).
- `setup.skipped` holds the project's parts kulmine no longer proposes. The skipped parts of your own, such as the KB, are in `~/.config/kulmine/config.json`.

The environment variable `KULMINE_STYLE=off` turns off, in every project, the guides and the behaviors on the style of the work.

### Switches

On the Architecture screen each file of kulmine has a switch, and so do its part and its layer. "Disable all" and "Enable all" change everything. The card beside a switch says what you lose when you turn it off and from when a press counts, and every change has an undo. On a touch screen the first tap opens the card and the next one changes the switch.

| Kind of file | A change counts |
|---|---|
| Hook | From the next time it would run. A text it gave at the start of a session stays in the open ones |
| Guide | From your next message |
| Skill, subagent, file inside a skill | Off from the next use, on from your next message. The agent may go on following a text it has already read |
| Mod | Within 20 seconds |
| Push check | From the next push |

The changes reach open sessions too. The closest choice wins: a file follows its own switch, else the one of its part, of its layer, of everything. A group you enable again brings its files back as they were, so one you had disabled by itself stays off.

Three protections stay on when you disable a group: the block on edits to My KB, the one on approvals and the check for personal data in pushes. Disable each with its own switch. Two hooks have no switch: the one that loads the guides and the one that holds back a disabled skill, which carry out your choices.

By hand, the key of a switch under `settings` is `all`, the `key` of a layer or a part in [app/architecture.json](app/architecture.json), or the path of the file:

```json
{"settings": {"all": "off", "part:pages": "on", "skills/critique/SKILL.md": "on"}}
```

### Your reviews and comments

With a KB under git, kulmine keeps your approvals, comments, disabled parts, corrections and replies on pages there, for every project, so a public repository shows none of them. They are on a branch of their own, `kulmine`, apart from your notes, and go to the KB's GitHub repository at each change, if it is private. Your other computers and your cloud sessions read them there, and changes made in two places are joined. The pages themselves stay in the project.

What a project already had moves by itself the first time kulmine reads it: commit the removal of `.kulmine/approvals.json` and `.kulmine/disabled.json`. Without a KB they stay in the project, and the rest in `~/.local/state/kulmine-app`.

```bash
kulmine records sync
```

prints the folder with this project's records, or the reason why GitHub doesn't get them.

### Project files

Your direction for a project lives in three files at its root: `PRODUCT.md` (vision, priorities, scope), `DESIGN.md` (visual identity and interface rules, in the [format of Google Labs](https://github.com/google-labs-code/design.md)) and `SECURITY.md` (threat model). After the setup, state a change ("from now on speed comes before new features") and the agent updates the file it belongs to. Claude Code's own imports and path rules load the files, so they work in cloud sessions and without kulmine.

The `Scale` section of `PRODUCT.md` says how much to build ahead of growth. Without it the agent prefers solutions that last, or MVPs in a project with `"solutions": "mvp"` under `settings`.

## Cloud sessions

Claude Code sessions in the cloud don't load the plugins installed on your computer, so without this they run without kulmine. A project that wants kulmine there keeps a copy of it in `vendor/kulmine`, and a GitHub Actions workflow keeps that copy current and registers its hooks in the project's `.claude/settings.json`, active only in cloud sessions (locally the plugin does the job).

Type `/kulmine:config cloud` in a session on your computer, and Claude takes these steps with you.

```bash
git subtree add --prefix vendor/kulmine https://github.com/MK27MK/kulmine.git main --squash
```

```bash
mkdir -p .github/workflows && cp vendor/kulmine/hooks/vendor/consumer-workflow.yml .github/workflows/kulmine.yml
```

Commit and push to `main`, then run the `kulmine` workflow once from the Actions tab. From then on it updates `vendor/kulmine` every day and pushes the commit to `main` on its own.

To give those sessions your KB, keep the KB in a GitHub repository and name it in the project's `.kulmine/config.json`:

```json
{"kb": {"repository": "you/notes"}}
```

The file is in git, so name your KB only in a project you work on alone: a teammate's session would look for your notes too.

Then give the [Claude GitHub App](https://github.com/apps/claude/installations/select_target) access to that repository, so the agent can save its notes there, and send the agent's branch to it once, from your computer:

```bash
kulmine kb ai sync
```

Claude then prepares the cloud environment, and you approve it with a button. For the Linear credential, `kulmine cloud secret` walks you through the form and puts each field's text on your clipboard, with the secret hidden. The credential stays outside the sessions: the agent can only use it. A test session then checks that kulmine, Linear and your KB answer.

Start each session on the project alone: a session opened on several repositories loads no project hooks, and kulmine stays off. At its start the agent attaches the KB's repository, and kulmine clones the notes beside the project, without the attachments and the folders you excluded, and connects them. If the agent doesn't attach it, ask it to clone the repository into the session.

Your approvals, comments and corrections come with the KB, so the agent can work on them in the cloud too. The pages stay on your computer, and their comments say so.

Every commit the agent makes on `ai` goes to GitHub at once, from the cloud and from your computer, so the two never drift apart. Your own branch is only read.
