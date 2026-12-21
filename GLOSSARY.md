# kulmine

The words kulmine's harness, docs and sessions use.

## Language

**Correction**:
Anything the user says or does to undo or redirect the agent's work: a message that rejects it, an interruption, a commit of theirs over the agent's text.
_Avoid_: Feedback, Complaint

**Verification**:
Every check a hook runs on the agent's work before it reaches the user: a code check, a model check or the `kulmine:verifier` subagent. A failed check sends the work back to the agent.

**Model check**:
A check of verification that a model runs with `claude -p` against rules in a `rules.md`, from the hook that also runs the code checks on the same text.
_Avoid_: Judge
