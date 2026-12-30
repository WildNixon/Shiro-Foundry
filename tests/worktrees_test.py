#!/usr/bin/env python3
"""`office.py worktrees`: which worktrees are finished, and what holds the others. `python tests/worktrees_test.py`.

A scratch repository in a temp folder with one worktree for each case: merged, merged into a path with a space, never
used, not merged, copied over by a cherry-pick, squash-merged, dirty, locked, detached, its folder gone, the main branch's own, one with private files, and
those a badge on the clock is tied to (by its hand-in, by its session's earlier badge, by a run folder, by its job's
text). The command must remove nothing, ask git for the list and the merged branches once each, and ask for an unmerged branch's copies
and run `git status` only where nothing else holds the worktree.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-2500:]}" if got is not None else ""))


def main():
    tmp = Path(tempfile.mkdtemp(prefix="foundry-worktrees-")).resolve()
    repo, office, wts = tmp / "repo", tmp / "office", tmp / "wt"
    (repo / ".foundry").mkdir(parents=True)
    (repo / ".foundry" / "foundry.toml").write_text('project = "Trees"\n', encoding="utf-8")
    (repo / ".gitignore").write_text("out/\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
    env.update(FOUNDRY_ROOT=str(repo), FOUNDRY_MAIN=str(repo), FOUNDRY_PATHS_OFFICE=str(office),
               PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", GIT_AUTHOR_NAME="t",
               GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid",
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def git(*a, cwd=repo):
        r = subprocess.run(["git", *a], cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120)
        assert r.returncode == 0, (a, r.stdout, r.stderr)
        return r.stdout.strip()

    def tool(*a, cwd=repo):
        r = subprocess.run([sys.executable, str(TOOLS / "office.py"), *map(str, a)], cwd=str(cwd), env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        return r.returncode, r.stdout + r.stderr

    git("init", "-q", "-b", "main")
    git("add", "-A")
    git("commit", "-q", "-m", "base")

    def tree(name, commit=True, merge=True):
        """A worktree wt/<name> on branch claude/<name>, with a commit of its own, merged into main."""
        at, br = wts / name, "claude/" + name.replace(" ", "-")
        git("worktree", "add", "-q", "-b", br, str(at), "main")
        if commit:
            (at / f"{br[7:]}.txt").write_text(name + "\n", encoding="utf-8")
            git("add", "-A", cwd=at)
            git("commit", "-q", "-m", name, cwd=at)
        if merge:
            git("merge", "-q", "--no-ff", "-m", "merge " + name, br)
        return at

    try:
        for name in ("done", "with space", "handed", "bench", "ran", "told", "dirty", "locked", "gone", "private"):
            tree(name)
        tree("fresh", commit=False, merge=False)
        tree("open", merge=False)
        at = tree("squashed", merge=False)  # two commits: a squash of one is a copy, and git sees it
        (at / "second.txt").write_text("more\n", encoding="utf-8")
        git("add", "-A", cwd=at)
        git("commit", "-q", "-m", "more", cwd=at)
        git("merge", "-q", "--squash", "claude/squashed")
        git("commit", "-q", "-m", "squashed, in one")
        tree("picked", merge=False)
        git("commit", "-q", "--allow-empty", "-m", "main moves")  # or the pick would be the very same commit
        git("cherry-pick", "claude/picked")
        git("worktree", "add", "-q", "--detach", str(wts / "detached"), "main")
        (wts / "dirty" / "left.txt").write_text("x\n", encoding="utf-8")
        git("worktree", "lock", "--reason", "in use elsewhere", str(wts / "locked"))
        shutil.rmtree(wts / "gone")
        (wts / "private" / "out" / "foundry" / "private").mkdir(parents=True)
        (wts / "private" / "out" / "foundry" / "private" / "find.md").write_text("x\n", encoding="utf-8")
        (wts / "ran" / "out" / "run1").mkdir(parents=True)

        def look(*a, cwd=repo):
            rc, out = tool("worktrees", "--json", *a, cwd=cwd)
            assert rc == 0, out
            f = json.loads(out)
            return ({Path(r["path"]).name: r for r in f["removable"]}, {Path(r["path"]).name: "; ".join(r["why"]) for r in f["held"]}, f)

        # with nobody on the clock
        go, held, f = look()
        check("a merged and clean worktree is finished, a path with a space too, and one that was never used says so",
              {"done", "with space", "handed", "bench", "ran", "told", "fresh", "picked"} == set(go)
              and "no commit was ever made" in str(go["fresh"]["notes"]) and not go["done"]["notes"], (sorted(go), held))
        check("a line that removes a path with a space quotes it", go["with space"]["remove"].endswith('with space"')
              and go["with space"]["remove"].startswith('git worktree remove "'), go["with space"])
        check("not merged is held, and says that a squash merge cannot be told", "not merged into main" in held["open"]
              and "squash" in held["squashed"], held)
        check("a cherry-picked branch is finished, and the list says that its commits are copies",
              "every commit of it is in main as a copy" in str(go.get("picked", {}).get("notes")), (go.get("picked"), held.get("picked")))
        check("a dirty, a locked, a detached one and one whose folder is gone are held, each with its reason",
              "not clean (1 changed or untracked: first left.txt)" in held["dirty"] and "locked (in use elsewhere)" in held["locked"]
              and "detached HEAD" in held["detached"] and "git worktree prune" in held["gone"], held)
        check("private files git ignores hold a worktree", "out/foundry/private/" in held["private"], held["private"])
        check("the main checkout is on neither list", "repo" not in {**go, **held} and len(go) + len(held) == 15, f)

        # who is on the clock: the office's own files, written as its commands write them
        sys.path.insert(0, str(TOOLS))
        for k in [k for k in os.environ if k.startswith(("FOUNDRY_", "GIT_"))]:
            os.environ.pop(k)
        os.environ.update({k: v for k, v in env.items() if k.startswith(("FOUNDRY_", "GIT_"))})
        import office as off
        office.mkdir(parents=True, exist_ok=True)
        now = off.now_ts()
        roster = off.read_roster(office)

        def badge(bid, session=None, job="a job", on=True):
            roster["badges"][bid] = {"id": bid, "line": "x", "name": bid.lower(), "role": "BUILDER", "kind": "SESSION", "issued": now,
                                     "session": session, "job": job, "files": "src/", "eta_s": 3600}
            off.append_event(office, {"at": now, "id": bid, "ev": "in"})
            if not on:
                off.append_event(office, {"at": now, "id": bid, "ev": "out", "result": "done"})

        def handin(bid, name):
            off.append_event(office, {"at": now, "id": bid, "ev": "handin", "ok": True, "worktree": (wts / name).as_posix(),
                                      "branch": "claude/" + name})

        badge("EMP-01")
        handin("EMP-01", "handed")
        badge("EMP-02", session="local_b", on=False)
        handin("EMP-02", "bench")
        badge("EMP-03", session="local_b")
        badge("EMP-04")
        off.append_event(office, {"at": now, "id": "EMP-04", "ev": "progress", "pct": 5, "run": (wts / "ran" / "out" / "run1").as_posix()})
        badge("EMP-05", job="a fix round on claude/told.")
        badge("EMP-06", session="local_d", on=False)
        handin("EMP-06", "done")
        off.write_roster(office, roster)
        go, held, f = look()
        check("a badge on the clock holds the worktree it handed in from, its session's, the one of its run and the one "
              "its job names", "EMP-01 is on the clock: handed in from it" in held.get("handed", "")
              and "EMP-03 is on the clock: its session handed in from it as EMP-02" in held.get("bench", "")
              and "EMP-04 is on the clock: posted a run folder in it" in held.get("ran", "")
              and "EMP-05 is on the clock: its job names it" in held.get("told", ""), held)
        check("a badge that clocked out holds nothing", "done" in go, held)
        check("a branch nobody committed on is still finished while every badge on the clock has a worktree the office "
              "knows", "fresh" in go and not f["notes"], (held, f["notes"]))
        badge("EMP-07")
        off.write_roster(office, roster)
        go, held, f = look()
        check("with a badge whose worktree the office does not know, a branch nobody committed on is held as maybe its, "
              "and the list says to ask", "EMP-07" in held.get("fresh", "") and "done" in go
              and any("EMP-07" in x for x in f["notes"]), (held, f["notes"]))

        # the other ways a badge's own words name a worktree, and a longer name that is another one
        for n, words in enumerate((f"work in {(wts / 'done').as_posix()}/src only", "merge origin/claude/done first",
                                   "work in ../wt/done", "work in ../wt/done.", "review refs/heads/claude/done"), 8):
            badge(f"EMP-{n:02}", job=words)
            off.write_roster(office, roster)
            _, held, _ = look()
            check(f"the job {words.split(' ')[-2]} {words[-14:]} holds it", f"EMP-{n:02} is on the clock: its job names it" in held.get("done", ""), held)
            roster["badges"].pop(f"EMP-{n:02}")
        badge("EMP-13", job="claude/done-2, ../wt/done-2 and claude/done/x")
        off.write_roster(office, roster)
        go, held, _ = look()
        check("a longer name is another worktree", "done" in go, held)
        off.append_event(office, {"at": now, "id": "EMP-13", "ev": "progress", "pct": 5, "note": "on claude/done now"})
        go, held, _ = look()
        check("a note of a badge on the clock holds it", "EMP-13 is on the clock: a note it posted names it" in held.get("done", ""), held)
        off.append_event(office, {"at": now, "id": "EMP-13", "ev": "out", "result": "done"})
        go, held, f = look()
        check("and no longer once it clocked out", "done" in go, held)

        # the cost: one list, one question for the merged branches, git status only where nothing else holds
        calls, real = [], off.git
        off.git = lambda args, cwd=None, timeout=60: calls.append((args, Path(cwd).name if cwd else "")) or real(args, cwd, timeout)
        got = off.worktree_facts(office, now)
        off.git = real
        asked = {cwd for args, cwd in calls if "status" in args}
        check("git status runs only in the worktrees nothing else holds", asked == {"done", "with space", "dirty", "picked"}, calls)
        check("copies are looked for only on the unmerged branches nothing else holds",
              sorted(args[2] for args, _ in calls if args[0] == "cherry") == [f"refs/heads/claude/{n}" for n in ("open", "picked", "squashed")], calls)
        check("everything else is a fixed number of git commands, whatever the number of worktrees",
              len([1 for args, _ in calls if not {"status", "cherry", "log", "diff"} & set(args)]) <= 4
              and sum("worktree" in args for args, _ in calls) == 1, calls)
        check("the function and the command say the same", len(got["removable"]) == len(go), got)

        # held where it runs from, and the printed list
        _, held, _ = look(cwd=wts / "done")
        check("the worktree the command runs in is held", "this command runs in it" in held.get("done", ""), held)
        rc, out = tool("worktrees")
        check("the printed list gives the line for each finished one, the reasons, and says nothing was removed",
              rc == 0 and "git worktree remove " + off.shell_path(go["done"]["path"]) in out and "held:" in out
              and "Nothing was removed" in out, out)
        check("nothing was removed", all((wts / n).is_dir() for n in ("done", "with space", "fresh", "open"))
              and git("worktree", "list", "--porcelain").count("worktree ") == 16)
        off.fp.atomic_write(office / off.FREEZE_FILE, json.dumps({"by": "MGR-1", "why": "x", "lane": None, "at": now, "max_s": 3600}))
        _, _, f = look()
        check("a freeze is named beside the list", any("a freeze is on" in x for x in f["notes"]), f["notes"])

        # the main branch in a worktree of its own; the line as it is printed works
        git("switch", "-q", "-c", "elsewhere")
        git("worktree", "add", "-q", str(wts / "mainwt"), "main")
        go, held, _ = look()
        check("a worktree with the main branch checked out is held", "has the main branch main checked out" in held.get("mainwt", ""), held)
        r = subprocess.run(go["with space"]["remove"], shell=True, cwd=str(repo), env=env, capture_output=True, text=True)
        check("the printed line removes the worktree, and its branch stays", r.returncode == 0 and not (wts / "with space").exists()
              and git("rev-parse", "--verify", "claude/with-space"), r.stderr)
        env["FOUNDRY_MAIN_BRANCH"] = "nowhere"
        rc, out = tool("worktrees")
        check("a main branch the repository does not have is refused, not read as nothing merged", rc == 3 and "nowhere" in out, out)
        env.pop("FOUNDRY_MAIN_BRANCH")
        check("a path a shell would read is quoted", off.shell_path("/a/b-1.x") == "/a/b-1.x" and off.shell_path("/a b") == '"/a b"'
              and (os.name == "nt" or off.shell_path("/a$b") == "'/a$b'"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"worktrees: {OK} ok, {len(FAILS)} failed" + (": " + ", ".join(FAILS) if FAILS else ""))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
