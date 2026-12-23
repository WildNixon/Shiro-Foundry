#!/usr/bin/env python3
"""Git hooks that hold two rules the other tools can only print: no push, and nothing committed during a freeze.

    git_guard.py install      put pre-push, pre-commit and pre-merge-commit into the repository's hooks folder (one
                              folder serves every worktree). A hook that is there and is not this tool's is kept,
                              and the line to add to it is printed. Running it again refreshes this tool's own
    git_guard.py uninstall    take this tool's hooks out again; any other hook is left
    git_guard.py status       which hooks are in place; exit 1 when one is missing
    git_guard.py selftest

Switching it on is the user's step, like the Claude Code hooks: nothing installs it by itself.

pre-push. Only an agent's push is judged: one from a shell Claude Code started (it sets CLAUDECODE), or from any
shell with FOUNDRY_AGENT=1. The user's own terminal pushes as it always did.
    git.push = false (the default)   an agent's push is refused
    git.push = true                  an agent may push the branch it stands on, to the same name, unless that is the
                                     main branch; it may not delete, and may not push any other ref

pre-commit, pre-merge-commit. In the main checkout, for everyone, while the manager's freeze is on or a counted
run holds or waits for the shared resource: the commit is refused, because a counted run names the commit it
samples. A worktree is never frozen. The rule is flow_graph.py's, the one every tool goes by.

What it cannot see: `--no-verify`, and git's own commands that commit or move HEAD without these hooks (cherry-pick,
revert, reset, rebase, a fast-forward merge). The sweep and the gym's runner still notice those: HEAD moved, so the
run stops or is VOID. This is a rail against habit, not a lock against someone set on getting past it.

When the hook cannot run (the interpreter or this file is gone), it says so on stderr and lets git go on.
Exit code: 0 done or allowed; 1 a hook refused, or `status` found one missing; 2 a command line it does not know, or
no git repository; 3 `install` kept a hook that is not its own. Standard library only.
"""
import os
import shlex
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import foundry_profile as fp  # noqa: E402

HOOKS = ("pre-push", "pre-commit", "pre-merge-commit")
MARK = "# Shiro Foundry git guard"


def git(cwd, *args):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=30)
    return r.returncode, r.stdout.strip()


def hooks_dir(root):
    """The folder git runs hooks from (core.hooksPath when it is set), or None outside a repository."""
    code, out = git(root, "rev-parse", "--git-path", "hooks")
    return None if code or not out else (Path(root) / out).resolve()


def call_line(hook):
    """The guard's own lines. $1/$2 of pre-push (the remote) are not needed; its stdin is."""
    script = shlex.quote(str(Path(__file__).resolve()).replace("\\", "/"))
    py = shlex.quote(str(sys.executable or "python3").replace("\\", "/"))
    return (f'if [ -f {script} ] && command -v {py} >/dev/null 2>&1; then {py} {script} hook {hook} || exit 1; '
            f'else echo "foundry git guard inactive: {hook} cannot find its interpreter or script" >&2; fi')


def hook_text(hook):
    return f"#!/bin/sh\n{MARK} (git_guard.py install; uninstall takes it out)\n{call_line(hook)}\n"


def is_ours(path):
    try:
        return MARK in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False


def install(root):
    d = hooks_dir(root)
    if d is None:
        print(f"refused: {root} is not a git repository")
        return 2
    d.mkdir(parents=True, exist_ok=True)
    kept = 0
    for h in HOOKS:
        f = d / h
        if f.exists() and not is_ours(f):
            kept += 1
            print(f"kept    {f}: it is not this tool's. To have both, add this line to it:\n        {call_line(h)}")
            continue
        f.write_text(hook_text(h), encoding="utf-8", newline="\n")
        f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        print(f"wrote   {f}")
    return 3 if kept else 0


def uninstall(root):
    d = hooks_dir(root)
    if d is None:
        print(f"refused: {root} is not a git repository")
        return 2
    for h in HOOKS:
        if is_ours(d / h):
            (d / h).unlink()
            print(f"removed {d / h}")
    return 0


