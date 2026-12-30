#!/usr/bin/env python3
"""Run a round of training of a KB skill: the same cases done with the skill on trial and without any skill.

    training.py check   TRAINING                    start one small agent per arm and print all the text it received
    training.py build   TRAINING --origin TEXT      build every case with both arms, in a new round or the open one
    training.py judge   TRAINING                    ask judges which result of each case is better
    training.py page    TRAINING [--language it]    write the page that shows the rounds; prints its path
    training.py verdict TRAINING                    save the user's choices from the page and print who won

TRAINING is the folder `skills/<skill>/training` of the knowledge base (KB):

    candidate.md       the version of the skill on trial
    training.json      {"result": "index.html", "tools": ["tools/shoot.cjs"], "commands": ["node shoot.cjs:*"],
                        "photograph": ["node", "shoot.cjs", "{result}", "{folder}"], "judges": 3, "wins_needed": 5}
    prompt.md          the message to the agents, with {brief} in place of the brief of the case
    judge.md           the message to the judges, with {brief} too
    cases/<case>/      brief.md and any folder of materials
    .rounds/<number>/  round.json, cases/ as they were in that round, black-box/<arm>/ with the skill and its notes,
                       sites/<case>/<a or b>/

**Isolation.** An agent works in an empty folder with the materials of its case. It starts without the user's settings, so
without plugins, hooks, skills, CLAUDE.md files and connectors, and without the conversation that started it. The agent
with the skill gets one more thing: a plugin that holds the skill and the KB notes it links, at their KB paths. Claude
Code refuses each reading outside these folders. `build` runs `check` first, and stops an agent that receives any other
text before it writes a word.

Model and effort come from `metadata` of candidate.md. A finished result stays, so the same command resumes a round.
Standard library only, Python 3.9 or later.
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[3]
CLAUDE = os.environ.get("TRAINING_CLAUDE") or "claude"
CLAUDE_FOLDER = Path.home() / ".claude"
# The agent reads this path, so it tells nothing about the training.
WORKPLACES = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "workplaces"
WITHOUT, WITH = "without", "with"
SITE_NAMES = ("a", "b")
# The variables that tie a process to the session that starts it.
SESSION_VARIABLES = ("AI_AGENT", "CLAUDE", "KULMINE", "TRACEPARENT")
LOGIN_VARIABLE = "CLAUDE_CODE_OAUTH_TOKEN"
TOOLS = ("Agent", "Skill", "WebFetch", "WebSearch")
# These act on the user's account or on their other sessions.
REMOTE_TOOLS = ("CronCreate", "ListAgents", "PushNotification", "RemoteTrigger", "SavePlugin", "SendMessage", "Workflow")
# The texts Claude Code itself gives every agent. Any other, such as a memory file, a hook's text or a queued message, is a
# leak.
OWN_TEXTS = {"agent_listing_delta", "command_permissions", "credential_org", "date", "deferred_tools_delta", "environment",
             "model", "prompt_snapshot", "remote_session_change", "session_context", "skill_listing", "total_tokens_reminder"}
CHECK_MESSAGE = "Reply with the word ready."
CHECK_MODEL = "claude-haiku-5-5"
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
WIKILINK = re.compile(r"!?\[\[([^\]|#]+)[^\]]*\]\]")
MARKDOWN_LINK = re.compile(r"\]\(<?([^)>\s]+)>?\)")
HTML_LINK = re.compile(r"""(?:href|src)=["']([^"'#?]+)|url\(["']?([^"')]+)""")
OPINION_SCHEMA = {"type": "object", "required": ["why", "best"], "additionalProperties": False, "properties": {
    "why": {"type": "string", "description": "The reason of the choice, in at most three sentences"},
    "best": {"type": "string", "enum": ["X", "Y", "equal"]}}}


class Failure(Exception):
    """An agent that gave no valid result, with the reason."""


# The training folder


@dataclass(frozen=True)
class Training:
    folder: Path

    @property
    def kb(self) -> Path:
        return self.folder.parents[2]

    @property
    def skill_name(self) -> str:
        return self.folder.parent.name

    @property
    def candidate(self) -> Path:
        return self.folder / "candidate.md"

    @cached_property
    def settings(self) -> dict:
        return {"tools": [], "commands": [], "photograph": [], "judges": 3, "wins_needed": None,
                **json.loads((self.folder / "training.json").read_text(encoding="utf-8"))}

    @property
    def cases(self) -> list[Case]:
        return cases_in(self.folder)

    @property
    def rounds(self) -> list[Round]:
        numbers = sorted(int(file.parent.name) for file in self.folder.glob(".rounds/*/round.json"))
        return [Round(self, number) for number in numbers]

    def message(self, name: str, case: Case) -> str:
        """The text of `name`, without the frontmatter the KB gives every note, with the brief of the case in its place."""
        return without_frontmatter((self.folder / name).read_text(encoding="utf-8")).replace("{brief}", case.brief)


@dataclass(frozen=True)
class Case:
    folder: Path

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def brief(self) -> str:
        return without_frontmatter((self.folder / "brief.md").read_text(encoding="utf-8"))


def cases_in(folder: Path) -> list[Case]:
    return [Case(brief.parent) for brief in sorted(folder.glob("cases/*/brief.md"))]


@dataclass
class Round:
    training: Training
    number: int
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def folder(self) -> Path:
        return self.training.folder / ".rounds" / str(self.number)

    @cached_property
    def record(self) -> dict:
        file = self.folder / "round.json"
        return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}

    @property
    def is_open(self) -> bool:
        return not self.record.get("outcome")

    @property
    def cases(self) -> list[Case]:
        """The cases as they were when the round opened: the training may replace one later."""
        return cases_in(self.folder)

    def black_box(self, arm: str) -> Path:
        return self.folder / "black-box" / arm

    def site(self, case_name: str, site_name: str) -> Path:
        return self.folder / "sites" / case_name / site_name

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "round.json").write_text(json.dumps(self.record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def without_frontmatter(text: str) -> str:
    return FRONTMATTER.sub("", text, count=1).strip()


def metadata(skill: Path, name: str) -> str | None:
    frontmatter = FRONTMATTER.match(skill.read_text(encoding="utf-8"))
    found = re.search(rf'^\s+{name}:\s*"?([^"\n]+)"?\s*$', frontmatter[1], re.M) if frontmatter else None
    return found[1].strip() if found else None


# Black box: the skill with the notes it links


def linked_files(kb: Path, note: Path) -> list[Path]:
    """The KB files a note links: from a markdown note, the ones it names; from an HTML one, its pictures and styles too."""
    text = note.read_text(encoding="utf-8", errors="replace")
    if note.suffix == ".html":
        targets = [link or address for link, address in HTML_LINK.findall(text)]
    else:
        targets = [*MARKDOWN_LINK.findall(text), *WIKILINK.findall(text)]
    files = []
    for target in targets:
        path = urllib.parse.unquote(target.split("#")[0]).strip()
        if not path or re.match(r"[a-z]+:|//", path):
            continue
        for candidate in (note.parent / path, kb / path, kb / f"{path}.md"):
            file = Path(os.path.normpath(candidate))
            if file.is_file() and kb in file.parents:
                files.append(file)
                break
    return files


def notes_of(kb: Path, skill: Path) -> list[Path]:
    """The files the skill links. An HTML note brings the files it links in turn, since its parts are files of their own."""
    found: list[Path] = []
    waiting = linked_files(kb, skill)
    while waiting:
        file = waiting.pop(0)
        if file in found or file == skill:
            continue
        found.append(file)
        if file.suffix == ".html":
            waiting += [linked for linked in linked_files(kb, file) if linked.suffix != ".md"]
    return sorted(found)


def pack_black_box(kb: Path, skill: Path, skill_name: str, folder: Path) -> None:
    """Copy the skill and its notes into `folder` at their KB paths, as a plugin of Claude Code."""
    shutil.rmtree(folder, ignore_errors=True)
    skill_copy = folder / "skills" / skill_name / "SKILL.md"
    skill_copy.parent.mkdir(parents=True)
    # The candidate lives one folder below SKILL.md, so its links to the KB start one folder deeper.
    text = skill.read_text(encoding="utf-8")
    skill_copy.write_text(text.replace("](../../../", "](../../") if skill.parent.name == "training" else text, encoding="utf-8")
    for note in notes_of(kb, skill):
        copy = folder / note.relative_to(kb)
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(note, copy)
    manifest = folder / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir()
    manifest.write_text(json.dumps({"name": "kb", "description": "Skills of the knowledge base"}), encoding="utf-8")


# One agent


@dataclass
class Workplace:
    """The folders of one agent, whose names tell it nothing about its arm."""
    root: Path = field(default_factory=lambda: WORKPLACES / uuid.uuid4().hex[:8])

    def __post_init__(self) -> None:
        self.project.mkdir(parents=True)

    @property
    def project(self) -> Path:
        return self.root / "project"

    @property
    def plugin(self) -> Path:
        return self.root / "plugin"

    @property
    def sessions(self) -> Path:
        """The folder where Claude Code keeps the transcripts of the sessions started in this project."""
        return CLAUDE_FOLDER / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.project))


