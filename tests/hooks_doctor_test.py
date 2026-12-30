#!/usr/bin/env python3
"""What `founder.py doctor` says of the hooks, and that an install brings what they need: `python tests/hooks_doctor_test.py`.

  - `install.py --hooks` copies the entry, both hooks and the reader they share, and none of the test files;
  - doctor reads the settings, names a `<python>` placeholder, an interpreter that is not there, a matcher that
    leaves the hook out and a command whose file is missing, and runs each hook's command once on a sample call;
  - settings that name a hook's own script, from before the one entry, are read the same way.

A scratch project in a temp folder; nothing is written outside it.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
from founder import hook_shell  # noqa: E402

FAILS, OK = [], 0
PY = Path(sys.executable).as_posix()


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1200:]}" if got is not None else ""))


def main():
    if not hook_shell():
        print("hooks_doctor_test: no shell found to run a hook command in; set CLAUDE_CODE_GIT_BASH_PATH")
        return 1
    with tempfile.TemporaryDirectory(prefix="foundry-hooks-") as td:
        root = Path(td).resolve() / "my proj"
        root.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        env.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")

        def run(*args):
            r = subprocess.run([sys.executable, *map(str, args)], cwd=str(root), env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=300)
            return (r.stdout or "") + (r.stderr or "")

        out = run(REPO / "install.py", "--project", root, "--skills", "none", "--hooks")
        hooks = root / ".claude" / "hooks"
        check("install.py --hooks copies the entry, both hooks and their shared reader, and no test file",
              sorted(f.name for f in hooks.glob("*.py")) == ["_shell.py", "graph_readonly.py", "no_python_stdin.py", "pre_tool.py"], out)

        # python's compiled copies must not be untracked files: a counted run needs a clean tree. Run without the
        # variable every other test sets, which would hide it
        plain = {k: v for k, v in env.items() if k != "PYTHONDONTWRITEBYTECODE"}
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.excludesFile="]
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
            subprocess.run([*git, *args], cwd=str(root), env=plain, capture_output=True, timeout=60)
        subprocess.run([sys.executable, str(hooks / "pre_tool.py"), "no_python_stdin"], cwd=str(root), capture_output=True, timeout=60,
                       env={**plain, "CLAUDE_PROJECT_DIR": str(root)}, input=b'{"tool_name": "Bash", "tool_input": {"command": "python x.py"}}')
        st = subprocess.run([*git, "status", "--porcelain", "--untracked-files=all"], cwd=str(root), env=plain, capture_output=True,
                            text=True, timeout=60)
        check("a hook that ran leaves the project's tree clean", (hooks / "__pycache__").is_dir() and st.returncode == 0 and not st.stdout,
              f"{st.stdout}{st.stderr}")
        (hooks / ".gitignore").write_text("mine\n", encoding="utf-8")
        out = run(REPO / "install.py", "--project", root, "--skills", "none", "--hooks", "--force")
        check("a .gitignore of the project's own there is left alone, with --force too",
              (hooks / ".gitignore").read_text(encoding="utf-8") == "mine\n", out)

        def doctor(settings, profile=None, name="settings.json"):
            """The doctor's lines about the hooks, with these settings (a dict, a text, or None for no file)."""
            for f in ("settings.json", "settings.local.json"):
                (root / ".claude" / f).unlink(missing_ok=True)
            if settings is not None:
                text = settings if isinstance(settings, str) else json.dumps(settings)
                (root / ".claude" / name).write_text(text, encoding="utf-8")
            toml = root / ".foundry" / "foundry.toml"
            toml.unlink(missing_ok=True)
            if profile is not None:
                toml.parent.mkdir(exist_ok=True)
                toml.write_text(profile, encoding="utf-8")
            out = run(root / "scripts" / "foundry" / "founder.py", "doctor")
            return [line for line in out.splitlines() if "hook" in line and "gate" not in line] or [out]

        def both(kind, lines, words):
            return all(any(line.startswith(kind) and h in line and words in line for line in lines)
                       for h in ("graph_readonly.py", "no_python_stdin.py"))

        example = json.loads((REPO / "hooks" / "settings.example.json").read_text(encoding="utf-8"))
        text = json.dumps(example)
        good = text.replace("<python>", PY)

        def entry(command, matcher="Edit|Write|NotebookEdit|Bash|PowerShell"):
            return {"hooks": {"PreToolUse": [{"matcher": matcher, "hooks": [{"type": "command", "command": command}]}]}}

        lines = doctor(None)
        check("copied and not switched on: a note for each", both("note", lines, "does not run it"), lines)
        lines = doctor(good)
        check("the example's block with an interpreter: both are ok, tried on a sample call", both("ok", lines, "refused a sample call"), lines)
        lines = doctor(good, name="settings.local.json")
        check("... and in settings.local.json", both("ok", lines, "refused a sample call"), lines)
        lines = doctor(text)
        check("the <python> placeholder still there: a PROBLEM for each", both("PROBLEM", lines, "<python> placeholder"), lines)
        lines = doctor(text.replace("<python>", (root / "no-such-python").as_posix()))
        check("an interpreter that is not there: a PROBLEM that repeats what the hook command says",
              both("PROBLEM", lines, "inactive: interpreter"), lines)
        lines = doctor(good[:-3])
        check("settings that are not JSON: a PROBLEM, and no hook counts as run", any(x.startswith("PROBLEM") and "settings.json is not valid JSON" in x for x in lines)
              and both("note", lines, "does not run it"), lines)
        for odd in ("[]", '{"hooks": []}', '{"hooks": {"PreToolUse": {"a": 1}}}', '{"hooks": {"PreToolUse": [7, {"hooks": 3}, {"hooks": [4, {"command": 5}]}]}}'):
            lines = doctor(odd)
            check(f"settings of an odd shape do not stop doctor: {odd}", both("note", lines, "does not run it") and "Traceback" not in " ".join(lines), lines)
        lines = doctor(entry(f'"{PY}" "$CLAUDE_PROJECT_DIR/.claude/hooks/graph_readonly.py"'))
        check("settings that name one hook's own script: that one is ok, the other is noted as not run",
              any(x.startswith("ok") and "graph_readonly.py installed" in x for x in lines)
              and any(x.startswith("note") and "no_python_stdin.py is in .claude/hooks but" in x for x in lines), lines)
        lines = doctor(entry(f'"{PY}" "$CLAUDE_PROJECT_DIR/.claude/hooks/pre_tool.py" no_python_stdin'))
        check("the entry with one hook named runs only that one",
              any(x.startswith("ok") and "no_python_stdin.py installed" in x for x in lines)
              and any(x.startswith("note") and "graph_readonly.py is in .claude/hooks but" in x for x in lines), lines)
        lines = doctor(entry(f'"{PY}" "$CLAUDE_PROJECT_DIR/.claude/hooks/pre_tool.py"', "Bash"))
        check("a matcher without Edit: a PROBLEM for the graph's hook, the other is ok",
              any(x.startswith("PROBLEM") and "graph_readonly.py" in x and "Edit does not reach" in x for x in lines)
              and any(x.startswith("ok") and "no_python_stdin.py" in x for x in lines), lines)
        for matcher in ("Edit, Bash", "^(Ed|Ba)", ".*", "*", ""):
            lines = doctor(entry(f'"{PY}" "$CLAUDE_PROJECT_DIR/.claude/hooks/pre_tool.py"', matcher))
            check(f"a matcher that takes in both tools is no trouble: {matcher!r}", both("ok", lines, "refused a sample call"), lines)
        lines = doctor("\ufeff" + good)
        check("settings that start with a BOM are read", both("ok", lines, "refused a sample call"), lines)
        lines = doctor({**json.loads(good), "disableAllHooks": True})
        check("disableAllHooks is a PROBLEM", any(x.startswith("PROBLEM") and "disableAllHooks" in x for x in lines), lines)
        lines = doctor(entry(f'"{PY}" "$CLAUDE_PROJECT_DIR/.claude/hooks/old/graph_readonly.py"'))
        check("a bare command on a file that is not there: a PROBLEM that says every call is refused",
              any(x.startswith("PROBLEM") and "refuses every call" in x for x in lines), lines)
        lines = doctor(good, '[paths]\nflow = "plan/flow"\n')
        check("a project that moved paths.flow is tried on its own graph", both("ok", lines, "refused a sample call"), lines)
        lines = doctor(good, '[hooks]\nprotect = ["data/ledger.v1.json"]\n')
        check("... and one with its own hooks.protect on the first file of it", both("ok", lines, "refused a sample call"), lines)
        lines = doctor(good, "[hooks]\nprotect = []\n")
        check("an empty hooks.protect is a note", any(x.startswith("note") and "protects nothing" in x for x in lines), lines)
        (hooks / "_shell.py").unlink()
        lines = doctor(good)
        check("a hook without its shared reader: a PROBLEM for each", both("PROBLEM", lines, "_shell"), lines)
    print(f"hooks_doctor_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
