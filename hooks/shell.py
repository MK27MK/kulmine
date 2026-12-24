"""The files a shell command writes and reads, so the hooks that guard Edit, Write and Read see Bash too.

A shell command can do what a file tool does: a redirect, `tee` or `dd` writes a file, `cp`, `mv` and `rsync` copy one, `sed -i` and `perl -i` edit one in
place, `cat`, `head`, `tail` and `sed -n` read one. The hooks that check those tools ask this module which paths a
command touches, followed from its folder through its `cd` steps and its variables (`steps_from`).

A heredoc's body is text, not commands, and is left out. A command that does not parse names no path.
"""

from __future__ import annotations

import glob
import os
import re
import shlex
from functools import lru_cache
from pathlib import Path, PurePath
from typing import Iterator, Mapping, NamedTuple

from repository import checkout

HEREDOC = re.compile(r"<<-?\s*(['\"]?)(?P<tag>\w+)\1(?P<rest>[^\n]*)\n(?P<body>.*?)\n[ \t]*(?P=tag)[ \t]*(?=\n|$)", re.S)
# Quoted text, or the signs `shlex` reads otherwise than a shell: a line break, which ends a command, a line break after a
# backslash, a comment, and the number of a redirect, as in `2>`.
UNQUOTED_SIGN = re.compile(r"""(?P<quoted>'[^']*'|"(?:\\.|[^"\\])*"|\\[^\n])|(?P<end>\n)|\\\n|(?<![^\s;&|()])#[^\n]*|"""
                           r"""(?<!\S)\d+(?=[<>])""", re.S)
# An operator as a plain word, which `shlex` strips of its quotes: the `'>'` of `grep '>' notes.txt`, the `\;` of `find -exec`.
QUOTED_OPERATOR = re.compile(r"""['"\\]([();<>|&]+)['"]?""")
STEP_OPERATORS = {";", "&&", "||", "|", "&", "(", ")", "|&"}
# An operator inside a run of them, such as `);`.
OPERATOR = re.compile(r"&>>|&>|&&|\|\||\|&|>>|>\||>&|<<<|<<|<&|<>|[();<>|&]")
# `$NAME`, `${NAME}` or `${NAME:-default}`.
VARIABLE = re.compile(r"\$(?:(\w+)|\{(\w+)(?::?-([^{}]*))?\})")
# The git call that prints the root of the checkout.
GIT_ROOT = re.compile(r"\$\(git rev-parse --show-toplevel[^()]*\)")
# Quoted text and escaped characters. A shell runs the `$(…)` and the backticks of a double-quoted text only.
QUOTED = re.compile(r"""\\.|"(?:\\.|[^"\\])*"|'[^']*'""", re.S)
ESCAPED = re.compile(r"\\.", re.S)
REDIRECTS = {">", ">>", "&>", ">|", "&>>"}
READERS = {"cat", "head", "tail", "less", "more", "bat", "nl"}
SHELLS = {"sh", "bash", "zsh", "dash"}
WRAPPERS = {"sudo", "command", "env", "xargs", "timeout", "gtimeout", "nice", "nohup", "time", "exec", "builtin",
            "export", "readonly", "declare", "typeset", "local", "(", ")", "{", "!", "if", "then", "elif", "else", "while",
            "until", "do"}
DIFF_TARGET = re.compile(r"^\+\+\+ (\S+)", re.M)
INTERPRETER = re.compile(r"\b(?:python3?|node)\b")
# A file a Python, Node or Ruby script opens for writing: `open('a.md', 'w')`, `Path('a.md').write_text(…)`,
# `fs.writeFileSync('a.md', …)`.
SCRIPT_WRITE = re.compile(
    r"""open\(\s*['"]([^'"]+)['"]\s*,\s*['"][wax]|Path\(\s*['"]([^'"]+)['"]\s*\)\.write_|"""
    r"""(?:writeFileSync|appendFileSync|writeFile|File\.write)\(\s*['"]([^'"]+)['"]""")
# Options whose next argument is a script, not a file.
SCRIPT_OPTIONS = {"-e", "-f", "--expression", "--file"}


class Step(NamedTuple):
    """A simple command as the shell runs it, with the values of its variables."""

    program: str
    arguments: list[str]
    targets: list[str]  # The files its redirects write.
    inputs: list[str]  # The files its redirects read, and its script, inline (`python3 -c`) or in a heredoc.
    folder: str  # Where it runs.


def is_script(heredoc: re.Match) -> bool:
    """Whether a heredoc feeds a script to Python or Node. The script runs, any other body is data."""
    line_start = heredoc.string.rfind("\n", 0, heredoc.start()) + 1
    return bool(INTERPRETER.search(heredoc.string, line_start, heredoc.start()))


def first_line(heredoc: re.Match) -> str:
    return heredoc[0].split("\n", 1)[0]


def without_text_bodies(command: str) -> str:
    """The command without the bodies of the heredocs that feed text."""
    return HEREDOC.sub(lambda heredoc: heredoc[0] if is_script(heredoc) else first_line(heredoc), command)


