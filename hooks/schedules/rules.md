# Scheduled tasks

- `TASK001` Make the prompt of a scheduled task the invocation of one skill with its arguments, on one line, like `/shop:tidy orders`: instructions in a prompt escape git and the next update of the skill.
- `TASK002` Put every other instruction in the skill, along with the actions its runs may take: a scheduled run takes only those its task asks for.
- `TASK003` Write the skill first when none does the job.
- `TASK004` Leave `disable-model-invocation` out of that skill: the agent itself starts it in a scheduled run.
