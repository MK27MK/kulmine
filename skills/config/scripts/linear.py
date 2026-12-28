#!/usr/bin/env python3
"""Connect a project to its own Linear workspace, so each project reaches its workspace and no other.

    kulmine linear [--root DIR] [--me | --agent]
                                  ask for this workspace's credential if it has none yet (or when --me or --agent
                                  asks to switch), check it against the team in .kulmine/config.json, keep it in
                                  ~/.config/kulmine/linear.json, and write the project's MCP server
                                  `linear-<workspace>` into .mcp.json and its approval into .claude/settings.json

    --agent   the agent acts as its own Linear user, an OAuth app with client credentials, so Linear tells the
              issues and comments it writes from yours (the default for a new workspace)
    --me      the agent acts in Linear as you, with a personal API key

The claude.ai Linear connector, and an OAuth sign-in to https://mcp.linear.app/mcp, hold one workspace for every
project. A personal API key or an app token belongs to one workspace, and the server sends it as its `Authorization`
header through `headersHelper`, so every project talks to its own workspace and the credential never enters a committed
file or the environment of a session. The helper is `linear_headers.py`, which this command copies next to the
credentials. It serves both identities, so each person who clones the project picks their own. Restart the project's
sessions afterwards: MCP servers load at session start.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Collection
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pages" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "hooks"))
import json_layout  # noqa: E402
import linear_headers  # noqa: E402
import pages  # noqa: E402
import settings  # noqa: E402

MCP_URL = "https://mcp.linear.app/mcp"
API_URL = "https://api.linear.app/graphql"
QUERY = "{ organization { urlKey } teams(first: 250) { nodes { key name } } }"
# The copy next to the credentials runs wherever kulmine is installed.
HELPER = 'python3 "$HOME/.config/kulmine/linear_headers.py" {workspace}'
# Linear's form for a new OAuth app, filled in as its docs on app manifests describe. The form requires a redirect address, and
# kulmine never uses it.
NEW_APP_URL = "https://linear.app/settings/api/applications/new?" + urllib.parse.urlencode({
    "oauth.client_name": "kulmine", "display.description": "The user your coding agent signs its issues and comments with.",
    "developer.name": "kulmine", "oauth.client_uri": "https://github.com/MK27MK/kulmine",
    "oauth.redirect_uris": "http://localhost", "oauth.grant_types": ("authorization_code", "client_credentials"),
}, doseq=True)
NEW_KEY_URL = "https://linear.app/settings/account/security"
AUTHORSHIP = """query($id: String!) { issue(id: $id) { identifier creator { app } botActor { type }
  history(first: 100) { nodes { updatedDescription descriptionUpdatedBy { app } actor { app } } } } }"""
PROGRESS = """query($id: String!) { viewer { id } issue(id: $id) { identifier startedAt state { type }
  team { states(first: 250) { nodes { id name type } } }
  comments(last: 100) { nodes { createdAt user { id } botActor { type } } } } }"""


def project_root(start: Path) -> Path:
    """The folder with the project's configuration, from a folder inside the project or from a worktree. A repository that
    keeps the file out of git has it only in the main checkout."""
    root = settings.project(start)
    if (root / settings.CONFIG).is_file():
        return root
    return settings.main_checkout(str(start)) or start


def server_name(workspace: str) -> str:
    return f"linear-{workspace}"


def stored_keys() -> dict:
    return linear_headers.read_keys()


def read_secret(prompt: str) -> str:
    """Read a secret from the terminal, echoing one `*` per character so the user sees the paste landed."""
    if not sys.stdin.isatty():
        return getpass.getpass(prompt)
    sys.stdout.write(prompt)
    sys.stdout.flush()
    characters: list[str] = []
    keys = terminal_characters()
    try:
        for character in keys:
            if character in ("\r", "\n", "\x04", "\x1a"):
                break
            if character == "\x03":
                raise KeyboardInterrupt
            if character in ("\x7f", "\b"):
                if characters:
                    characters.pop()
                    sys.stdout.write("\b \b")
            elif character.isprintable():
                characters.append(character)
                sys.stdout.write("*")
            sys.stdout.flush()
    finally:
        keys.close()  # gives the terminal back its normal mode before the newline
        sys.stdout.write("\n")
        sys.stdout.flush()
    return "".join(characters)


def terminal_characters():
    """Yield the keys typed or pasted into the terminal one by one, without echoing them."""
    if os.name == "nt":
        import msvcrt
        while True:
            character = msvcrt.getwch()
            if character in ("\x00", "\xe0"):  # an arrow or function key: its second code is not text
                msvcrt.getwch()
                continue
            yield character
    import termios
    import tty
    terminal = sys.stdin.fileno()
    saved_mode = termios.tcgetattr(terminal)
    try:
        tty.setraw(terminal)
        while True:
            yield os.read(terminal, 1).decode(errors="ignore")
    finally:
        termios.tcsetattr(terminal, termios.TCSADRAIN, saved_mode)


def store_key(workspace: str, credential: str | dict) -> None:
    linear_headers.write_keys({**stored_keys(), workspace: credential})


def install_helper() -> None:
    """Copy `linear_headers.py` next to the credentials, where `HELPER` runs it."""
    shutil.copyfile(Path(linear_headers.__file__), linear_headers.KEYS.parent / "linear_headers.py")


class Access(NamedTuple):
    """A credential Linear accepted, with the workspace it belongs to and the teams it reaches."""

    credential: str | dict
    workspace: str
    team_by_key: dict[str, str]


def api_header(authorization: str) -> str:
    """The API takes a personal API key without the `Bearer` that Linear's MCP server asks for."""
    return authorization.replace("Bearer lin_api_", "lin_api_", 1)


