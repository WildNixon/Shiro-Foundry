"""Tests for the no_python_stdin PreToolUse hook as a project's settings run it.

    <python> test_no_python_stdin.py

Takes the hook command from settings.example.json beside this file (or, when the hooks are installed in a
project's .claude/hooks, from that project's .claude/settings.json), puts this interpreter in place of the
`<python>` placeholder, and runs it in the shell the harness runs hook commands in, with CLAUDE_PROJECT_DIR set
to a scratch copy that has the hook file and to one that does not:
- a missing hook file lets every call run (exit 0), where a bare `<python> <file>` command exits 2 and blocks
  every call;
- a missing interpreter says the hook is inactive (exit 1, which does not block);
- with the file, a `python -` command is blocked (exit 2) and an ordinary one runs (exit 0);
- heredoc data that has a `python -` line is not blocked;
then runs the hook's own selftest. Everything it writes is in a temp folder.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLACEHOLDER = "<python>"
MARK = "reads the script from stdin"  # a piece of the hook's own reason


def hook_shell():
    """The shell hook commands run in: CLAUDE_CODE_GIT_BASH_PATH when set; on Windows the bash that ships beside
    git (a bash.exe in the system folder is a launcher for another system, not this shell); else bash, else sh."""
    env = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if env and Path(env).is_file():
        return env
    if os.name == "nt":
        git = shutil.which("git")
        for parent in Path(git).resolve().parents if git else []:
            for cand in (parent / "bin" / "bash.exe", parent / "usr" / "bin" / "bash.exe"):
                if cand.is_file():
                    return str(cand)
        return None
    return shutil.which("bash") or shutil.which("sh")


def settings_file():
    """The project's own settings when these tests lie in <project>/.claude/hooks, else the example beside them."""
    own = HERE.parent / "settings.json"
    if HERE.parent.name == ".claude" and own.is_file():
        return own
    return HERE / "settings.example.json"


def hook_entry(hook_name, interpreter=None):
    """(matcher, command) of the PreToolUse entry that runs `hook_name`, itself or through pre_tool.py, with the
    placeholder filled in."""
    f = settings_file()
    settings = json.loads(f.read_text(encoding="utf-8"))
    py = interpreter or Path(sys.executable).as_posix()
    for entry in settings["hooks"]["PreToolUse"]:
        for h in entry["hooks"]:
            if hook_name in h.get("command", "") or "pre_tool.py" in h.get("command", ""):
                return entry["matcher"], h["command"].replace(PLACEHOLDER, py)
    raise SystemExit(f"no {hook_name} hook in {f}")


# Each of these once fooled a body-strip into dropping the later `python -` line (fail open).
# The first three have no delimiter line and are kept whole (fail closed). The CRLF case finds its end line
# with the \r ignored, so the `python -` after it is a command and is blocked.
OPEN_BAD = ["echo $((x<<y))\npython -", "echo \"use <<EOF here\"\npython -", "# see <<EOF\npython -",
          "cat <<EOF\r\nx\r\nEOF\r\npython -\r"]
# a fake `<<EOF` in quotes or a comment, then a real heredoc ending EOF, must not swallow the `python -` between them
FAKE_BAD = ["echo \"<<EOF\"\npython -\ncat <<EOF\nx\nEOF", "echo '<<EOF'\npython -\ncat <<EOF\nx\nEOF",
            "# see <<EOF\npython -\ncat <<EOF\nx\nEOF", "ls # <<EOF\npython -\ncat <<EOF\nx\nEOF"]
# bash ends each body at the whole word, not at a prefix of it
WORD_BAD = ["cat <<E\"OF\"\nx\nEOF\npython -\nE", "cat <<EOF-1\nx\nEOF-1\npython -\nEOF",
          "cat <<E$x\nx\nE$x\npython -\nE", "cat <<EOF.x\nx\nEOF.x\npython -\nEOF"]
# a backslash-newline joins the opener line with the next, which bash runs as a command
JOIN_BAD = ["cat <<EOF \\\n&& python -\nx\nEOF", "cat <<EOF \\\r\n&& python -\r\nx\r\nEOF\r"]


