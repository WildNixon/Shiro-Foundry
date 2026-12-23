#!/usr/bin/env python3
"""The sweep with the REAL scaffolded gym runner, not a stand-in for it: `python tests/gym_sweep_test.py`.

tests/sweep_test.py drives the sweep with a small fake lane that has no clean-tree check, so it could not see that
the scaffolded runner refused every lane after the first: the lane before had left its records uncommitted. Here
two registered lanes run through one sweep. Then what must not count as a verdict: a runner that is not there, one
that a signal ended, a kit that does not load, a lane whose grade cannot be written, and a lane that rewrites
another lane's record. Works in a temp folder only. Standard library only.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
ok, bad = 0, []
APP = '''import json, os, random
rng = random.Random(7)
with open(os.path.join(os.environ["GYM_RUN_DIR"], "samples.jsonl"), "w") as fh:
    for i in range(40):
        v = [rng.randrange(1, 1000) for _ in range(rng.choice((5, 7, 9)))]
        fh.write(json.dumps({"id": "u%d" % i, "values": v, "answer": sorted(v)[len(v) // 2]}) + "\\n")
'''


def check(name, cond, detail=""):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
        print(f"FAIL {name}\n     {str(detail).strip()[-1500:]}")


def main():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_", "GYM_"))}
    env.update(GIT_AUTHOR_NAME="T", GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="T",
               GIT_COMMITTER_EMAIL="t@example.invalid", PYTHONIOENCODING="utf-8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        proj = Path(td).resolve() / "proj"
        proj.mkdir()

        def run(*args, **more):
            r = subprocess.run([str(a) for a in args], cwd=str(proj), env={**env, **more}, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=180)
            return r.returncode, r.stdout + r.stderr

        def tool(name, *args, **more):
            return run(sys.executable, proj / "scripts" / "foundry" / name, *args, **more)

        def commit(message):
            run("git", "add", "-A")
            return run("git", "commit", "-q", "-m", message)

        def points(lane):
            return json.loads((proj / "gym" / "series" / f"{lane}.json").read_text(encoding="utf-8"))["points"]

        n = [0]

        def sweep(lanes="", counted=f'"{sys.executable}" gym/run.py counted <lane>'):
            n[0] += 1
            args = ["run", "--id", "MGR-1", "--out", f"out/sweeps/s{n[0]}"] + (["--lanes", lanes] if lanes else [])
            code, out = tool("sweep.py", *args, FOUNDRY_MEASURE_COUNTED=counted)
            rows = proj / "out" / "sweeps" / f"s{n[0]}" / "runs.tsv"
            return code, out, rows.read_text(encoding="utf-8") if rows.is_file() else ""

        run("git", "init", "-q", "-b", "main")
        run(sys.executable, HERE / "install.py", "--project", proj, "--skills", "none")
        code, out = tool("founder.py", "init", "--project", "X", "--gym")
        check("init", code == 0, out)
        code, out = tool("gym_init.py", "lane", "add", "G2", "--title", "the second lane")
        check("a second lane", code == 0, out)
        (proj / "src").mkdir()
        (proj / "src" / "app.py").write_text(APP, encoding="utf-8", newline="\n")
        lanes = sorted((proj / "gym" / "lanes").glob("g*.py"))
        for lane, f in zip(("G1", "G2"), lanes):
            text = f.read_text(encoding="utf-8")
            check(f"{lane} is {f.name}", f'LANE = "{lane}"' in text and "\nCOLLECT = []\n" in text)
            f.write_text(text.replace("\nCOLLECT = []\n", '\nCOLLECT = [sys.executable, "src/app.py"]\n'), encoding="utf-8", newline="\n")
            rel = f"gym/contracts/{lane}-artifacts.md"
            pre = proj / "gym" / "prereg" / f"{lane}.json"
            doc = json.loads(pre.read_text(encoding="utf-8"))
            doc.update(status="registered", prereg_id=f"{lane}-v1")
            doc["min_n"]["units"], doc["bars"][0]["threshold"] = 30, 90
            doc["contract"] = {"path": rel, "sha256": hashlib.sha256((proj / rel).read_bytes()).hexdigest()}
            pre.write_text(json.dumps(doc), encoding="utf-8")
        commit("two registered lanes")

        code, out, rows = sweep()
        check("one sweep counts both lanes", code == 0 and len(points("G1")) == len(points("G2")) == 1, out + rows)
        check("both say PASS", [p["verdict"] for l in ("G1", "G2") for p in points(l)] == ["PASS", "PASS"], points("G2"))
        code, out = run(sys.executable, "gym/run.py", "counted", "G1")
        check("a lane's own uncommitted records still refuse its next run", code == 2 and "not clean" in out, out)
        commit("records")
        code, out, rows = sweep()
        check("a second sweep adds a second point to each", code == 0 and len(points("G1")) == len(points("G2")) == 2, out + rows)
        commit("records")

        for name, command in (("a runner that does not exist", "no-such-program-here <lane>"),
                              ("a command that crashes with exit 1", f'"{sys.executable}" -c "import nope" <lane>')):
            code, out, rows = sweep("G1", command)
            check(f"{name} is no verdict", code == 1 and "no verdict" in rows and len(points("G1")) == 2, f"exit {code}\n{out}\n{rows}")
        if os.name != "nt":
            code, out, rows = sweep("G1", "kill -9 $$; : <lane>")
            check("a command a signal ended is no verdict", code == 1 and "no verdict" in rows, f"exit {code}\n{out}\n{rows}")

        kit = proj / "gym" / "gym_kit.py"
        good = kit.read_text(encoding="utf-8")
        kit.write_text(good + "\nimport nope_nope\n", encoding="utf-8", newline="\n")
        code, out = run(sys.executable, "gym/run.py", "counted", "G1")
        check("a kit that does not load is exit 3, never 1", code == 3 and "no verdict" in out, f"{code} {out}")
        kit.write_text(good, encoding="utf-8", newline="\n")

        lane1 = lanes[0]
        text = lane1.read_text(encoding="utf-8")
        lane1.write_text(text + "\n\ndef honest_grade(result, run_dir):\n    raise KeyError('a slip')\n", encoding="utf-8", newline="\n")
        commit("a grade that cannot be written")
        code, out = run(sys.executable, "gym/run.py", "counted", "G1")
        check("a grade that fails leaves no point behind", code == 3 and len(points("G1")) == 2, f"{code} {out}")
        check("and no other record", run("git", "status", "--porcelain")[1] == "", run("git", "status", "--porcelain")[1])

        lane1.write_text(text.replace('GRADER_VERSION = "g1-v1"', 'GRADER_VERSION = "g1-v2"'), encoding="utf-8", newline="\n")
        commit("a new grader")
        code, out = run(sys.executable, "gym/run.py", "counted", "G1")
        check("another grader's series is refused before the run", code == 2 and "another instrument" in out, f"{code} {out}")
        code, out = tool("gym_init.py", "check")
        check("and gym_init check says so", code == 1 and "another instrument" in out, out)

        # G2's collect rewrites G1's uncommitted record: that is a change, not a record left by the lane before
        lane1.write_text(text, encoding="utf-8", newline="\n")
        app = proj / "src" / "app.py"
        app.write_text(APP + "p = 'gym/series/G1.json'\nif '/G2/' in os.environ['GYM_RUN_DIR'].replace(os.sep, '/'):\n"
                       "    open(p, 'a').write(' ')\n", encoding="utf-8", newline="\n")
        commit("a collect that tampers")
        code, out = run(sys.executable, "gym/run.py", "counted", "G1")
        check("G1 counts", code == 0, out)
        code, out = run(sys.executable, "gym/run.py", "counted", "G2")
        check("rewriting another lane's record during the collect is VOID", code == 1 and "VOID" in out, f"{code} {out}")
    print(f"gym sweep test: {ok} ok, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
