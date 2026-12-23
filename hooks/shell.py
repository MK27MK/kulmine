"""The files a shell command writes and reads, so the hooks that guard Edit, Write and Read see Bash too.

A shell command can do what a file tool does: a redirect, `tee` or `dd` writes a file, `cp`, `mv` and `rsync` copy one, `sed -i` and `perl -i` edit one in
place, `cat`, `head`, `tail` and `sed -n` read one. The hooks that check those tools ask this module which paths a
command touches, as the command names them (relative paths stay relative to the command's folder).

A heredoc's body is text, not commands, and is left out. A command that does not parse names no path.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path, PurePath

HEREDOC = re.compile(r"<<-?\s*(['\"]?)(?P<tag>\w+)\1[^\n]*\n.*?\n[ \t]*(?P=tag)[ \t]*(?=\n|$)", re.S)
STEP_OPERATORS = {";", "&&", "||", "|", "&", "(", ")", "|&"}
REDIRECTS = {">", ">>", "&>", ">|", "&>>"}
READERS = {"cat", "head", "tail", "less", "more", "bat", "nl"}
SHELLS = {"sh", "bash", "zsh", "dash"}
WRAPPERS = {"sudo", "command", "env", "xargs", "timeout", "gtimeout", "nice", "nohup", "time", "exec", "builtin"}
DIFF_TARGET = re.compile(r"^\+\+\+ (\S+)", re.M)
INTERPRETER = re.compile(r"\b(?:python3?|node)\b")
# A file a Python, Node or Ruby script opens for writing: `open('a.md', 'w')`, `Path('a.md').write_text(…)`,
# `fs.writeFileSync('a.md', …)`.
SCRIPT_WRITE = re.compile(
    r"""open\(\s*['"]([^'"]+)['"]\s*,\s*['"][wax]|Path\(\s*['"]([^'"]+)['"]\s*\)\.write_|"""
    r"""(?:writeFileSync|appendFileSync|writeFile|File\.write)\(\s*['"]([^'"]+)['"]""")
INTERPRETER_HEREDOC = re.compile(
    r"\b(?:python3?|node)\b[^\n]*<<-?\s*(['\"]?)(?P<tag>\w+)\1[^\n]*\n(?P<body>.*?)\n[ \t]*(?P=tag)[ \t]*(?=\n|$)", re.S)
# Options whose next argument is a script, not a file.
SCRIPT_OPTIONS = {"-e", "-f", "--expression", "--file"}


def without_text_bodies(command: str) -> str:
    """The command without the bodies of the heredocs that feed text, keeping those that feed a script to Python or
    Node: a text body is data, a script body runs."""
    def strip(match: re.Match) -> str:
        line_start = command.rfind("\n", 0, match.start()) + 1
        if INTERPRETER.search(command[line_start:match.start()]):
            return match.group(0)
        return match.group(0).split("\n", 1)[0]
    return HEREDOC.sub(strip, command)