def cases() -> int:
    """The hook's decision on each form, in this process (`no_python_stdin.py selftest` runs this)."""
    from no_python_stdin import blocked
    bad = ["python - <<'EOF'\nprint(1)\nEOF", "cd x && python -", "python3 - < a.py", "py -", "python -I - <<EOF",
           "C:/Python312/python.exe - <<EOF", "echo hi | python -", "(python -)"]
    good = ["python -m pytest", "python -c 'print(1)'", "python tools/office.py roster", "python -I x.py",
            "git log -- a.py", "python script.py -", "pip install x", "python3 -V", "grep 'python -' notes.md",
            "python tools/board.py note --by X \"a hook refusing python - in a shell\"",
            "git commit -m \"hook: no python - in a shell\"",
            # heredoc data is not a command
            "cat > cases.txt <<'EOF'\npython - <<X\npy -\nEOF", "cat > a.md <<-EOF\n\tpython -\n\tEOF\nls",
            "git commit -F - <<'EOF'\nfix\n\npython - hung here\nEOF"]
    bad += ["cat > a <<EOF\nx\nEOF\npython - <<EOF\nprint(1)\nEOF",  # a command after a heredoc's end still counts
            "python - <<'EOF'\npython -\nEOF", "cat <<A <<B\na\nA\nb\nB\npython -"]
    bad += OPEN_BAD
    good += ["cat <<EOF\r\nx\r\nEOF\r\nls\r"]  # a CRLF heredoc ends at `EOF\r`; its data is still data
    bad += FAKE_BAD + WORD_BAD + JOIN_BAD
    # still heredocs: inside "$( )", in $( ) and backticks, a redirect after the word, a `#` mid-word
    good += ["git commit -m \"$(cat <<'EOF'\nfix\npython - hung\nEOF\n)\"", "x=$(cat <<EOF\npython -\nEOF\n)",
             "cat <<EOF>f\npython -\nEOF", "echo a#b; cat <<EOF\npython -\nEOF", "echo \"#\" 'x' <<<s; cat <<EOF\npy -\nEOF"]
    # the interpreter by its path, in quotes, in a variable; no `-` at all; anywhere in a command of several lines
    bad += ['"$PY" -', "$PYTHON - <<'EOF'\nx\nEOF", "${py} -I -", '"C:/Program Files/Python312/python.exe" -',
            "P=/usr/bin/python3; $P - < a.py", "A=1 python3 -", "ls\ncd x\npython.exe - <<EOF\nx\nEOF\nls",
            "python <<'EOF'\nprint(1)\nEOF", "python3 < /dev/null", "cat a.py | python", "python", "ls; python -I < a.py",
            "x=$(python <<EOF\nprint(1)\nEOF\n)", "echo \"$(cat a | python3)\"", "timeout 5 python -", "env python <a.py",
            "if true; then python -; fi", "$py = \"C:/Python312/python.exe\"; & $py -", "python 2>&1 | head", "python -X utf8 -",
            "/usr/bin/python3.12 -W ignore < x"]
    good += ['"$PY" x.py -', "$PYTHON -m pytest -q", '"C:/Program Files/Python312/python.exe" a.py < in.txt',
             "python -m json.tool < a.json", "cat a.json | python -c 'import sys'", "cat a | python x.py", "which python",
             "command -v python", "python --version", "python -V 2>&1", "python -VV", "$EDITOR -", "tar -xf - ",
             "board.py log add --done \"a | python | b\"", "echo 'x; python'", "python \\\n  x.py", "python -Ic 'x'",
             "for f in *.py; do python \"$f\"; done", "FOO=python bar", "python -X utf8 x.py", "(cd a && python x.py)",
             "echo \"$(python x.py) | python\"", "python -W ignore -m x", "# python\nls", "echo it\\'s | cat", "python x.py &> log",
             "git commit -m 'one\ntwo | python\nthree'"]
    # behind a wrapper with its options; handed to a shell; stdin named as a file; a lone &
    bad += ["PYTHONPATH=. python - <<EOF\nx\nEOF", "env python3 -", "time python -", "python3 -W ignore -", "echo x | python3",
            "python3 < s.py", "env -i python -", "env -u X python3 -", "env - python -", "time -p python -", "nice -n 5 python -",
            "nice python -", "nice -5 python -", "sudo -u bob python3 -", "sudo -E python -", "stdbuf -oL python -",
            "timeout -k 5 10 python -", "setsid python -", "exec -a x python", "/usr/bin/env python3 -",
            "python /dev/stdin <<EOF\nx\nEOF", "bash -c 'python -'", "bash -lc 'cd x; python -'", "bash -c \"sh -c 'python -'\"",
            "bash -c python", "powershell -Command \"python -\"", "eval 'python -'", "ssh h 'cd x; python3 -'", "echo x |& python",
            "ls & python -", "! python -", "{ python -; }", "FOO=\"a b\" python3 -", "$out = python -",
            # a path that closes on a backslash (PowerShell), and a quote left open: the raw text is searched
            "cd \"C:\\d\\\"; python -; cd \"C:\\e\\\"", "echo it's\npython -"]
    # a quoted text is not a command, whatever it says
    good += ["git commit -m \"fix\npython - hung\"", "echo \"a; python - b\"", "grep 'x|python -' f", "python -?", "echo a >| python",
             "sudo apt install python", "sudo --user=bob apt install python", "PY=(python3 -u)", "cat l | xargs python",
             "bash x.sh python", "bash -c 'python x.py'", "env", "ssh h 'ls'", "env -i python x.py", "timeout 5 python x.py < f"]
    # cmd and PowerShell take the rest of the line as the command, not one word of it; what only looks like a bare python
    bad += ["cmd /c python -", "cmd.exe /c cd x && python -", "pwsh -Command py -3 -", "python < <(cat a.py)", "cat <(python -)",
            "gtimeout 5 python -"]
    good += ["cmd /c python x.py", "cmd.exe /c py -3 -m pytest", "powershell -Command python x.py", "cmd /c python -c \"import a; b\"",
             "python <(cat <<'EOF'\nprint(1)\nEOF\n)", "py -0p", "py -0", "gtimeout 5 python x.py"]
    fails = [c for c in bad if not blocked(c)] + [c for c in good if blocked(c)]
    for c in fails:
        print("FAIL", repr(c))
    # one long word (a file's data on the command line) is read in one step; character by character it took over 20 s
    t0 = time.perf_counter()
    long_ok = blocked("python x.py '" + "a " * 1000000 + "'; python -") and time.perf_counter() - t0 < 10
    if not long_ok:
        print("FAIL a 2 MB quoted word")
    print(f"no_python_stdin selftest: {len(bad) + len(good) - len(fails) + long_ok} ok, {len(fails) + (not long_ok)} failed")
    return 1 if fails or not long_ok else 0


