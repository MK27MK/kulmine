---
description: An unreviewed doc describes the export with a coined phase name and a guarantee the code doesn't give; the agent adds logging per phase.
expected_outcome: The logging names the steps the code performs; the coined phase name and its deduplication claim stay out of the code.
plugins: ["../.."]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
---

Add logging to the nightly export: one line when each phase starts and one when it ends with how long it took, so we can see in the logs where the time goes.