def steps(command: str) -> list[list[str]]:
    """The command's simple commands, each as its words and redirects."""
    without_bodies = HEREDOC.sub(lambda match: match.group(0).split("\n", 1)[0], command)
    lexer = shlex.shlex(without_bodies.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:
        return []
    found, current = [], []
    for token in tokens:
        if token in STEP_OPERATORS:
            found.append(current)
            current = []
        else:
            current.append(token)
    found.append(current)
    return [step for step in found if step]


def split_redirects(step: list[str]) -> tuple[list[str], list[str]]:
    """The step's words, without its leading variable assignments, and the files its redirects write."""
    words, targets, index = [], [], 0
    while index < len(step):
        token = step[index]
        if token in REDIRECTS and index + 1 < len(step):
            targets.append(step[index + 1])
            index += 2
            continue
        if re.fullmatch(r"[<>&]+", token) and token != "&":
            index += 2
            continue
        words.append(token)
        index += 1
    return unwrapped(words), targets


def unwrapped(words: list[str]) -> list[str]:
    """The command a wrapper runs: without leading variable assignments and `sudo`, `env`, `timeout 5`, `nice -n 5`,
    `nohup` and the like."""
    while words:
        if re.match(r"^\w+=", words[0]):
            words = words[1:]
        elif PurePath(words[0]).name in WRAPPERS:
            program, words = PurePath(words[0]).name, words[1:]
            while words and words[0].startswith("-"):
                words = words[2:] if words[0] in {"-n", "-s", "-k", "-u"} else words[1:]
            if program == "timeout" and words:
                words = words[1:]
        else:
            break
    return words


def file_arguments(arguments: list[str]) -> list[str]:
    """The files `sed` or `perl` reads: the arguments after the script, which is the first one unless `-e` gives it."""
    files, has_script_option, index = [], False, 0
    while index < len(arguments):
        argument = arguments[index]
        if argument in SCRIPT_OPTIONS:
            has_script_option = True
            index += 2
            continue
        if not argument.startswith("-"):
            files.append(argument)
        index += 1
    files = [name for name in files if name]
    return files if has_script_option else files[1:]


def is_in_place(program: str, arguments: list[str]) -> bool:
    if program == "sed":
        return any(argument.startswith("-i") or argument == "--in-place" for argument in arguments)
    if program in {"awk", "gawk"}:
        return any(argument == "inplace" or argument.endswith("inplace") for argument in arguments)
    return program == "perl" and any(re.match(r"^-[a-zA-Z]*i", argument) for argument in arguments)


def option_value(arguments: list[str], short: str, long: str) -> list[str]:
    """The values given to an option, as `-o file`, `--output file` or `--output=file`."""
    values = []
    for index, argument in enumerate(arguments):
        if argument in {short, long} and index + 1 < len(arguments):
            values.append(arguments[index + 1])
        elif argument.startswith(long + "="):
            values.append(argument.split("=", 1)[1])
    return values


def patched_paths(text: str) -> list[str]:
    """The files a unified diff changes: its `+++` lines, without the `b/` prefix git adds."""
    return [re.sub(r"^[ab]/", "", target.split("\t")[0]) for target in DIFF_TARGET.findall(text)
            if target != "/dev/null"]


def applied_patch_paths(step: list[str], words: list[str], cwd: str) -> list[str]:
    """The files a `git apply` or `patch` changes, read from the patch file or from the command's own heredoc."""
    program = PurePath(words[0]).name
    if program == "git" and "apply" in words:
        arguments = words[words.index("apply") + 1:]
        if any(argument in {"--check", "--stat", "--numstat", "--summary"} for argument in arguments):
            return []
        patches = [argument for argument in arguments if not argument.startswith("-")]
    elif program == "patch":
        if "--dry-run" in words:
            return []
        patches = option_value(words[1:], "-i", "--input")
        targets = [argument for argument in words[1:] if not argument.startswith("-") and argument not in patches]
        if targets:
            return targets[:1] + patched_paths_of(targets[1:2], cwd)
    else:
        return []
    patches += [step[index + 1] for index, token in enumerate(step[:-1]) if token == "<"]
    return patched_paths_of(patches, cwd)


def patched_paths_of(patches: list[str], cwd: str) -> list[str]:
    """The files the patch files change, read relative to `cwd`; a patch that cannot be read adds none."""
    paths = []
    for patch in patches:
        try:
            paths.extend(patched_paths((Path(cwd) / Path(patch).expanduser()).read_text(errors="replace")))
        except OSError:
            continue
    return paths


def invocations(command: str) -> list[list[str]]:
    """Each simple command's words, program first, without redirects, leading variable assignments and wrappers, and
    with a `bash -c` script replaced by the commands it runs."""
    found = []
    for words in (split_redirects(step)[0] for step in steps(command)):
        script = inline_script(PurePath(words[0]).name, words[1:]) if words else None
        if script is not None and PurePath(words[0]).name in SHELLS | {"eval"}:
            found.extend(invocations(script))
        elif words:
            found.append(words)
    return found


def nested_scripts(command: str) -> list[str]:
    """The scripts the command runs through `bash -c` and the like."""
    found = []
    for words in (split_redirects(step)[0] for step in steps(command)):
        if words and PurePath(words[0]).name in SHELLS | {"eval"}:
            script = inline_script(PurePath(words[0]).name, words[1:])
            if script is not None:
                found.append(script)
    return found


def copies(command: str) -> list[tuple[list[str], str]]:
    """The sources and the destination of each `cp`, `mv`, `install`, `rsync`, `ditto` or `ln`."""
    found = []
    for words in invocations(command):
        if PurePath(words[0]).name in {"cp", "mv", "install", "rsync", "ditto", "ln"}:
            names = [word for word in words[1:] if not word.startswith("-")]
            if len(names) >= 2:
                found.append((names[:-1], names[-1]))
    return found


def inline_script(program: str, arguments: list[str]) -> str | None:
    """The code a shell (`bash -c`) or an interpreter (`python3 -c`, `node -e`) runs from its arguments."""
    if program == "eval":
        return " ".join(arguments)
    flags = ({"-c"} if program in SHELLS or program.startswith("python")
             else {"-e", "--eval"} if program in {"node", "ruby"} else set())
    for index, argument in enumerate(arguments[:-1]):
        if argument in flags or (program in SHELLS and re.fullmatch(r"-\w*c", argument)):
            return arguments[index + 1]
    return None


def written_paths(command: str, cwd: str = ".") -> list[str]:
    """The files the command writes: redirect targets, `tee`, `dd of=`, `curl -o` and `wget -O` targets, files edited in
    place, the files a `git apply` or `patch` changes, and the same inside a `bash -c` script, plus the files a Python or
    Node script opens for writing by a literal path, inline (`-c`, `-e`) or fed by a heredoc."""
    paths = [next(filter(None, groups)) for match in INTERPRETER_HEREDOC.finditer(command)
             for groups in SCRIPT_WRITE.findall(match["body"])]
    for step in steps(command):
        words, targets = split_redirects(step)
        paths.extend(targets)
        if not words:
            continue
        program, arguments = PurePath(words[0]).name, words[1:]
        script = inline_script(program, arguments)
        if script is not None:
            paths.extend(written_paths(script, cwd) if program in SHELLS | {"eval"}
                         else [next(filter(None, groups)) for groups in SCRIPT_WRITE.findall(script)])
            continue
        if program in {"tee", "sponge"}:
            paths.extend(argument for argument in arguments if not argument.startswith("-"))
        elif program == "dd":
            paths.extend(argument[3:] for argument in arguments if argument.startswith("of="))
        elif program in {"ed", "ex"}:
            paths.extend(argument for argument in arguments if not argument.startswith("-"))
        elif program == "curl":
            paths.extend(option_value(arguments, "-o", "--output"))
            if "-O" in arguments or "--remote-name" in arguments:
                paths.extend(PurePath(argument.split("?")[0]).name for argument in arguments
                             if argument.startswith(("http://", "https://")))
        elif program == "wget":
            paths.extend(option_value(arguments, "-O", "--output-document"))
        elif program in {"git", "patch"}:
            paths.extend(applied_patch_paths(step, words, cwd))
            if HEREDOC.search(command) and (program == "patch" or "apply" in words):
                paths.extend(patched_paths(command))
        elif is_in_place(program, arguments):
            paths.extend(file_arguments(arguments))
    return [path for path in paths if path and not path.startswith("/dev/")]


def read_paths(command: str) -> list[str]:
    """The files the command prints whole or in part: the arguments of `cat`, `head`, `tail` and the like, and of a
    `sed` that does not edit in place."""
    paths = []
    for step in steps(command):
        words, _ = split_redirects(step)
        if not words:
            continue
        program, arguments = PurePath(words[0]).name, words[1:]
        if program in READERS:
            paths.extend(argument for argument in arguments if not argument.startswith("-"))
        elif program == "sed" and not is_in_place(program, arguments):
            paths.extend(file_arguments(arguments))
    return paths
