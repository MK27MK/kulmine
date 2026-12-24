#!/usr/bin/env python3
"""Run one kulmine hook script, unless the project turned its part of kulmine off, so that a broken install lets the
session go on instead of blocking it.

`hooks.json` starts every command hook as `python3 run_hook.py <script>`, with `<script>` relative to `hooks/`.
Python exits with code 2 when the file it was told to run is missing, and Claude Code reads exit code 2 as "block":
a script renamed while a session still holds the old `hooks.json` would block every tool call of that session. Here
a missing script exits 0, and a script that crashes exits 1, which Claude Code shows without blocking. A script that
runs keeps its own stdin, stdout and exit code.

`settings.py` knows which scripts serve a part of kulmine the project can turn off: they don't run while it is off.
`KULMINE_HOOKS=off` turns every kulmine hook off: the Stop hook's model check sets it for the `claude -p` process it starts.
"""

import os
import runpy
import sys
import traceback
from pathlib import Path

import settings

HOOKS = Path(__file__).resolve().parent


def main() -> int:
    if os.environ.get("KULMINE_HOOKS") == "off" or len(sys.argv) < 2 or settings.is_file_off(f"hooks/{sys.argv[1]}"):
        return 0
    script = (HOOKS / sys.argv[1]).resolve()
    if not script.is_file():
        print(f"kulmine: hook script {sys.argv[1]} is missing; reload the plugin with /reload-plugins.",
              file=sys.stderr)
        return 0
    sys.argv = [str(script), *sys.argv[2:]]
    sys.path[0] = str(script.parent)
    try:
        runpy.run_path(str(script), run_name="__main__")
    except SystemExit as exit_request:
        code = exit_request.code
        return code if isinstance(code, int) else (0 if code is None else 1)
    except Exception:
        traceback.print_exc()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