def for_shlex(part: re.Match) -> str:
    """A part of the command, rewritten so that `shlex` reads it as a shell does. A space keeps a quoted operator a word."""
    if part["quoted"]:
        operator = QUOTED_OPERATOR.fullmatch(part["quoted"])
        return f"' {operator[1]}'" if operator else part["quoted"]
    return " ; " if part["end"] else ""


@lru_cache(maxsize=None)
def steps(command: str) -> list[list[str]]:
    """The command's simple commands, each as its words and redirects, with `(` and `)` around the ones of a subshell. A
    script in a heredoc replaces the tag."""
    without_bodies = HEREDOC.sub(lambda heredoc: f"<< {shlex.quote(heredoc['body'])}{heredoc['rest']}"
                                 if is_script(heredoc) else first_line(heredoc), command)
    lexer = shlex.shlex(UNQUOTED_SIGN.sub(for_shlex, without_bodies), posix=True, punctuation_chars=True)
    lexer.whitespace_split, lexer.commenters = True, ""
    found = [[]]
    try:
        for token in lexer:
            for part in OPERATOR.findall(token) if token and set(token) <= set("();<>|&") else [token]:
                if part not in STEP_OPERATORS:
                    found[-1].append(part)
                else:
                    found += [[part], []] if part in "()" else [[]]
    except ValueError:
        return []
    return [step for step in found if step]


def steps_from(command: str, cwd: str, inherited: Mapping[str, str] = os.environ) -> Iterator[Step]:
    """The simple commands the command runs from `cwd`, the ones of a `bash -c` script included, each in the folder an earlier
    `cd` entered and with the values of its variables, set by the command or inherited. A variable only the run can tell,
    such as `$(mktemp -d)`, stays as written."""
    environments = [{**inherited, "PWD": cwd, "OLDPWD": "$OLDPWD"}]  # The command's, then one for each open subshell.
    for step in steps(GIT_ROOT.sub("$KULMINE_GIT_ROOT", command)):
        if step == ["("]:
            environments.append({**environments[-1]})
            continue
        if step == [")"]:
            environments = environments[:-1] or environments
            continue
        environment = environments[-1]
        environment["KULMINE_GIT_ROOT"] = str(checkout(environment["PWD"]) or environment["PWD"])
        step = [VARIABLE.sub(lambda name: environment.get(name[1] or name[2]) or name[3] or name[0], token) for token in step]
        environment.update(assignments(step))
        if step[0] == "for" and len(step) > 3:
            environment[step[1]] = step[3]  # A loop is read once, with its first value.
        words, targets, inputs = split_redirects(step)
        program, arguments = (PurePath(words[0]).name, words[1:]) if words else ("", [])
        if program in {"cd", "pushd", "popd"}:
            environment.update(PWD=entered_folder(program, arguments, environment), OLDPWD=environment["PWD"])
        nested, script = nested_script(words), inline_script(program, arguments)
        yield Step(program, arguments, targets, inputs + [script] if script and not nested else inputs, environment["PWD"])
        if nested:
            yield from steps_from(nested, environment["PWD"], environment)


def assignments(step: list[str]) -> dict[str, str]:
    """The variables a step sets before its program, or with `export` and the like."""
    value_by_variable = {}
    for token in step:
        variable, equals_sign, assigned = token.partition("=")
        if equals_sign and variable.isidentifier():
            value_by_variable[variable] = assigned
        elif token not in WRAPPERS:
            break
    return value_by_variable


def entered_folder(program: str, arguments: list[str], environment: dict[str, str]) -> str:
    """The folder a `cd`, a `pushd` or a `popd` enters."""
    names = [argument for argument in arguments if argument == "-" or not argument.startswith("-")]
    if program == "popd" or names[:1] == ["-"]:
        return environment["OLDPWD"]
    return placed(names[0] if names else "~", environment["PWD"])


def placed(name: str, folder: str) -> str:
    """The path a name reaches from `folder`. A name that starts with an unknown variable can be anywhere: it goes to the
    root, outside every folder a hook guards."""
    return os.path.join("/" if name.startswith(("$", "`")) else folder, os.path.expanduser(name))


def without_literals(command: str) -> str:
    """The command without the characters a shell leaves as written: the single-quoted texts and the escaped characters. The
    bodies of the heredocs go first, since an apostrophe in one opens no quote."""
    without_bodies = HEREDOC.sub(lambda heredoc: heredoc["rest"], command)
    return QUOTED.sub(lambda part: ESCAPED.sub("", part[0]) if part[0].startswith('"') else "", without_bodies)


def split_redirects(step: list[str]) -> tuple[list[str], list[str], list[str]]:
    """The step's words, without its leading variable assignments, the files its redirects write, and the files and scripts
    they read."""
    words, targets, inputs, index = [], [], [], 0
    while index < len(step):
        token = step[index]
        if token in REDIRECTS and index + 1 < len(step):
            targets.append(step[index + 1])
            index += 2
            continue
        if re.fullmatch(r"[<>&]+", token) and token != "&":
            if token in {"<", "<<"}:
                inputs += step[index + 1:index + 2]
            index += 2
            continue
        words.append(token)
        index += 1
    return unwrapped(words), targets, inputs


