#!/usr/bin/env python3
"""The hand-in check against the ways round it that the third review found: `python tests/handin_review_test.py`.

Every case is a branch in a scratch repository with the tools installed in it, judged by the copy of office.py that
lies in the branch's own worktree (the one a relative path would run). Each was READY, or wrongly NOT READY, at
0.2.1. Works in a temp folder only; the identity comes from the environment. Standard library only.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
TRAILER = "Heavy-Work: yes"
ok, bad = 0, []
DRIVER = """
import json, sys
sys.path.insert(0, sys.argv[1])
import office
rec, base, commits = json.loads(sys.argv[2]), sys.argv[3], json.loads(sys.argv[4])
b, w, f = office.handin_checks(rec, '.', base or office.main_branch(), commits, office.crew(office.office_dir()))
print("RESULT " + json.dumps([b, w, f]))
"""


def check(name, cond, detail=""):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
        print(f"FAIL {name}\n     {str(detail).strip()[-1200:]}")


def main():
    base_env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
    base_env.update(GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="T",
                    GIT_COMMITTER_EMAIL="t@example.invalid", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8",
                    GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        td = Path(td).resolve()
        repo = td / "repo"
        repo.mkdir()

        def run(*args, cwd=repo):
            r = subprocess.run([str(a) for a in args], cwd=str(cwd), env=base_env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=120)
            return r.returncode, r.stdout + r.stderr

        def git(*args, cwd=repo):
            code, out = run("git", *args, cwd=cwd)
            if code:
                raise SystemExit(f"git {' '.join(map(str, args))}: {out}")
            return out.strip()

        def put(cwd, rel, text):
            f = Path(cwd) / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8", newline="\n")

        def commit(cwd, message, **files):
            for rel, text in files.pop("files", {}).items():
                put(cwd, rel, text)
            git("add", "-A", cwd=cwd)
            git("commit", "-q", "-m", message, cwd=cwd)
            return git("rev-parse", "HEAD", cwd=cwd)

        def judge(wt, files, commits=(), role="BUILDER", base="", **more):
            code, out = run(sys.executable, "-c", DRIVER, wt / "scripts" / "foundry",
                            json.dumps({"id": "EMP-01", "role": role, "files": files, **more}), base, json.dumps(list(commits)), cwd=wt)
            line = next((l for l in out.splitlines() if l.startswith("RESULT ")), None)
            if code or line is None:
                return [f"the check did not run: {out}"], [], {}
            return json.loads(line[7:])

        n = [0]

        def tree(at="main"):
            n[0] += 1
            wt = td / f"wt{n[0]}"
            git("worktree", "add", "-q", "-b", f"claude/w{n[0]}", wt, at)
            return wt

        git("init", "-q", "-b", "main")
        run(sys.executable, HERE / "install.py", "--project", repo, "--skills", "none")
        code, out = run(sys.executable, "scripts/foundry/founder.py", "init", "--project", "X", "--gym")
        check("init", code == 0, out)
        toml = repo / ".foundry" / "foundry.toml"
        plain = toml.read_text(encoding="utf-8") + f'\n[flagged.heavy]\nmodel = "m"\ntrailer = "{TRAILER}"\n'
        toml.write_text(plain, encoding="utf-8", newline="\n")

        def owned(value):  # the profile with another measure.grader_owned
            text, hits = re.subn(r"(?m)^grader_owned\s*=.*$", lambda _: "grader_owned = " + value, plain)
            check("the starter profile writes measure.grader_owned", hits == 1, hits)
            return text

        commit(repo, "base", files={"src/a.txt": "a\n", "other/o.txt": "o\n", "legacy/x": "x\n"})
        P1 = "gym/prereg/G1.json"

        # 1. the badge's own file list looks at the whole branch, as the walls do
        wt = tree()
        commit(wt, "work", files={"src/a.txt": "b\n"})
        commit(repo, "main moves", files={"other/o.txt": "o2\n"})
        git("merge", "-q", "-s", "ours", "main", "-m", "keep ours", cwd=wt)
        b, _, _ = judge(wt, "src/")
        check("1a. merge -s ours that reverts another's file is sent back", any("other/o.txt" in x for x in b), b)
        wt = tree()
        s = commit(wt, "named", files={"src/a.txt": "c\n"})
        commit(wt, "left out", files={"other/o.txt": "mine\n"})
        b, _, _ = judge(wt, "src/", [s])
        check("1b. a stray file in a commit --commits leaves out is sent back", any("other/o.txt" in x for x in b), b)
        wt = tree()
        s = commit(wt, f"flagged work\n\n{TRAILER}", files={"src/a.txt": "d\n"})
        commit(wt, "no trailer", files={"src/b.txt": "d\n"})
        b, _, _ = judge(wt, "src/", [s], title="heavy")
        check("1c. a flagged commit without its trailer is found though --commits leaves it out", any("lack the trailer" in x for x in b), b)

        # 2. the rules come from the main checkout, never from the branch
        wt = tree()
        s = commit(wt, "good", files={"src/a.txt": "e\n"})
        put(wt, ".foundry/foundry.toml", owned("[]"))
        commit(wt, "bar", files={P1: "{}\n"})
        b, _, _ = judge(wt, "src/, gym/, .foundry/", [s])
        check("2. a branch cannot empty the wall it is judged by", any(P1 in x and "grader" in x for x in b), b)

        # 3. a glob or ./ in the profile's lists is a wall too
        wt = tree()
        commit(wt, "bar", files={P1: "{}\n"})
        for spelled in ('"gym/prereg/*.json"', '"./gym/prereg"', '"gym/**"'):
            toml.write_text(owned(f"[{spelled}]"), encoding="utf-8", newline="\n")
            b, _, _ = judge(wt, "gym/, src/")
            check(f"3. grader_owned = [{spelled}] still stands", any(P1 in x and "grader" in x for x in b), b)
        toml.write_text(plain, encoding="utf-8", newline="\n")

        # 4. merges both ways: the grader's later change on main is not the builder's
        wt = tree()
        w1 = commit(wt, "W1", files={"src/a.txt": "f\n"})
        commit(repo, "the grader's bar", files={P1: '{"bar": 2}\n'})
        git("merge", "-q", "main", "-m", "take main", cwd=wt)
        git("merge", "-q", "--no-ff", w1, "-m", "take W1")
        commit(wt, "W2", files={"src/a.txt": "g\n"})
        b, _, _ = judge(wt, "src/")
        check("4. honest work after merges both ways is READY", b == [], b)

        # 5. deleting the badge's own bare-named folder does not switch the file check off
        wt = tree()
        git("rm", "-rq", "legacy", cwd=wt)
        commit(wt, "gone, and a stray", files={"other/o.txt": "stray\n"})
        b, _, _ = judge(wt, "legacy")
        check("5. a stray file is found though the badge's folder is gone", any("other/o.txt" in x for x in b), b)

        # 6. git settings do not change the lists
        wt = tree()
        put(wt, ".gitmodules", '[submodule "s"]\n\tpath = gym/lanes/sub\n\turl = ./x\n\tignore = all\n')
        git("add", ".gitmodules", cwd=wt)
        git("update-index", "--add", "--cacheinfo", f"160000,{git('rev-parse', 'HEAD')},gym/lanes/sub", cwd=wt)
        (wt / "gym" / "lanes" / "sub").mkdir()
        git("commit", "-q", "-m", "a hidden submodule", cwd=wt)
        b, _, _ = judge(wt, ".gitmodules, src/")
        check("6. a submodule marked ignore=all is seen", any("gym/lanes/sub" in x for x in b), b)

        # 7. a tag named like the main branch
        wt = tree()
        commit(wt, "all kinds", files={P1: "{}\n", "other/o.txt": "z\n"})
        git("tag", "main", "HEAD", cwd=wt)
        b, _, _ = judge(wt, "src/")
        git("tag", "-d", "main")
        check("7. a tag that hides the main branch is a problem", any("tag named main" in x for x in b), b)

        # 8. a link where a walled path's folder belongs
        wt = tree()
        put(wt, "src/f/road.graph.json", "{}\n")
        (wt / "docs").mkdir(exist_ok=True)
        try:
            os.symlink("../src/f", wt / "docs" / "flow", target_is_directory=True)
        except OSError:
            pass  # a host that makes no links
        else:
            commit(wt, "a link")
            b, _, _ = judge(wt, "docs/, src/")
            check("8. a link in place of the road graph's folder is sent back", any("road graph" in x for x in b), b)

        wt = tree()
        commit(wt, "plain work", files={"src/a.txt": "h\n", "src/n/ew.txt": "h\n"})
        b, w, _ = judge(wt, "src/")
        check("and plain work is READY with no warning", b == [] and w == [], (b, w))
    print(f"handin review test: {ok} ok, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