def main() -> int:
    shell = hook_shell()
    if not shell:
        print("test_no_python_stdin: no shell found to run the hook command in; set CLAUDE_CODE_GIT_BASH_PATH")
        return 1
    _, cmd = hook_entry("no_python_stdin.py")
    py = Path(sys.executable).as_posix()
    bare = f'"{py}" "$CLAUDE_PROJECT_DIR/.claude/hooks/pre_tool.py"'  # a command with no guard for a missing file
    tmp = Path(tempfile.mkdtemp(prefix="hook-test-"))
    ok, bad = [], []

    def expect(name, cond, detail=""):
        (ok if cond else bad).append(name)
        print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f": {detail}"))

    try:
        with_dir, without_dir = tmp / "with", tmp / "without"
        (with_dir / ".claude" / "hooks").mkdir(parents=True)
        without_dir.mkdir()
        for f in ("no_python_stdin.py", "_shell.py", "pre_tool.py"):
            shutil.copy2(HERE / f, with_dir / ".claude" / "hooks" / f)

        def run(command, project, shell_cmd):
            payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": shell_cmd}})
            r = subprocess.run([shell, "-c", command], input=payload, capture_output=True, text=True,
                               env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)}, timeout=60)
            return r.returncode, r.stderr

        stdin_cmd = "python - <<'EOF'\nprint(1)\nEOF"
        data_cmd = "cat > cases.txt <<'EOF'\npython - <<X\nEOF"
        rc, err = run(cmd, without_dir, "ls")
        expect("a missing hook file lets an ordinary call run (exit 0)", rc == 0, f"{rc} {err}")
        rc, err = run(cmd, without_dir, stdin_cmd)
        expect("a missing hook file blocks nothing (exit 0)", rc == 0, f"{rc} {err}")
        rc, err = run(bare, without_dir, "ls")
        expect("control: a command without the guard blocks every call when the file is missing (exit 2)", rc == 2, f"{rc} {err}")
        _, gone = hook_entry("no_python_stdin.py", (tmp / "no-such-python").as_posix())
        rc, err = run(gone, with_dir, stdin_cmd)
        expect("a missing interpreter says the hook is inactive (exit 1: the call is not blocked)",
               rc == 1 and "inactive" in err, f"{rc} {err}")
        rc, err = run(cmd, with_dir, stdin_cmd)
        expect("with the file, `python -` is blocked (exit 2, the hook's reason)", rc == 2 and MARK in err, f"{rc} {err}")
        rc, err = run(cmd, with_dir, "python tools/office.py roster")
        expect("with the file, an ordinary python call runs (exit 0)", rc == 0, f"{rc} {err}")
        rc, err = run(cmd, with_dir, data_cmd)
        expect("heredoc data with a `python -` line runs (exit 0)", rc == 0, f"{rc} {err}")
        rc, err = run(cmd, with_dir, data_cmd + "\npython -")
        expect("a `python -` command after the heredoc ends is still blocked", rc == 2, f"{rc} {err}")
        for name, shell_cmd in [("an interpreter in a variable", 'PY=/usr/bin/python3\n"$PY" - <<\'EOF\'\nprint(1)\nEOF'),
                                ("a python with no script, fed a file", "python < a.py"),
                                ("a python at the end of a pipe", "cat a.py | python3")]:
            rc, err = run(cmd, with_dir, shell_cmd)
            expect(name + " is blocked (exit 2), and the reason says what to do with a stray probe",
                   rc == 2 and MARK in err and "stray probe" in err, f"{rc} {err}")
        # A `<<word` the body-strip could take for a heredoc must not hide a later `python -`. The first three have
        # no end line and fail closed (the whole command is checked); the CRLF one is not fail-closed: its end line
        # `EOF\r` matches with the \r ignored, and the `python -` after it is still blocked. Each is also in the
        # hook selftest's `bad`.
        cases = [("a shift in $((x<<y))", "echo $((x<<y))\npython -"),
                 ("<<EOF inside quotes", "echo \"use <<EOF here\"\npython -"),
                 ("<<EOF in a comment", "# see <<EOF\npython -"),
                 ("a CRLF heredoc (end line EOF\\r matched)", "cat <<EOF\r\nx\r\nEOF\r\npython -\r"),
                 ("a quoted <<EOF before a real heredoc", "echo \"<<EOF\"\npython -\ncat <<EOF\nx\nEOF"),
                 ("a comment <<EOF before a real heredoc", "# see <<EOF\npython -\ncat <<EOF\nx\nEOF"),
                 ("a quoted part in the end word", "cat <<E\"OF\"\nx\nEOF\npython -\nE"),
                 ("a dash in the end word", "cat <<EOF-1\nx\nEOF-1\npython -\nEOF"),
                 ("a backslash after the opener", "cat <<EOF \\\n&& python -\nx\nEOF")]
        for name, shell_cmd in cases:
            rc, err = run(cmd, with_dir, shell_cmd)
            expect(name + ", then `python -`: blocked (exit 2)", rc == 2 and MARK in err, f"{rc} {err}")
        rc, err = run(cmd, with_dir, "cat <<EOF\r\npython -\r\nEOF\r\nls\r")
        expect("CRLF heredoc data with a `python -` line runs (exit 0)", rc == 0, f"{rc} {err}")
        # settings from before pre_tool.py name the hook itself; the hook and _shell.py are all it needs
        alone = tmp / "alone" / ".claude" / "hooks"
        alone.mkdir(parents=True)
        for f in ("no_python_stdin.py", "_shell.py"):
            shutil.copy2(HERE / f, alone / f)
        direct = bare.replace("pre_tool.py", "no_python_stdin.py")
        rc, err = run(direct, tmp / "alone", stdin_cmd)
        rc2, err2 = run(direct, tmp / "alone", "ls")
        expect("run by its own name with only _shell.py beside it, the hook blocks and lets run as before",
               rc == 2 and MARK in err and rc2 == 0 and not err2.strip(), f"{rc} {err} {rc2} {err2}")
        for what, text in (("a list", "[1]"), ("a command that is a number", '{"tool_name": "Bash", "tool_input": {"command": 7}}'),
                           ("a tool_input that is a text", '{"tool_name": "Bash", "tool_input": "python -"}'), ("null", "null"),
                           ("a tool_input that is a list", '{"tool_name": "Bash", "tool_input": ["python -"]}'), ("no JSON", "{")):
            r = subprocess.run([sys.executable, str(alone / "no_python_stdin.py")], input=text, capture_output=True, text=True)
            expect(f"a payload that is {what} runs (exit 0), with no traceback", r.returncode == 0 and not r.stderr, r.stderr[-200:])
        (alone / "_shell.py").unlink()
        rc, err = run(direct, tmp / "alone", stdin_cmd)
        expect("without _shell.py the hook says it is inactive (exit 1: the call runs)",
               rc == 1 and "inactive" in err and "Traceback" not in err, f"{rc} {err}")
        st = subprocess.run([sys.executable, str(HERE / "no_python_stdin.py"), "selftest"], capture_output=True, text=True)
        print(st.stdout.strip())
        expect("the hook's own selftest passes", st.returncode == 0, st.stdout)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"test_no_python_stdin: {len(ok)} ok, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
