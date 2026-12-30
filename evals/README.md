# Evals

`bench.py` compares variants of kulmine on the same cases, run by real agents. It tests a change by the method of [measured changes](../skills/self-improvement/measured-changes.md). [log.md](log.md) keeps the verdicts.

## Cases

`cases/work/` is open, `cases/heldout/` stays unread. A case is a folder:

| File | Content |
|---|---|
| `prompt.md` | the user's message |
| `followup.md` | optional: a second message |
| `case.md` | the source correction, the right behavior, the expected failure |
| `setup.sh` | builds the project in the folder it is given |
| `check.py` | `check.py PROJECT RUN` prints JSON, one boolean per check: `core_…` for right work, `pref_…` for taste |
| `rubric.md` | optional: the measure for the pairwise `judge` |
| `proof/*.sh` | right and wrong solutions; the `# fails:` line names the core checks that must fail |

Prove the checks with `python3 evals/cases/work/prove.py`, and the same for `heldout`. Some need Node or Chrome.

## Comparison

Results go to a folder outside every repository. The agent sees its path, so don't name it after a test.

```bash
python3 evals/bench.py run --out ~/.cache/w1 --cases evals/cases/work \
  --arm main=ref:main --arm new=ref:HEAD --arm none --repeats 2 --model claude-haiku-5-5
python3 evals/bench.py report --out ~/.cache/w1 --base main
```

`ref:` takes a commit, `NAME=FOLDER` a plugin folder with its uncommitted changes, a bare `NAME` no plugin. `--case` picks cases, and `--max-total-usd` (default 5) stops new runs. `probe` shows the parts of each plugin that act.

## Report

Read "Difference from base": `Solved` is the share of runs that pass every core check, paired by case, with a 95% interval and the cases won, lost and tied. With under 10 cases the interval is too narrow. "Reply, characters" is the length of the final reply without its code blocks: compare it when a change touches the rules on replies. "Checks" names the failures. Technical failures count nowhere, and the same `run` repeats them.

## Isolation

Each run has its own home, temporary folder, project and plugin copy without `evals/`. The user's plugins, settings, tokens and notes are absent, and a run that loads another plugin fails. The shell is not sandboxed.

## Distortions

Headless runs have no user to answer a question or a permission prompt, and no app interface. Remote tools are blocked. Runs in parallel share the API, so minutes are rough.

## Cost

One run costs about 0.01 to 0.03 dollars on Haiku and 0.3 to 0.7 on Opus. `--max-usd` caps it at 0.5: raise it to 3 on Opus, or it stops good runs.
