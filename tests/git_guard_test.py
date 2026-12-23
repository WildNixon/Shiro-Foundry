#!/usr/bin/env python3
"""git_guard.py through real git: pushes to a real remote, commits in a frozen main checkout and in a worktree.

Works in a temp folder only; the identity comes from the environment. Standard library only.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ok, bad = 0, []


def check(name, cond, detail=""):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
        print(f"FAIL {name}\n     {str(detail).strip()[-900:]}")


def main():
    base = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_")) and k != "CLAUDECODE"}
    base.update(GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="T",
                GIT_COMMITTER_EMAIL="t@example.invalid", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        td = Path(td).resolve()
        repo, remote = td / "the repo", td / "remote.git"
        repo.mkdir()

        def run(*args, cwd=repo, **env):
            r = subprocess.run([str(a) for a in args], cwd=str(cwd), env={**base, **env}, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=120)
            return r.returncode, r.stdout + r.stderr

        def guard(*args):
            return run(sys.executable, repo / "scripts" / "foundry" / "git_guard.py", *args)

        def commit(name, cwd=repo):
            (Path(cwd) / name).write_text("x", encoding="utf-8")
            run("git", "add", name, cwd=cwd)
            return run("git", "commit", "-q", "-m", name, cwd=cwd)

        run("git", "init", "-q", "--bare", remote, cwd=td)
        run("git", "init", "-q", "-b", "main")
        run("git", "remote", "add", "origin", remote)
        code, out = run(sys.executable, HERE / "install.py", "--project", repo, "--skills", "none")
        check("install", code == 0, out)
        run(sys.executable, repo / "scripts" / "foundry" / "founder.py", "init", "--project", "X")
        run("git", "add", "-A")
        run("git", "commit", "-q", "-m", "start")

        check("status before: missing", guard("status")[0] == 1)
        code, out = guard("install")
        check("install writes three hooks", code == 0 and out.count("wrote") == 3, out)
        check("status after: in place", guard("status")[0] == 0)
        check("installing again is fine", guard("install")[0] == 0)

        code, out = run("git", "push", "-q", "origin", "main")
        check("the user's own push goes through", code == 0, out)
        run("git", "checkout", "-q", "-b", "claude/a")
        commit("a.txt")
        code, out = run("git", "push", "-q", "origin", "claude/a", CLAUDECODE="1")
        check("an agent's push is refused by default", code != 0 and "does not push" in out, out)
        toml = repo / ".foundry" / "foundry.toml"
        text = toml.read_text(encoding="utf-8")
        run("git", "checkout", "-q", "claude/a")
        code, out = run("git", "push", "-q", "origin", "claude/a", CLAUDECODE="1", FOUNDRY_GIT_PUSH="true")
        check("with git.push an agent pushes its own branch", code == 0, out)
        code, out = run("git", "push", "-q", "origin", "claude/a:main", CLAUDECODE="1", FOUNDRY_GIT_PUSH="true")
        check("but never the main branch", code != 0 and "main branch" in out, out)
        run("git", "checkout", "-q", "main")
        check("the profile was not touched", toml.read_text(encoding="utf-8") == text)

        office = repo / "out" / "foundry"
        office.mkdir(parents=True, exist_ok=True)
        code, out = commit("before.txt")
        check("no freeze: a commit goes through", code == 0, out)
        run("git", "worktree", "add", "-q", "-b", "claude/w", repo / ".claude" / "worktrees" / "w")
        (office / "freeze.json").write_text(json.dumps({"by": "MGR-1", "why": "counted G1", "lane": "G1", "at": time.time(),
                                                        "max_s": 3600}), encoding="utf-8")
        head = run("git", "rev-parse", "HEAD")[1]
        code, out = commit("during.txt")
        check("a commit in the frozen main checkout is refused", code != 0 and "freeze" in out, out)
        check("HEAD did not move", run("git", "rev-parse", "HEAD")[1] == head)
        run("git", "rm", "-q", "--cached", "during.txt")
        (repo / "during.txt").unlink()
        code, out = commit("w.txt", cwd=repo / ".claude" / "worktrees" / "w")
        check("a worktree is never frozen", code == 0, out)
        code, out = run("git", "merge", "-q", "--no-ff", "-m", "m", "claude/w")
        check("a merge commit in the frozen checkout is refused", code != 0 and "freeze" in out, out)
        run("git", "merge", "--abort")
        (office / "freeze.json").unlink()
        code, out = commit("after.txt")
        check("lifted: the commit goes through", code == 0, out)

        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        code, out = guard("install")
        check("someone else's hook is kept, with the line to add", code == 3 and "add this line" in out
              and hook.read_text(encoding="utf-8") == "#!/bin/sh\nexit 0\n", out)
        guard("uninstall")
        left = sorted(p.name for p in hook.parent.iterdir() if not p.name.endswith(".sample"))
        check("uninstall takes out only its own", left == ["pre-commit"], left)
    print(f"git guard test: {ok} ok, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