def access_with(credential: str | dict, authorization: str) -> Access:
    """What `authorization`, the header value of `credential`, reaches in Linear."""
    request = urllib.request.Request(API_URL, data=json.dumps({"query": QUERY}).encode(),
                                     headers={"Authorization": api_header(authorization), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        raise ValueError(f"Linear refused the key ({error.code}): check that you copied the whole key") from error
    except OSError as error:
        raise ValueError("Linear gave no answer: check the connection, then try again") from error
    if answer.get("errors"):
        raise ValueError(f"Linear refused the key: {answer['errors'][0].get('message')}")
    return Access(credential, answer["data"]["organization"]["urlKey"],
                  {team["key"]: team["name"] for team in answer["data"]["teams"]["nodes"]})


def access_with_key(key: str) -> Access:
    """The access of a personal API key."""
    return access_with(key, key)


def access_with_app(client_id: str, client_secret: str) -> Access:
    """The access of an OAuth app with client credentials."""
    token = linear_headers.request_token(client_id, client_secret)
    return access_with({"client_id": client_id, "client_secret": client_secret, **token}, "Bearer " + token["access_token"])


def stored_access(workspace: str) -> Access:
    """The access of the credential this computer keeps for a workspace."""
    authorization = linear_headers.authorization(workspace)
    return access_with(stored_keys()[workspace], authorization)


def check(workspace: str, team_keys: Collection[str], tracker: dict) -> None:
    if tracker.get("workspace") not in (None, workspace):
        raise ValueError(f'the key belongs to workspace "{workspace}", the config says "{tracker["workspace"]}"')
    if tracker["team"] not in team_keys:
        raise ValueError(f'workspace "{workspace}" has no team {tracker["team"]} (it has {", ".join(sorted(team_keys))}): '
                         f"create the key in the workspace that holds {tracker['team']}")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def write_json(path: Path, content: dict) -> None:
    text = json_layout.updated(path.read_text(encoding="utf-8") if path.is_file() else "{}\n", content)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def connect(root: Path, workspace: str, team: str = "") -> list[str]:
    """Write the workspace, and the team when given, into the three project files; returns the old Linear servers it replaced."""
    name = server_name(workspace)
    config_file = root / ".kulmine" / "config.json"
    config = read_json(config_file)
    tracker = {"kind": "linear", "team": team} if team else config["tracker"]
    config["tracker"] = {**tracker, "workspace": workspace}
    write_json(config_file, config)

    mcp_file = root / ".mcp.json"
    mcp = read_json(mcp_file)
    servers = mcp.setdefault("mcpServers", {})
    # Another Linear server in the project would offer a second workspace's tools next to this one.
    replaced = [n for n, s in servers.items() if n != name and MCP_URL in str(s.get("url", ""))]
    for old in replaced:
        del servers[old]
    servers[name] = {"type": "http", "url": MCP_URL, "headersHelper": HELPER.format(workspace=workspace)}
    write_json(mcp_file, mcp)

    settings_file = root / ".claude" / "settings.json"
    claude_settings = read_json(settings_file)
    approved = [server for server in claude_settings.get("enabledMcpjsonServers", []) if server not in replaced]
    claude_settings["enabledMcpjsonServers"] = approved if name in approved else [*approved, name]
    write_json(settings_file, claude_settings)
    return replaced


# An agent told the tools' names calls them straight away, without the skill's rules on issues.
SKILL_FIRST = (" Load the `kulmine:config` skill and read its `issues.md` before the first Linear call, and before you advise "
               "the user on their next task.")


# The agent proxy of a cloud session adds the credential outside the session, which can't tell whether it is there.
CLOUD_STATUS = ("The issues of this project are in the Linear workspace `{workspace}`, team {team}. Reach it with the "
                "`mcp__{server}__*` tools. When this cloud session lacks them, use another Linear server only after "
                "`GetCurrentUser` with its `organization` selected shows that workspace. When no server reaches it, tell the "
                "user to ask Claude, in a session on their computer, to set up the project's cloud sessions with "
                "`kulmine:config`, and go on only with the work that needs no issue.")


def status(root: Path) -> str | None:
    """One line for the agent about the project's Linear connection, or None without a Linear tracker."""
    try:
        tracker = pages.config(root)["tracker"]
        keys = stored_keys()
    except (OSError, ValueError):
        return None
    if not tracker or tracker["kind"] != "linear":
        return None
    workspace = tracker.get("workspace")
    if workspace and settings.is_cloud_session():
        return CLOUD_STATUS.format(workspace=workspace, team=tracker["team"],
                                   server=server_name(workspace)) + SKILL_FIRST
    servers = read_json(root / ".mcp.json").get("mcpServers", {}) if (root / ".mcp.json").is_file() else {}
    if not workspace or server_name(workspace) not in servers or workspace not in keys:
        form = "linear_sign_in" if workspace else "linear"
        return (f"Linear is not connected for this project: open its form for the user with `kulmine open 'settings#{form}' "
                f"--open`, and ask them to fill it in and then restart the session. Until then the session's Linear tools may "
                f"reach another workspace: use them for team {tracker['team']} only after `GetCurrentUser` "
                f"with its `organization` selected shows the team's workspace.{SKILL_FIRST}")
    identity = (" There you act as your own Linear user, so Linear tells the issues you write from the user's."
                if isinstance(keys[workspace], dict) else "")
    return (f"This project's Linear workspace is `{workspace}`: for its tracker use only the "
            f"`mcp__{server_name(workspace)}__*` tools. The claude.ai Linear connector and every other `linear-*` "
            f"server reach other workspaces.{identity}{SKILL_FIRST}")


def written_by_agent(issue: dict) -> bool:
    """Whether an app wrote the issue and no person has edited its description since, from `AUTHORSHIP`'s answer."""
    creator = issue.get("creator")
    if not ((creator is None and issue.get("botActor")) or (creator or {}).get("app")):
        return False
    for entry in (issue.get("history") or {}).get("nodes") or []:
        if not entry.get("updatedDescription"):
            continue
        editors = entry.get("descriptionUpdatedBy") or ([entry["actor"]] if entry.get("actor") else [])
        if any(not editor.get("app") for editor in editors):
            return False
    return True


def issue_answer(query: str, issue_id: str, authorization: str) -> dict:
    """Linear's answer to a query on one issue, empty when Linear gives none."""
    request = urllib.request.Request(API_URL, data=json.dumps({"query": query, "variables": {"id": issue_id}}).encode(),
                                     headers={"Authorization": api_header(authorization), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return json.load(response).get("data") or {}
    except (OSError, ValueError):
        return {}


def authorship(issue_id: str, authorization: str) -> dict | None:
    """`AUTHORSHIP`'s answer for an issue, or None when Linear does not give one."""
    return issue_answer(AUTHORSHIP, issue_id, authorization).get("issue")


def is_finished(state: dict) -> bool:
    """Whether a workflow state says that the work is ready: a completed one, or a review."""
    return state["type"] == "completed" or (state["type"] == "started" and "review" in state["name"].casefold())


def target_state(states: list[dict], target: object) -> dict | None:
    """The state of the team that a call names by its id, its name or its type."""
    names = {str(name).casefold() for name in (target.values() if isinstance(target, dict) else [target])}
    return next((state for key in ("id", "name", "type") for state in states if state[key].casefold() in names), None)


def is_by_agent(comment: dict, viewer_id: str) -> bool:
    """Whether the signed-in user wrote the comment, or an app, which Linear may show without a user."""
    user = comment.get("user")
    return user["id"] == viewer_id if user else bool(comment.get("botActor"))


def finished_without_comment(workspace: str, issue_id: str, target: object = None) -> str | None:
    """The identifier of an issue in progress whose work a call declares ready while the agent has written no comment
    on it since the work started. `target` is the state the call moves the issue to, None for a pull request. None when
    nothing is missing or Linear does not answer."""
    try:
        answer = issue_answer(PROGRESS, issue_id, linear_headers.authorization(workspace))
    except (OSError, ValueError, LookupError):
        return None
    issue = answer.get("issue")
    if not issue or issue["state"]["type"] != "started":
        return None
    if target is not None:
        state = target_state(issue["team"]["states"]["nodes"], target)
        if not state or not is_finished(state):
            return None
    # Linear writes every time in UTC and in one format, which sorts as text.
    started_at = issue.get("startedAt") or ""
    has_comment = any(is_by_agent(comment, answer["viewer"]["id"]) and comment["createdAt"] >= started_at
                      for comment in issue["comments"]["nodes"])
    return None if has_comment else issue["identifier"]


def proposals(workspace: str, issue_ids: list[str]) -> list[str]:
    """The identifiers of the issues among `issue_ids` that the agent's own Linear user wrote with no person's edit
    since. Empty when the workspace's agent acts as the person. An issue Linear does not answer for is left out."""
    if not issue_ids or not linear_headers.is_agent(workspace):
        return []
    try:
        authorization = linear_headers.authorization(workspace)
    except (OSError, ValueError, LookupError, KeyError):
        return []
    with ThreadPoolExecutor(max_workers=len(issue_ids)) as pool:
        issues = pool.map(lambda issue_id: authorship(issue_id, authorization), issue_ids)
        return [issue["identifier"] for issue in issues if issue and written_by_agent(issue)]


def ask_personal_key(tracker: dict) -> str:
    print(f"Linear personal API key for the workspace of team {tracker['team']} "
          "(Linear > Settings > Account > Security & access > Personal API keys):")
    return store_checked(access_with_key(read_secret("key: ").strip()), tracker)


def store_checked(access: Access, tracker: dict) -> str:
    """Keep a credential that reaches the project's team, and return its workspace."""
    check(access.workspace, access.team_by_key, tracker)
    store_key(access.workspace, access.credential)
    return access.workspace


def ask_app(tracker: dict) -> str:
    print(f"The agent gets its own user in the workspace of team {tracker['team']}: an OAuth app, which takes no paid "
          f"seat. As a workspace admin, open the filled-in form at {NEW_APP_URL} and create the app, then paste its client ID "
          "and secret here. If you are not an admin, stop here and run `kulmine linear --me`: the agent then writes as you, "
          "with a personal API key.")
    client_id = input("client ID: ").strip()
    return store_checked(access_with_app(client_id, read_secret("client secret: ").strip()), tracker)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine linear", description=__doc__.split("\n\n")[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=".", help="the project (default: the current folder)")
    identity = parser.add_mutually_exclusive_group()
    identity.add_argument("--me", action="store_true", help="the agent acts in Linear as you, with your API key")
    identity.add_argument("--agent", action="store_true", help="the agent acts as its own Linear user, an OAuth app")
    options = parser.parse_args(argv)
    root = project_root(Path(options.root).resolve())
    try:
        tracker = pages.config(root)["tracker"]
        if not tracker or tracker["kind"] != "linear":
            raise ValueError(f'{root}/.kulmine/config.json has no Linear tracker: add {{"tracker": {{"kind": "linear", '
                             f'"team": "<KEY>"}}}}')
        workspace = tracker.get("workspace")
        stored = stored_keys().get(workspace) if workspace else None
        if options.me and not isinstance(stored, str):
            workspace = ask_personal_key(tracker)
        elif not stored or (options.agent and not isinstance(stored, dict)):
            workspace = ask_app(tracker)
        install_helper()
        replaced = connect(root, workspace)
    except (OSError, ValueError, KeyError) as error:
        print(f"kulmine linear: {error}", file=sys.stderr)
        return 1
    print(f"{root.name}: Linear workspace {workspace}, MCP server {server_name(workspace)}"
          + (f", replacing {', '.join(replaced)}" if replaced else "")
          + ". Commit .mcp.json, .claude/settings.json and .kulmine/config.json (unless git ignores them), then restart "
          "the project's sessions.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        print(file=sys.stderr)
        sys.exit(130)
