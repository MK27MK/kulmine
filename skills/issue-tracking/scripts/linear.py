#!/usr/bin/env python3
"""Connect a project to its own Linear workspace, so each project reaches its workspace and no other.

    kulmine linear [--root DIR] [--me | --agent]
                                  ask for this workspace's credential if it has none yet (or when --me or --agent
                                  asks to switch), check it against the team in .kulmine/config.json, keep it in
                                  ~/.config/kulmine/linear.json, and write the project's MCP server
                                  `linear-<workspace>` into .mcp.json and its approval into .claude/settings.json

    --me      the agent acts in Linear as you, with a personal API key (the default for a new workspace)
    --agent   the agent acts as its own Linear user, an OAuth app with client credentials, so Linear tells the
              issues and comments it writes from yours

The claude.ai Linear connector, and an OAuth sign-in to https://mcp.linear.app/mcp, hold one workspace for every
project. A personal API key or an app token belongs to one workspace, and the server sends it as its `Authorization`
header through `headersHelper` (`linear_headers.py` for an app, which renews its token), so every project talks to its
own workspace and the credential never enters a committed file or the environment of a session. Restart the project's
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
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pages" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import linear_headers  # noqa: E402
import pages  # noqa: E402

KEYS = linear_headers.KEYS
MCP_URL = "https://mcp.linear.app/mcp"
API_URL = "https://api.linear.app/graphql"
QUERY = "{ organization { urlKey } teams(first: 250) { nodes { key } } }"
# Reads the key at connect time; inline so it works wherever kulmine is installed, or not installed at all.
HELPER = ("python3 -c \"import json,pathlib,sys; key=json.loads((pathlib.Path.home()/'.config/kulmine/linear.json')"
          ".read_text()).get('{workspace}'); key or sys.exit('no Linear key for {workspace}: run kulmine linear'); "
          "print(json.dumps({{'Authorization': 'Bearer '+key}}))\"")
# An app's token expires, so its helper is a script that renews it, copied next to the credentials.
AGENT_HELPER = 'python3 "$HOME/.config/kulmine/linear_headers.py" {workspace}'
AUTHORSHIP = """query($id: String!) { issue(id: $id) { identifier creator { app } botActor { type }
  history(first: 100) { nodes { updatedDescription descriptionUpdatedBy { app } actor { app } } } } }"""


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


def workspace_of(authorization: str) -> tuple[str, set[str]]:
    """The URL key of the workspace a personal API key or a `Bearer` app token belongs to, and its team keys."""
    request = urllib.request.Request(API_URL, data=json.dumps({"query": QUERY}).encode(),
                                     headers={"Authorization": authorization, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        raise ValueError(f"Linear refused the key ({error.code}): check that you copied the whole key") from error
    if answer.get("errors"):
        raise ValueError(f"Linear refused the key: {answer['errors'][0].get('message')}")
    workspace = answer["data"]["organization"]["urlKey"]
    return workspace, {team["key"] for team in answer["data"]["teams"]["nodes"]}


def check(workspace: str, team_keys: set[str], tracker: dict) -> None:
    if tracker.get("workspace") not in (None, workspace):
        raise ValueError(f'the key belongs to workspace "{workspace}", the config says "{tracker["workspace"]}"')
    if tracker["team"] not in team_keys:
        raise ValueError(f'workspace "{workspace}" has no team {tracker["team"]} (it has {", ".join(sorted(team_keys))}): '
                         f"create the key in the workspace that holds {tracker['team']}")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def write_json(path: Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def connect(root: Path, workspace: str) -> list[str]:
    """Write the workspace into the three project files; returns the old Linear servers it replaced."""
    name = server_name(workspace)
    config_file = root / ".kulmine" / "config.json"
    config = read_json(config_file)
    config["tracker"] = {**config["tracker"], "workspace": workspace}
    write_json(config_file, config)

    mcp_file = root / ".mcp.json"
    mcp = read_json(mcp_file)
    servers = mcp.setdefault("mcpServers", {})
    # Another Linear server in the project would offer a second workspace's tools next to this one.
    replaced = [n for n, s in servers.items() if n != name and MCP_URL in str(s.get("url", ""))]
    for old in replaced:
        del servers[old]
    helper = AGENT_HELPER if isinstance(stored_keys().get(workspace), dict) else HELPER
    servers[name] = {"type": "http", "url": MCP_URL, "headersHelper": helper.format(workspace=workspace)}
    write_json(mcp_file, mcp)

    settings_file = root / ".claude" / "settings.json"
    settings = read_json(settings_file)
    approved = [n for n in settings.get("enabledMcpjsonServers", []) if n not in replaced]
    settings["enabledMcpjsonServers"] = approved if name in approved else [*approved, name]
    write_json(settings_file, settings)
    return replaced


# An agent told the tools' names calls them straight away, without the skill's rules on issues.
SKILL_FIRST = (" Load the `kulmine:issue-tracking` skill before the first Linear call, and before you advise the user on "
               "their next task.")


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
    servers = read_json(root / ".mcp.json").get("mcpServers", {}) if (root / ".mcp.json").is_file() else {}
    if not workspace or server_name(workspace) not in servers or workspace not in keys:
        return (f"Linear is not connected for this project: ask the user to run `kulmine linear` in a terminal in "
                f"`{root}`, then to restart the session. Until then the session's Linear tools may reach another "
                f"workspace: use them for team {tracker['team']} only after `GetCurrentUser` "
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


def authorship(issue_id: str, authorization: str) -> dict | None:
    """`AUTHORSHIP`'s answer for an issue, or None when Linear does not give one."""
    request = urllib.request.Request(API_URL, data=json.dumps({"query": AUTHORSHIP, "variables": {"id": issue_id}})
                                     .encode(), headers={"Authorization": authorization,
                                                         "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return (json.load(response).get("data") or {}).get("issue")
    except (OSError, ValueError):
        return None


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
    key = read_secret("key: ").strip()
    workspace, team_keys = workspace_of(key)
    check(workspace, team_keys, tracker)
    store_key(workspace, key)
    return workspace


def ask_app(tracker: dict) -> str:
    print(f"OAuth app for the agent in the workspace of team {tracker['team']} (Linear > Settings > API > OAuth "
          "applications > New, with client credentials tokens switched on; a workspace admin installs it):")
    client_id = input("client ID: ").strip()
    client_secret = read_secret("client secret: ").strip()
    credential = {"client_id": client_id, "client_secret": client_secret,
                  **linear_headers.request_token(client_id, client_secret)}
    workspace, team_keys = workspace_of("Bearer " + credential["access_token"])
    check(workspace, team_keys, tracker)
    store_key(workspace, credential)
    shutil.copyfile(Path(linear_headers.__file__), KEYS.parent / "linear_headers.py")
    return workspace


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine linear", description=__doc__.split("\n\n")[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=".", help="the project (default: the current folder)")
    identity = parser.add_mutually_exclusive_group()
    identity.add_argument("--me", action="store_true", help="the agent acts in Linear as you, with your API key")
    identity.add_argument("--agent", action="store_true", help="the agent acts as its own Linear user, an OAuth app")
    options = parser.parse_args(argv)
    root = Path(options.root).resolve()
    try:
        tracker = pages.config(root)["tracker"]
        if not tracker or tracker["kind"] != "linear":
            raise ValueError(f'{root}/.kulmine/config.json has no Linear tracker: add {{"tracker": {{"kind": "linear", '
                             f'"team": "<KEY>"}}}}')
        workspace = tracker.get("workspace")
        stored = stored_keys().get(workspace) if workspace else None
        if options.agent and not isinstance(stored, dict):
            workspace = ask_app(tracker)
        elif options.me and not isinstance(stored, str) or not stored:
            workspace = ask_personal_key(tracker)
        replaced = connect(root, workspace)
    except (OSError, ValueError, KeyError) as error:
        print(f"kulmine linear: {error}", file=sys.stderr)
        return 1
    print(f"{root.name}: Linear workspace {workspace}, MCP server {server_name(workspace)}"
          + (f", replacing {', '.join(replaced)}" if replaced else "")
          + ". Commit .mcp.json, .claude/settings.json and .kulmine/config.json, then restart the project's sessions.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        print(file=sys.stderr)
        sys.exit(130)