def unwrapped(words: list[str]) -> list[str]:
    """The command a wrapper runs: without leading variable assignments and `sudo`, `env`, `timeout 5`, `nice -n 5`,
    `nohup`, `then`, `do` and the like."""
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


def applied_patch_paths(step: Step) -> list[str]:
    """The files a `git apply` or `patch` changes, read from the patch file or from the command's own heredoc."""
    if step.program == "git" and "apply" in step.arguments:
        arguments = step.arguments[step.arguments.index("apply") + 1:]
        if any(argument in {"--check", "--stat", "--numstat", "--summary"} for argument in arguments):
            return []
        patches = [argument for argument in arguments if not argument.startswith("-")]
    elif step.program == "patch":
        if "--dry-run" in step.arguments:
            return []
        patches = option_value(step.arguments, "-i", "--input")
        targets = [argument for argument in step.arguments if not argument.startswith("-") and argument not in patches]
        if targets:
            return targets[:1] + patched_paths_of(targets[1:2], step.folder)
    else:
        return []
    return patched_paths_of(patches + step.inputs, step.folder)


def patched_paths_of(patches: list[str], folder: str) -> list[str]:
    """The files the patch files change, read from `folder`; a patch that cannot be read adds none."""
    paths = []
    for patch in patches:
        try:
            paths.extend(patched_paths(Path(placed(patch, folder)).read_text(errors="replace")))
        except OSError:
            continue
    return paths


def invocations(command: str) -> list[list[str]]:
    """Each simple command's words, program first, without redirects, leading variable assignments and wrappers, and
    with a `bash -c` script replaced by the commands it runs."""
    found = []
    for words in (split_redirects(step)[0] for step in steps(command)):
        script = nested_script(words)
        if script is not None:
            found.extend(invocations(script))
        elif words:
            found.append(words)
    return found


def nested_script(words: list[str]) -> str | None:
    """The commands a step runs through `bash -c`, `eval` and the like."""
    program = PurePath(words[0]).name if words else ""
    return inline_script(program, words[1:]) if program in SHELLS | {"eval"} else None


def nested_scripts(command: str) -> list[str]:
    """The scripts the command runs through `bash -c` and the like."""
    scripts = (nested_script(split_redirects(step)[0]) for step in steps(command))
    return [script for script in scripts if script is not None]


def copies(command: str, cwd: str = ".") -> list[tuple[list[str], str]]:
    """The paths of the sources and of the destination of each `cp`, `mv`, `install`, `rsync`, `ditto` or `ln`."""
    found = []
    for step in steps_from(command, cwd):
        if step.program in {"cp", "mv", "install", "rsync", "ditto", "ln"}:
            paths = [placed(argument, step.folder) for argument in step.arguments if not argument.startswith("-")]
            if len(paths) >= 2:
                found.append((paths[:-1], paths[-1]))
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
    place, the files a `git apply` or `patch` changes, and the files a Python or Node script opens for writing by a literal
    path, inline (`-c`, `-e`) or fed by a heredoc."""
    paths = []
    for step in steps_from(command, cwd):
        program, arguments = step.program, step.arguments
        written_names = step.targets + [next(filter(None, groups)) for script in step.inputs
                                        for groups in SCRIPT_WRITE.findall(script)]
        if program in {"tee", "sponge", "ed", "ex"}:
            written_names += [argument for argument in arguments if not argument.startswith("-")]
        elif program == "dd":
            written_names += [argument[3:] for argument in arguments if argument.startswith("of=")]
        elif program == "curl":
            written_names += option_value(arguments, "-o", "--output")
            if "-O" in arguments or "--remote-name" in arguments:
                written_names += [PurePath(argument.split("?")[0]).name for argument in arguments
                                  if argument.startswith(("http://", "https://"))]
        elif program == "wget":
            written_names += option_value(arguments, "-O", "--output-document")
        elif program in {"git", "patch"}:
            written_names += applied_patch_paths(step)
            if HEREDOC.search(command) and (program == "patch" or "apply" in arguments):
                written_names += patched_paths(command)
        elif is_in_place(program, arguments):
            written_names += file_arguments(arguments)
        paths += [placed(name, step.folder) for name in written_names if name]
    return [path for path in paths if not path.startswith("/dev/")]


def read_paths(command: str, cwd: str) -> list[str]:
    """The files the command prints whole or in part: the arguments of `cat`, `head`, `tail` and the like, and of a
    `sed` that does not edit in place, with the files a pattern such as `*.md` matches."""
    paths = []
    for step in steps_from(command, cwd):
        read_names = []
        if step.program in READERS:
            read_names = [argument for argument in step.arguments if not argument.startswith("-")]
        elif step.program == "sed" and not is_in_place(step.program, step.arguments):
            read_names = file_arguments(step.arguments)
        for path in (placed(name, step.folder) for name in read_names):
            paths += sorted(glob.glob(path)) or [path]
    return paths