def missing(root):
    """The hooks that do not call this guard, or None outside a repository."""
    d = hooks_dir(root)
    if d is None:
        return None

    def calls(f):  # its own file, or someone's hook that carries the line
        try:
            return "git_guard.py" in f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
    return [h for h in HOOKS if not calls(d / h)]


def status(root):
    gone = missing(root)
    if gone is None:
        print(f"{root} is not a git repository")
        return 2
    for h in HOOKS:
        print(f"{'missing' if h in gone else 'ok':<8}{h}")
    return 1 if gone else 0


def agent():
    return any(os.environ.get(k, "").strip().lower() not in ("", "0", "false", "no") for k in ("CLAUDECODE", "FOUNDRY_AGENT"))


def judge_push(lines, branch, allowed, main):
    """Why an agent's push is refused, or None. `lines` are git's own: <local ref> <local sha> <remote ref> <remote sha>."""
    if not allowed:
        return ("this project's crew does not push (git.push is false in the profile): commit, hand in, and leave the "
                "push to the user")
    for line in lines:
        parts = line.split()
        if len(parts) != 4:
            continue
        sha, remote = parts[1], parts[2]
        if remote == f"refs/heads/{main}":
            return f"the crew never pushes the main branch ({main})"
        if not sha.strip("0"):
            return f"the crew does not delete {remote} on the remote"
        if not branch or remote != f"refs/heads/{branch}":
            return f"the crew pushes only the branch it stands on ({branch or 'none: HEAD is detached'}), not {remote}"
    return None


def hook(name, cwd, stdin):
    root = fp.checkout(cwd)
    P = fp.load(root, strict=False)  # a broken profile stops the tools; it must not stop the user's git
    if name == "pre-push":
        if not agent():
            return 0
        _, branch = git(cwd, "symbolic-ref", "--quiet", "--short", "HEAD")
        why = judge_push(stdin.read().splitlines(), branch, bool(P.get("git.push")), P.get("main_branch") or "main")
        if why:
            print(f"foundry: push refused: {why}.", file=sys.stderr)
        return 1 if why else 0
    import flow_graph  # noqa: PLC0415 (only a commit needs the office)
    if not flow_graph.is_main(root):
        return 0
    why = flow_graph.freeze_refusal("this commit", root)
    if why:
        print(f"foundry: {why}", file=sys.stderr)
    return 1 if why else 0


def selftest():
    bad = []
    cases = [
        ("push off refuses", ["refs/heads/claude/a 1 refs/heads/claude/a 0"], "claude/a", False, True),
        ("own branch", ["refs/heads/claude/a 1 refs/heads/claude/a 0"], "claude/a", True, False),
        ("main", ["refs/heads/main 1 refs/heads/main 0"], "main", True, True),
        ("own branch onto main", ["refs/heads/claude/a 1 refs/heads/main 0"], "claude/a", True, True),
        ("another branch", ["refs/heads/x 1 refs/heads/x 0"], "claude/a", True, True),
        ("a delete", ["(delete) 0000 refs/heads/claude/a 1"], "claude/a", True, True),
        ("a tag", ["refs/tags/v1 1 refs/tags/v1 0"], "claude/a", True, True),
        ("one bad ref among good ones", ["refs/heads/claude/a 1 refs/heads/claude/a 0", "refs/heads/x 1 refs/heads/x 0"],
         "claude/a", True, True),
        ("detached", ["HEAD 1 refs/heads/claude/a 0"], "", True, True),
        ("nothing to push", [], "claude/a", True, False),
    ]
    for name, lines, branch, allowed, refused in cases:
        if bool(judge_push(lines, branch, allowed, "main")) != refused:
            bad.append(name)
    for b in bad:
        print("FAIL", b)
    print(f"git_guard selftest: {len(cases) - len(bad)} ok, {len(bad)} failed")
    return 1 if bad else 0


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "selftest":
        return selftest()
    if cmd == "hook" and len(argv) > 2 and argv[2] in HOOKS:
        return hook(argv[2], Path.cwd(), sys.stdin)
    if cmd in ("install", "uninstall", "status") and len(argv) == 2:
        return {"install": install, "uninstall": uninstall, "status": status}[cmd](fp.main_checkout(fp.checkout(__file__)))
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
