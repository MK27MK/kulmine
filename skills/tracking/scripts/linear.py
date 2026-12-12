#!/usr/bin/env python3
"""Connect a project to its own Linear workspace, so each project reaches its workspace and no other.

    kulmine linear [--root DIR]   ask for a Linear personal API key if this workspace has none yet, check it against
                                  the team in .kulmine/config.json, keep it in ~/.config/kulmine/linear.json, and write
                                  the project's MCP server `linear-<workspace>` into .mcp.json and its approval into
                                  .claude/settings.json

The claude.ai Linear connector, and an OAuth sign-in to https://mcp.linear.app/mcp, hold one workspace for every
project. A personal API key belongs to one workspace, and the server sends it as its `Authorization` header through
`headersHelper`, so every project talks to its own workspace and the key never enters a committed file or the
environment of a session. Restart the project's sessions afterwards: MCP servers load at session start.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pages" / "scripts"))
import pages  # noqa: E402

KEYS = Path.home() / ".config" / "kulmine" / "linear.json"
MCP_URL = "https://mcp.linear.app/mcp"
API_URL = "https://api.linear.app/graphql"
QUERY = "{ organization { urlKey } teams(first: 250) { nodes { key } } }"
# Reads the key at connect time; inline so it works wherever kulmine is installed, or not installed at all.
HELPER = ("python3 -c \"import json,pathlib,sys; key=json.loads((pathlib.Path.home()/'.config/kulmine/linear.json')"
          ".read_text()).get('{workspace}'); key or sys.exit('no Linear key for {workspace}: run kulmine linear'); "
          "print(json.dumps({{'Authorization': 'Bearer '+key}}))\"")


def server_name(workspace: str) -> str:
    return f"linear-{workspace}"


def stored_keys() -> dict:
    return json.loads(KEYS.read_text(encoding="utf-8")) if KEYS.is_file() else {}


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


def store_key(workspace: str, key: str) -> None:
    keys = {**stored_keys(), workspace: key}
    KEYS.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(KEYS, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(keys, file, indent=2)
    os.chmod(KEYS, 0o600)


def workspace_of(key: str) -> tuple[str, set[str]]:
    """The URL key of the workspace the API key belongs to, and its team keys."""
    request = urllib.request.Request(API_URL, data=json.dumps({"query": QUERY}).encode(),
                                     headers={"Authorization": key, "Content-Type": "application/json"})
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
    servers[name] = {"type": "http", "url": MCP_URL, "headersHelper": HELPER.format(workspace=workspace)}
    write_json(mcp_file, mcp)

    settings_file = root / ".claude" / "settings.json"
    settings = read_json(settings_file)
    approved = [n for n in settings.get("enabledMcpjsonServers", []) if n not in replaced]
    settings["enabledMcpjsonServers"] = approved if name in approved else [*approved, name]
    write_json(settings_file, settings)
    return replaced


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
                f"workspace: use them for team {tracker['team']} only after `get_workspace` shows the team's workspace.")
    return (f"This project's Linear workspace is `{workspace}`: for its tracker use only the "
            f"`mcp__{server_name(workspace)}__*` tools. The claude.ai Linear connector and every other `linear-*` "
            f"server reach other workspaces.")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="kulmine linear", description=__doc__.split("\n\n")[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=".", help="the project (default: the current folder)")
    root = Path(parser.parse_args(argv).root).resolve()
    try:
        tracker = pages.config(root)["tracker"]
        if not tracker or tracker["kind"] != "linear":
            raise ValueError(f'{root}/.kulmine/config.json has no Linear tracker: add {{"tracker": {{"kind": "linear", '
                             f'"team": "<KEY>"}}}}')
        workspace = tracker.get("workspace")
        if not workspace or workspace not in stored_keys():
            print(f"Linear personal API key for the workspace of team {tracker['team']} "
                  "(Linear > Settings > Account > Security & access > Personal API keys):")
            key = read_secret("key: ").strip()
            workspace, team_keys = workspace_of(key)
            check(workspace, team_keys, tracker)
            store_key(workspace, key)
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