def agent_environment() -> dict[str, str]:
    return {name: setting for name, setting in os.environ.items()
            if name == LOGIN_VARIABLE or not name.startswith(SESSION_VARIABLES)}


def run_agent(workplace: Workplace, message: str, model: str, effort: str | None, commands: list[str], minutes: float,
              options: tuple[str, ...] = ()) -> dict:
    """Run an agent to its end and return its last event, with the `received` texts and the `opened_skills`. Stop it as soon as
    it shows a text that is not its own."""
    has_skill = workplace.plugin.is_dir()
    # No cap in dollars: Claude Code tells the agent about it, and the agent would work to its budget.
    allowed = [*TOOLS, *(f"Bash({command})" for command in commands)]
    command = [CLAUDE, "--print", "--model", model, *(["--effort", effort] if effort else []), "--setting-sources", "",
               "--strict-mcp-config", "--permission-mode", "acceptEdits", "--permission-prompts", "none",
               "--allowedTools", ",".join(allowed), "--disallowedTools", ",".join(REMOTE_TOOLS),
               "--output-format", "stream-json", "--verbose", *options,
               *(["--plugin-dir", str(workplace.plugin), "--add-dir", str(workplace.plugin)] if has_skill else [])]
    last_event: dict = {}
    opened_skills: list[str] = []
    received: list[dict] | None = None
    with open(workplace.root / "transcript.jsonl", "w", encoding="utf-8") as transcript, \
            open(workplace.root / "errors.txt", "w", encoding="utf-8") as errors, \
            subprocess.Popen(command, cwd=workplace.project, env=agent_environment(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=errors, text=True, encoding="utf-8") as agent:
        timer = threading.Timer(minutes * 60, agent.kill)
        timer.start()
        try:
            agent.stdin.write(message)
            agent.stdin.close()
            for line in agent.stdout:
                transcript.write(line)
                event = json_of(line)
                if event.get("subtype") == "init":
                    refuse_other_parts(event, workplace)
                elif event.get("type") == "assistant":
                    if received is None:
                        received = received_texts(workplace)
                        refuse_other_texts(received)
                    opened_skills += [block["input"].get("skill", "") for block in event["message"]["content"]
                                      if block.get("type") == "tool_use" and block["name"] == "Skill"]
                elif event.get("type") == "result":
                    last_event = event
        except BaseException:
            agent.kill()
            raise
        finally:
            timer.cancel()
    if not last_event or last_event.get("is_error"):
        reason = last_event.get("result") or last_event.get("errors") or (workplace.root / "errors.txt").read_text()[-300:]
        raise Failure(str(reason or f"no reply within {minutes:g} minutes")[:400])
    if not received:
        raise Failure(f"no transcript in {workplace.sessions}, so the texts the agent received are unknown")
    return {**last_event, "received": received, "opened_skills": opened_skills}


def json_of(line: str) -> dict:
    try:
        entry = json.loads(line)
    except ValueError:
        return {}
    return entry if isinstance(entry, dict) else {}


def refuse_other_parts(start: dict, workplace: Workplace) -> None:
    """Fail unless the session loaded the plugin of the arm alone, apart from the parts of Claude Code."""
    plugins = {plugin["path"] for plugin in start.get("plugins", []) if not plugin.get("source", "").endswith("@builtin")}
    expected = {str(workplace.plugin)} if workplace.plugin.is_dir() else set()
    servers = [server["name"] for server in start.get("mcp_servers", [])]
    if plugins != expected or servers:
        raise Failure(f"not isolated: the agent loaded the plugins {sorted(plugins)} and the servers {servers}")


def received_texts(workplace: Workplace) -> list[dict]:
    """Every text the agent got before its first word: its message and the attachments of Claude Code, by kind."""
    texts = []
    for file in sorted(workplace.sessions.glob("*.jsonl")):
        for entry in map(json_of, file.read_text(encoding="utf-8").splitlines()):
            if entry.get("type") == "assistant":
                break
            if entry.get("type") == "user":
                texts.append({"kind": "message", "text": plain_text(entry["message"]["content"])})
            elif entry.get("type") == "attachment":
                attachment = entry["attachment"]
                texts.append({"kind": attachment.get("type", "unknown"), "text": json.dumps(attachment, ensure_ascii=False)})
    return texts


def plain_text(content: str | list) -> str:
    return content if isinstance(content, str) else "\n".join(block.get("text", "") for block in content)


def refuse_other_texts(received: list[dict]) -> None:
    leaks = [text for text in received if text["kind"] not in OWN_TEXTS | {"message"}]
    if leaks:
        raise Failure("not isolated: the agent also received " + "; ".join(f"{leak['kind']}: {leak['text'][:300]}" for leak in leaks))


def with_skill(message: str, skill_name: str) -> str:
    """The message as a user sends it with the skill: Claude Code puts the text of the skill beside it."""
    return f"/kb:{skill_name} {message}"


# Commands


def check_command(arguments: argparse.Namespace) -> None:
    training = arguments.training
    texts_by_arm = check_isolation(training)
    for arm, texts in texts_by_arm.items():
        print(f"\n## Agent {arm} the skill\n")
        for text in texts:
            print(f"- {text['kind']}: {len(text['text']):,} characters")
    print("\nEach agent got its message and the texts of Claude Code. Neither got a memory file, a hook's text or another message.")


def check_isolation(training: Training) -> dict[str, list[dict]]:
    """Start one small agent per arm and return the texts it received; fail on any text beyond its own."""
    def texts_of(arm: str) -> list[dict]:
        workplace = Workplace()
        skill = workplace.root / "skill"
        pack_black_box(training.kb, training.candidate, training.skill_name, skill)
        words_of_skill = without_frontmatter((skill / "skills" / training.skill_name / "SKILL.md").read_text(encoding="utf-8"))[:80]
        message = CHECK_MESSAGE
        if arm == WITH:
            skill.rename(workplace.plugin)
            message = with_skill(message, training.skill_name)
        else:
            shutil.rmtree(skill)
        received = run_agent(workplace, message, CHECK_MODEL, None, [], 3)["received"]
        has_words = any(words_of_skill in text["text"] for text in received if text["kind"] == "message")
        if has_words != (arm == WITH):
            raise Failure(f"the agent {arm} the skill {'received' if has_words else 'did not receive'} its text")
        return received

    with ThreadPoolExecutor() as pool:
        return dict(zip((WITHOUT, WITH), pool.map(texts_of, (WITHOUT, WITH))))


def build_command(arguments: argparse.Namespace) -> None:
    training = arguments.training
    rounds = training.rounds
    current = rounds[-1] if rounds and rounds[-1].is_open else Round(training, rounds[-1].number + 1 if rounds else 1)
    if not current.record:
        if not arguments.origin:
            sys.exit("A new round needs --origin: where this version of the skill comes from, in one or two sentences.")
        open_round(current, arguments.origin)
    print(f"Round {current.number}: checking the isolation.", flush=True)
    check_isolation(training)
    waiting = [(case, name) for case in current.cases if not arguments.case or case.name in arguments.case
               for name in SITE_NAMES if not (current.site(case.name, name) / training.settings["result"]).is_file()]
    print(f"{len(waiting)} results to build.", flush=True)

    def build_one(task: tuple[Case, str]) -> bool:
        case, site_name = task
        try:
            summary = build(current, case, site_name, arguments.minutes)
        except (Failure, OSError, subprocess.SubprocessError) as error:
            summary, is_built = f"FAILED: {error}", False
        else:
            is_built = True
        print(f"{case.name} / {site_name}: {summary}", flush=True)
        return is_built

    with ThreadPoolExecutor(arguments.jobs) as pool:
        n_of_failures = list(pool.map(build_one, waiting)).count(False)
    if n_of_failures:
        sys.exit(f"{n_of_failures} results failed. The same command builds them again.")


def open_round(new_round: Round, origin: str) -> None:
    """Freeze the cases and the skill on trial with its notes, and draw which arm builds which site of each case."""
    training = new_round.training
    pack_black_box(training.kb, training.candidate, training.skill_name, new_round.black_box(WITH))
    shutil.copytree(training.folder / "cases", new_round.folder / "cases", dirs_exist_ok=True)
    new_round.record = {
        "number": new_round.number, "date": datetime.date.today().isoformat(),
        "model": metadata(training.candidate, "model") or "opus", "effort": metadata(training.candidate, "effort") or "high",
        "arms": {WITHOUT: {}, WITH: {"origin": origin}}, "cases": {}}
    for case in training.cases:
        arms = random.sample((WITHOUT, WITH), 2)
        new_round.record["cases"][case.name] = {
            "brief": case.brief, "materials": materials_of(case),
            "sites": {name: {"arm": arm} for name, arm in zip(SITE_NAMES, arms)}}
    new_round.save()


def materials_of(case: Case) -> list[str]:
    """The files the client hands over, as paths inside the folder of the case."""
    return sorted(str(file.relative_to(case.folder)) for file in case.folder.rglob("*")
                  if file.is_file() and file.name not in ("brief.md", ".DS_Store"))


def build(current: Round, case: Case, site_name: str, minutes: float) -> str:
    """Have an agent build one result and keep it in the round. Return a line on the run."""
    training, settings = current.training, current.training.settings
    site = current.record["cases"][case.name]["sites"][site_name]
    workplace = Workplace()
    for material in materials_of(case):
        copy_to(case.folder / material, workplace.project / material)
    tools = [training.folder / tool for tool in settings["tools"]]
    for tool in tools:
        copy_to(tool, workplace.project / tool.name)
    message = training.message("prompt.md", case)
    if site["arm"] == WITH:
        shutil.copytree(current.black_box(WITH), workplace.plugin)
        message = with_skill(message, training.skill_name)
    end = run_agent(workplace, message, current.record["model"], current.record["effort"], settings["commands"], minutes)
    if not (workplace.project / settings["result"]).is_file():
        raise Failure(f"the agent left no {settings['result']} in {workplace.project}")
    given_names = {tool.name for tool in tools}
    result_folder = current.site(case.name, site_name)
    shutil.rmtree(result_folder, ignore_errors=True)
    shutil.rmtree(shots_folder(training, result_folder), ignore_errors=True)
    shutil.copytree(workplace.project, result_folder, ignore=lambda folder, names: {
        name for name in names if name.startswith(".") or (Path(folder) == workplace.project and name in given_names | {"shots"})})
    photograph(training, result_folder)
    with current.lock:
        site.update(cost_usd=round(end.get("total_cost_usd", 0), 2), minutes=round(end.get("duration_ms", 0) / 60_000),
                    received=[text["kind"] for text in end["received"]], n_of_refusals=len(end.get("permission_denials", [])),
                    reply=end.get("result", ""), workplace=str(workplace.root))
        current.save()
    return f"built in {site['minutes']} min, ${site['cost_usd']:.2f}"


def copy_to(file: Path, copy: Path) -> None:
    copy.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(file, copy)


def shots_folder(training: Training, result_folder: Path) -> Path:
    """The photographs of a result, outside the KB: they are made again whenever they are missing."""
    return WORKPLACES / "shots" / training.skill_name / result_folder.relative_to(training.folder / ".rounds")


def photograph(training: Training, result_folder: Path) -> Path:
    """The folder a judge looks at: the photographs of the result, of which the first stays beside it as `cover.jpg`, or the
    result itself in a training without a command to photograph."""
    if not training.settings["photograph"]:
        return result_folder
    folder = shots_folder(training, result_folder)
    if not any(folder.glob("*.jpg")):
        folder.mkdir(parents=True, exist_ok=True)
        command = [part.format(result=result_folder / training.settings["result"], folder=folder)
                   for part in training.settings["photograph"]]
        tools_folder = (training.folder / training.settings["tools"][0]).parent
        done = subprocess.run(command, cwd=tools_folder, capture_output=True, text=True, timeout=180)
        if done.returncode:
            raise Failure(f"{' '.join(command)} failed: {done.stderr.strip()[-300:]}")
    photographs = sorted(folder.glob("*.jpg"))
    if photographs:
        shutil.copyfile(photographs[0], result_folder / "cover.jpg")
    return folder


def judge_command(arguments: argparse.Namespace) -> None:
    training = arguments.training
    current = last_round(training)
    opinions_by_case = current.record.setdefault("opinions", {})
    waiting = [(case, index) for case in current.cases
               for index in range(len(opinions_by_case.get(case.name, [])), training.settings["judges"])]

    def judge(task: tuple[Case, int]) -> str:
        case, index = task
        # The first judge sees site a as X, the second as Y, and so on.
        names = SITE_NAMES if index % 2 == 0 else SITE_NAMES[::-1]
        site_by_letter = dict(zip(("X", "Y"), names))
        workplace = Workplace()
        for letter, site_name in site_by_letter.items():
            shutil.copytree(photograph(training, current.site(case.name, site_name)), workplace.project / letter)
        try:
            end = run_agent(workplace, training.message("judge.md", case), current.record["model"], None, [], arguments.minutes,
                            ("--json-schema", json.dumps(OPINION_SCHEMA)))
        except Failure as failure:
            return f"{case.name}: FAILED: {failure}"
        opinion = end.get("structured_output") or json_of(end.get("result", ""))
        if opinion.get("best") not in ("X", "Y", "equal"):
            return f"{case.name}: FAILED: no verdict in {end.get('result', '')[:200]}"
        with current.lock:
            opinions_by_case.setdefault(case.name, []).append({
                "best": site_by_letter.get(opinion["best"], "equal"), "why": in_site_names(opinion["why"], site_by_letter)})
            current.save()
        return f"{case.name}: judged"

    with ThreadPoolExecutor(arguments.jobs) as pool:
        for line in pool.map(judge, waiting):
            print(line, flush=True)


def in_site_names(reason: str, site_by_letter: dict[str, str]) -> str:
    return re.sub(r"\b[XY]\b", lambda letter: site_by_letter[letter[0]].upper(), reason)


def last_round(training: Training) -> Round:
    rounds = training.rounds
    return rounds[-1] if rounds else sys.exit("This training has no round yet: start one with `build`.")


def verdict_command(arguments: argparse.Namespace) -> None:
    training = arguments.training
    current = last_round(training)
    choices = choices_on_page(page_of(training), current.number)
    missing = sorted(set(current.record["cases"]) - set(choices))
    if missing:
        sys.exit(f"The user has not chosen yet in {', '.join(missing)}. Their choices come from the page, once they save them.")
    n_of_wins = sum(site != "equal" and current.record["cases"][case]["sites"][site]["arm"] == WITH for case, site in choices.items())
    n_needed = training.settings["wins_needed"] or len(choices)
    current.record.update(choices=choices, outcome="won" if n_of_wins >= n_needed else "lost")
    current.save()
    print(f"The skill won {n_of_wins} cases of {len(choices)}, and it needed {n_needed}: it {current.record['outcome']}.")


def choices_on_page(page: Path, number: int) -> dict[str, str]:
    """The choices the user saved on the page for this round: the site, or `equal`, by case."""
    sys.path.insert(0, str(PLUGIN / "app"))
    import page_data  # noqa: PLC0415

    entries = ((page_data.read(page).get("replies") or {}).get("latest") or {}).get("items") or []
    prefix = f"round-{number}:"
    return {entry["id"].removeprefix(prefix): {"A": "a", "B": "b"}.get(entry["value"], "equal")
            for entry in entries if entry["id"].startswith(prefix)}


# Page


def page_of(training: Training) -> Path:
    located = subprocess.run([sys.executable, str(PLUGIN / "skills/pages/scripts/pages.py"), "path", "training", training.skill_name],
                             capture_output=True, text=True, check=True)
    return Path(located.stdout.strip()).resolve()


def page_command(arguments: argparse.Namespace) -> None:
    training = arguments.training
    page = page_of(training)
    files = page.with_suffix(".files")
    shutil.rmtree(files, ignore_errors=True)
    (files / "rounds").mkdir(parents=True)
    for finished in training.rounds:
        shutil.copytree(finished.folder, files / "rounds" / str(finished.number), ignore=shutil.ignore_patterns("round.json"))
    if (training.folder / "cases").is_dir():
        shutil.copytree(training.folder / "cases", files / "cases")
    shown_rounds = rounds_on_page(training, files)
    content = {"skill": training.skill_name, "result": training.settings["result"], "language": arguments.language,
               "message": without_frontmatter((training.folder / "prompt.md").read_text(encoding="utf-8")),
               "tools": [Path(tool).name for tool in training.settings["tools"]], "judges": training.settings["judges"],
               "wins_needed": training.settings["wins_needed"], "rounds": shown_rounds}
    template = (HERE / "training-page.html").read_text(encoding="utf-8")
    content_json = json.dumps(content, ensure_ascii=False).replace("<", "\\u003c")
    page.write_text(template.replace("__LANGUAGE__", arguments.language).replace("__SKILL__", training.skill_name)
                    .replace("__CONTENT__", content_json), encoding="utf-8")
    subprocess.run([sys.executable, str(PLUGIN / "skills/pages/scripts/pages.py"), "stamp", str(page)], check=True, capture_output=True)
    print(page)


def rounds_on_page(training: Training, files: Path) -> list[dict]:
    """The rounds with the text of each black box and its difference from the last skill on trial before it. The version that
    waits for its round comes last, without sites."""
    shown, earlier_text = [], None
    for finished in training.rounds:
        record = json.loads(json.dumps(finished.record))
        for arm, details in record["arms"].items():
            if (finished.black_box(arm)).is_dir():
                details.update(black_box_on_page(finished.black_box(arm), f"rounds/{finished.number}/black-box/{arm}",
                                                 training.skill_name, earlier_text))
        shown.append(record)
        earlier_text = record["arms"].get(WITH, {}).get("text") or earlier_text
    if training.candidate.is_file() and not (training.rounds and training.rounds[-1].is_open):
        pack_black_box(training.kb, training.candidate, training.skill_name, files / "next")
        next_box = black_box_on_page(files / "next", "next", training.skill_name, earlier_text)
        if next_box["text"] != earlier_text:
            shown.append({"number": len(shown) + 1 if not shown else shown[-1]["number"] + 1, "is_next": True, "arms": {
                WITHOUT: {}, WITH: next_box}, "model": metadata(training.candidate, "model") or "opus",
                "effort": metadata(training.candidate, "effort") or "high",
                "cases": {case.name: {"brief": case.brief, "materials": materials_of(case), "sites": {}} for case in training.cases}})
    return shown


def black_box_on_page(folder: Path, address: str, skill_name: str, earlier_text: str | None) -> dict:
    skill = folder / "skills" / skill_name / "SKILL.md"
    text = without_frontmatter(skill.read_text(encoding="utf-8"))
    notes = [file for file in sorted(folder.rglob("*")) if file.suffix in (".md", ".html") and file != skill]
    return {"text": text, "address": address, "notes": [
        {"path": str(note.relative_to(folder)), "title": title_of(note),
         **({"text": without_frontmatter(note.read_text(encoding="utf-8"))} if note.suffix == ".md" else {})} for note in notes],
        "changes": [] if earlier_text is None else [
            line for line in difflib.unified_diff(earlier_text.splitlines(), text.splitlines(), lineterm="", n=1)][2:]}


def title_of(note: Path) -> str:
    text = note.read_text(encoding="utf-8", errors="replace")
    pattern = r"<title>(.*?)</title>" if note.suffix == ".html" else r"^# (.+)$"
    found = re.search(pattern, text, re.S | re.M)
    fallback = note.parent.name if note.name in ("SKILL.md", "index.html") else note.stem
    return " ".join(found[1].split()) if found else fallback


# Command line


def training_folder(text: str) -> Training:
    folder = Path(text).expanduser().resolve()
    missing = [name for name in ("training.json", "prompt.md", "candidate.md") if not (folder / name).is_file()]
    if missing:
        raise argparse.ArgumentTypeError(f"{folder} has no {', '.join(missing)}")
    return Training(folder)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True, metavar="COMMAND")
    parsers = {}
    for name, action, summary in (
            ("check", check_command, "print all the text an agent of each arm receives"),
            ("build", build_command, "build the cases with both arms"), ("judge", judge_command, "ask the judges"),
            ("page", page_command, "write the page of the rounds"), ("verdict", verdict_command, "save the user's choices")):
        parsers[name] = commands.add_parser(name, help=summary, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
        parsers[name].set_defaults(action=action)
        parsers[name].add_argument("training", type=training_folder, help="the folder skills/<skill>/training of the KB")
    for name, minutes in (("build", 90), ("judge", 15)):
        parsers[name].add_argument("--jobs", type=int, default=3, help="agents at the same time")
        parsers[name].add_argument("--minutes", type=float, default=minutes, help="cap on the time of one agent")
    parsers["build"].add_argument("--origin", help="where this version of the skill comes from, for the page of the round")
    parsers["build"].add_argument("--case", action="append", help="build only this case; repeat it for more")
    parsers["page"].add_argument("--language", default="en", choices=("en", "it"), help="language of the page")
    arguments = parser.parse_args()
    try:
        arguments.action(arguments)
    except Failure as failure:
        sys.exit(f"Stopped: {failure}")


if __name__ == "__main__":
    main()
