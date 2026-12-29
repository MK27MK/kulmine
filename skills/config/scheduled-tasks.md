# Scheduled tasks

A scheduled task starts a session at a set time, with nobody at the computer.

Create one when the user asks for it and `list_scheduled_tasks` shows none for the same work in the same project: call `create_scheduled_task` from a session in the folder of the work.

The prompt is one line that invokes one skill with its arguments, like `/shop:tidy orders`. Put every other instruction in the skill, along with the actions a run may take, because a prompt sits outside git's version history. `TASK001`

Leave `disable-model-invocation` out of that skill: in a scheduled run the agent itself starts it. `TASK004`

kulmine has three tasks of its own. After you create one, ask the user to set its permission mode to **Auto**, since nobody answers a permission request during a run.

| Work | Folder | Prompt | Time |
|---|---|---|---|
| Todo issues | the project | `/kulmine:implement-todos` | every night at 02:00 local time (`0 2 * * *`) |
| Maintenance | the main checkout of the project | `/kulmine:self-improvement maintenance` | every two days at 09:00 local time (`0 9 */2 * *`) |
| Answers to the user's comments | kulmine's checkout | `/kulmine:self-improvement Answer the comments I left in every project.` | every day |
