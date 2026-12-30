"""PreToolUse hook: refuse a shell command that runs python from stdin: `python -`, a python with no script at all
(`python <<EOF`, `python < file`, `... | python`, `python` alone), and the same with the interpreter given by a full
path, in quotes or in a shell variable (`"$PY" -`), behind a wrapper (env, sudo, time, nice, timeout), or in the text
handed to a shell (`bash -c "python -"`), anywhere in a command of several lines.
In some harness shells a python that reads its script from stdin never gets an end of input and hangs the call.
Write a script file and run it instead.

Reads the hook's JSON on stdin; exit 2 with a reason on stderr blocks the call; exit 0 lets it run.
It needs _shell.py beside it. Settings may run this file, or pre_tool.py, which runs it only when the text can matter.
Selftest: <python> no_python_stdin.py selftest (its cases are in test_no_python_stdin.py, which is not installed).
Standard library only; nothing in it depends on the host or the project.
"""
import json
import os
import re
import sys

try:
    from _shell import (EVALS, SHELLS, base_name, lead, read_commands,
                        strip_heredoc_bodies)
except ImportError:
    if __name__ != "__main__":
        raise
    print("no_python_stdin hook inactive: _shell.py is missing beside it", file=sys.stderr)
    sys.exit(1)

# python, python3, python3.12, py, optionally a path or .exe, then a lone "-" as an argument
# (used on a text the reader below could not read as its shell will, and on the arguments of ssh, docker and the like)
# only where a command starts (line start, after ; & | ( or a backtick) or after a path separator, so prose
# that mentions "python -" inside a note or commit message is not blocked
PAT = re.compile(r"(?:^|[;&|(`]\s*|[/\\])(?:python(?:3(?:\.\d+)?)?|py)(?:\.exe)?\s+(?:-[A-Za-z]+\s+)*-(?=\s|$|<|\||;|&|\))",
                 re.MULTILINE)

REASON = ("Blocked: `python -` reads the script from stdin, which can hang the call in this shell. "
          "Write the script to a file (a scratch folder is fine) and run it by path: `<python> <file>`. "
          "If it was a stray probe, delete it and run the rest of the command. "
          "(The same holds for a python with no script: `python <<EOF`, `python < file`, `... | python`.)")


# --- the command read word by word: a quoted path, a variable, a wrapper, no `-` at all
INTERPRETER = re.compile(r"(?:python(?:3(?:\.\d+)?)?|py)(?:\.exe)?", re.I)
PY_VARIABLE = re.compile(r"(?:\w*_)?py(?:thon)?(?:3|_?exe|_?bin)?", re.I)  # a variable's name that says python
VARIABLE = re.compile(r"\$(?:env:)?\{?(\w+)\}?", re.I)
ASSIGN = re.compile(r"\$?(\w+)=(.*)", re.S)
STDIN_FILES = ("-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0")
SHELL_CODE = re.compile(r"-[a-z]*c|-com[a-z]*|/c|/k", re.I)  # bash -c, bash -lc, powershell -Command, cmd /c
WINDOWS_SHELLS = ("cmd", "powershell", "pwsh")  # they take the rest of the line as the command; bash -c takes one word
PLAIN_WORD = re.compile(r"[^\s;|&()<>#`\"']+")
# a `\\"` that ends a word: in PowerShell and cmd the backslash is a character of the path and the quote closes there
ODD_QUOTE = re.compile(r"\\\"\s*(?:[;|&)\n]|$)")


def is_interpreter(word: str) -> bool:
    return bool(INTERPRETER.fullmatch(re.split(r"[/\\]", word)[-1]))


def reads_stdin(words: list, known: set, depth: int = 0) -> bool:
    """True when this simple command is a python with no script, no -c and no -m: it reads its program from stdin.
    `known` holds the variables an earlier part of the same text set to an interpreter, and is added to here."""
    words = list(words)
    if len(words) > 2 and words[0].startswith("$") and words[1] == "=":  # PowerShell: $py = "C:/.../python.exe"
        words = [words[0] + "=" + words[2]] if len(words) == 3 else words[2:]
    while words:
        m = ASSIGN.fullmatch(words[0])
        if not m:
            break
        if is_interpreter(m.group(2)):
            known.add(m.group(1).lower())
        words.pop(0)
    at, how = lead(words)
    if at >= len(words) or any(base_name(w) == "xargs" for w in words[:at]):
        return False  # xargs gives python its arguments, not its program
    args = words[at + 1:]
    if how == "runner":
        name = base_name(words[at])
        if name in EVALS:
            return depth < 3 and blocked(" ".join(args), depth + 1)
        if name in SHELLS:
            k = next((k for k, a in enumerate(args) if SHELL_CODE.fullmatch(a)), None)
            if k is None or depth >= 3:
                return False
            code = args[k + 1:]
            if name in WINDOWS_SHELLS and len(code) > 1:  # cmd /c python x.py: the rest of the line is the command
                return blocked(" ".join(a if PLAIN_WORD.fullmatch(a) else '"' + a.replace('"', '\\"') + '"' for a in code), depth + 1)
            return any(blocked(a, depth + 1) for a in code[:1])
        return any(PAT.search(a) for a in args)
    if how == "unsure":  # only the plain form: the interpreter, its options, `-`
        k = next((k for k, w in enumerate(words) if k and is_interpreter(w)), len(words))
        rest = [w for w in words[k + 1:] if w == "-" or not w.startswith("-")]
        return rest[:1] == ["-"]
    v = VARIABLE.fullmatch(words[at])
    if not (v and (PY_VARIABLE.fullmatch(v.group(1)) or v.group(1).lower() in known) or is_interpreter(words[at])):
        return False
    while args:
        a = args.pop(0)
        if a in STDIN_FILES:
            return True
        if not a.startswith("-") or a.startswith("--") or re.fullmatch(r"-0p?|-[A-Za-z]*[cmVh?].*", a) and a[1] not in "WX":
            return False  # a script, --version, -c, -m, -V, -h, the py launcher's -0p
        if a in ("-W", "-X") and args:
            args.pop(0)
    return True


def blocked(cmd: str, depth: int = 0) -> bool:
    if not isinstance(cmd, str):
        return False
    text, known = strip_heredoc_bodies(cmd), set()
    try:
        commands, closed = read_commands(text)
        if any([reads_stdin(w, known, depth) for w in commands]):
            return True
    except (IndexError, TypeError):  # a text no shell would read either
        closed = False
    # quoted text is not a command; where the quotes could not be paired for sure, the raw text is searched
    return (not closed or bool(ODD_QUOTE.search(text))) and bool(PAT.search(text))


def decide(raw: str, err=None) -> int:
    """2 with the reason on stderr for a call to refuse, else 0. What is not a tool call with a command is let run."""
    try:
        data = json.loads(raw)
    except Exception:
        return 0
    inp = data.get("tool_input") if isinstance(data, dict) else None
    if isinstance(inp, dict) and blocked(inp.get("command")):
        print(REASON, file=err or sys.stderr)
        return 2
    return 0


run = decide  # what pre_tool.py calls


def selftest() -> int:
    if not os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_no_python_stdin.py")):
        print("no_python_stdin selftest: not run, its cases are in hooks/test_no_python_stdin.py of the Foundry repository")
        return 2
    from test_no_python_stdin import cases
    return cases()


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        return selftest()
    return decide(sys.stdin.buffer.read().decode("utf-8", "replace"))


if __name__ == "__main__":
    sys.exit(main())
