#!/usr/bin/env python3
"""A loop of rounds that knows when to stop, and flow's width in the brief: `python tests/rounds_test.py`.

`board.py rounds` (docs/ACTION-PLAN.md, plan 16): the cap is stated before round one, each round's value is kept with
its commit, and the loop says GO ON, DONE or STOP; a STOP is filed as one failure. The examples of the plan are the
first cases. `board.py brief` repeats the lines flow.py wrote (plan 15).

Every command is its own process on a scratch project in a temp folder; the rule itself (loop_verdict) is also called
on made-up series. Nothing is written outside the temp folder.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
FAILS, OK = [], 0
SHA = "abc1234"


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


class Project:
    """A scratch project of its own with a starter state; `git` makes it a repository with one commit."""

    def __init__(self, base, name, git=False):
        self.root, self.office = base / name, base / (name + "-office")
        (self.root / ".foundry").mkdir(parents=True)
        (self.root / ".foundry" / "foundry.toml").write_text('project = "T"\n', encoding="utf-8")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        self.env.update(FOUNDRY_ROOT=str(self.root), FOUNDRY_MAIN=str(self.root), FOUNDRY_PATHS_OFFICE=str(self.office),
                        GIT_CEILING_DIRECTORIES=str(base), PYTHONDONTWRITEBYTECODE="1", GIT_AUTHOR_NAME="r",
                        GIT_AUTHOR_EMAIL="r@example.invalid", GIT_COMMITTER_NAME="r", GIT_COMMITTER_EMAIL="r@example.invalid",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        if git:
            self.git("init", "-q", "-b", "main")
        self.board("init")
        if git:
            self.git("add", "-A")
            self.git("commit", "-q", "-m", "start")

    def run(self, *args, cwd=None, env=None):
        r = subprocess.run([str(a) for a in args], cwd=str(cwd or self.root), env={**self.env, **(env or {})},
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        return r.returncode, (r.stdout or "") + (r.stderr or "")

    def git(self, *args):
        rc, out = self.run("git", *args)
        if rc:
            raise RuntimeError(f"git {args}: {out}")
        return out.strip()

    def board(self, *args, **kw):
        return self.run(sys.executable, TOOLS / "board.py", *args, **kw)

    @property
    def state_file(self):
        return self.root / "docs" / "progress" / "state.json"

    def state(self):
        return json.loads(self.state_file.read_text(encoding="utf-8"))

    def loop(self, rid):
        return next((x for x in self.state().get("rounds") or [] if x.get("id") == rid), {})

    def open(self, rid, lane, cap, *more):
        return self.board("rounds", "open", "--id", rid, "--lane", lane, "--cap", cap, "--by", "MGR-1", *more)

    def add(self, rid, value, sha=SHA):
        return self.board("rounds", "add", rid, "--value", value, "--commit", sha)

    def brief(self, *keys):
        rc, out = self.board("brief", "--keys", ",".join(keys))
        return json.loads(out[out.index("{"):])


def the_rule():
    """loop_verdict on made-up series: which rule speaks, and after which round it first does."""
    sys.path.insert(0, str(TOOLS))
    import board

    def stops(vals, cap=9, **more):
        """(the round it first ends at, the word, why) as the values come in one by one."""
        for n in range(1, len(vals) + 1):
            word, why = board.loop_verdict({"cap": cap, "series": [{"value": v} for v in vals[:n]], **more})
            if word != "GO ON":
                return n, word, why
        return None, word, why

    for name, vals, more, at, word, says in (
            ("5, 3, 3, 3 stops at the fourth", [5, 3, 3, 3], {}, 4, "STOP", "no strict fall, 3 and 4"),
            ("5, 6, 7 stops at the third, and says it rose", [5, 6, 7], {}, 3, "STOP", "rose twice"),
            ("a cap of 3 stops a falling series at 3", [9, 8, 7, 6], {"cap": 3}, 3, "STOP", "cap of 3"),
            ("a rise and then the same value are two with no fall", [5, 6, 6], {}, 3, "STOP", "no strict fall"),
            ("a fall between two idle rounds starts the count again", [5, 5, 4, 4, 3], {}, None, "GO ON", "fell"),
            ("round one has none before it: one round and one idle one go on", [5, 5], {}, None, "GO ON", "one more"),
            ("0 is DONE", [3, 1, 0], {}, 3, "DONE", "reached 0"),
            ("0 in round one is DONE, at a cap of 1 too", [0], {"cap": 1}, 1, "DONE", "reached 0"),
            ("at the cap and idle twice, the cap speaks first", [5, 5, 5], {"cap": 3}, 3, "STOP", "cap of 3"),
            ("until-dry 2 stops after two rounds that found nothing new", [4, 0, 1, 0, 0], {"until_dry": 2}, 5, "STOP", "dry: 2"),
            ("until-dry does not read a rise or a flat row as a stop, nor one 0 as DONE", [1, 2, 3, 3, 3, 0], {"until_dry": 2},
             None, "GO ON", "1 of 2"),
            ("until-dry counts round one", [0], {"until_dry": 1}, 1, "STOP", "dry: 1"),
            ("until-dry has a cap as well", [4, 3, 2], {"until_dry": 2, "cap": 3}, 3, "STOP", "cap of 3"),
            ("after a lifted STOP the idle rounds count afresh", [5, 3, 3, 3, 3], {"caps": [{"from_round": 4}]}, None, "GO ON", "one more"),
            ("... and two more stop it again", [5, 3, 3, 3, 3, 3], {"caps": [{"from_round": 4}]}, 6, "STOP", "5 and 6")):
        got = stops(vals, **more)
        check(name, got[0] == at and got[1] == word and says in got[2], got)
    for bad in ({"cap": 3, "series": [{"value": "x"}]}, {"series": [{"value": 1}]}, {"cap": 3, "series": [1]},
                {"cap": 3, "series": [], "until_dry": "2"}, {"cap": 3, "series": [], "caps": 5}, {"cap": 3, "series": 7}):
        word = board.loop_verdict(bad)[0]
        check(f"a damaged loop is read, not a traceback: {bad}", word == ("GO ON" if "caps" in bad or bad["series"] == 7 else "UNREADABLE"), word)


def the_commands(base):
    p = Project(base, "cmd")
    rc, out = p.open("R1", "G1", 6)
    check("open states the cap before round one", rc == 0 and p.loop("R1").get("cap") == 6 and p.loop("R1")["series"] == [], out)
    rc, out = p.open("R9", "g1", 9)
    check("a second loop for the same lane is refused", rc == 3 and "R1" in out and not p.loop("R9"), out)
    for v in (5, 3, 3):
        rc, out = p.add("R1", v)
        check(f"a round of {v} goes on", rc == 0 and "GO ON" in out and not p.state()["failures"], out)
    rc, out = p.open("R2", "G1", 20)
    check("a late open is refused, and says how to go on", rc == 3 and "3 round(s)" in out and "rounds cap" in out and not p.loop("R2"), out)
    rc, out = p.add("R1", 3)
    fails = p.state()["failures"]
    check("the fourth round of 5, 3, 3, 3 is a STOP, filed as one failure with the series",
          rc == 0 and "STOP" in out and len(fails) == 1 and "5 (abc1234), 3 (abc1234), 3 (abc1234), 3 (abc1234)" in fails[0]["what"]
          and p.loop("R1").get("failure") == fails[0]["id"] == "F001", (out, fails))
    check("the failure names no lane in its field, so it does not stand in for a failing run's own entry", fails[0]["lane"] is None, fails)
    before = p.state_file.read_bytes()
    rc, out = p.board("rounds", "status", "R1")
    rc2, out2 = p.board("rounds", "list", "--open")
    check("status and list say STOP and write nothing", rc == 0 and out.startswith("STOP") and "round 4: 3 on abc1234" in out
          and rc2 == 0 and "R1 on G1: STOP" in out2 and p.state_file.read_bytes() == before, (out, out2))
    rc, out = p.add("R1", 1)
    check("add after a STOP is refused", rc == 3 and "stands at STOP" in out and p.state_file.read_bytes() == before, out)
    got = p.brief("rounds").get("rounds") or [{}]
    check("the brief names the open loop", got[0].get("id") == "R1" and got[0].get("verdict") == "STOP" and got[0].get("failure") == "F001"
          and got[0].get("values") == "5, 3, 3, 3", got)
    page = (p.root / "docs" / "progress-map.html")
    page = page if page.is_file() else next(p.root.rglob("progress-map.html"))
    check("the map has the section while a loop is open", '<h2 id="rounds">' in page.read_text(encoding="utf-8"))
    rc, out = p.run(sys.executable, TOOLS / "gm.py", "pulse", "--no-goal")
    check("the pulse names a loop at STOP", "the rounds R1 on G1 stand at STOP" in out, out)

    rc, out = p.board("rounds", "cap", "R1", "--cap", "8")
    check("a cap is not raised without the user's words", rc == 2 and "--words" in out and p.loop("R1")["cap"] == 6, out)
    rc, out = p.board("rounds", "cap", "R1", "--cap", "6", "--words", "go on")
    check("a cap is only raised", rc == 3 and p.loop("R1")["cap"] == 6, out)
    rc, out = p.board("rounds", "cap", "R1", "--cap", "8", "--words", "give it two more", "--by", "MGR-1")
    kept = (p.loop("R1").get("caps") or [{}])[0]
    check("the raise keeps the user's words and lifts the STOP", rc == 0 and p.loop("R1")["cap"] == 8 and kept.get("words") == "give it two more"
          and kept.get("was") == 6 and kept.get("failure") == "F001" and "failure" not in p.loop("R1"), (out, p.loop("R1")))
    rc, out = p.board("rounds", "status", "R1")
    check("right after the raise the status does not claim a fall that was not there", out.startswith("GO ON") and "no round since" in out
          and "it fell" not in out, out)
    rc, out = p.add("R1", 3)
    check("one idle round after the raise goes on", rc == 0 and "GO ON" in out and len(p.state()["failures"]) == 1, out)
    rc, out = p.add("R1", 4)
    check("a second is a new STOP with a failure of its own", rc == 0 and "STOP" in out and p.loop("R1").get("failure") == "F002", out)
    rc, out = p.board("rounds", "close", "R1")
    check("closing a loop at STOP takes a note", rc == 2 and not p.loop("R1").get("closed"), out)
    rc, out = p.board("rounds", "close", "R1", "--note", "the user cut the lane")
    check("close ends it", rc == 0 and p.loop("R1")["closed"]["note"] == "the user cut the lane" and p.brief("rounds").get("rounds") == [], out)
    check("the map drops the section with the last open loop", '<h2 id="rounds">' not in page.read_text(encoding="utf-8"))
    rc, out = p.add("R1", 1)
    rc2, out2 = p.board("rounds", "cap", "R1", "--cap", "20", "--words", "x")
    check("a closed loop takes no round and no cap", rc == 3 and rc2 == 3, (out, out2))
    rc, out = p.open("R1", "G1", 5)
    check("an id is used once", rc == 3 and "already" in out, out)
    rc, out = p.open("r1", "G1", 5)
    check("... in small letters too", rc == 3 and "R1 already" in out and not p.loop("r1"), out)
    rc, out = p.open("R2", "G1", 5)
    check("the lane may have a new loop then, which names the one before it", rc == 0 and p.loop("R2").get("after") == "R1" and "STOP" in out, out)
    p.add("R2", 2)
    rc, out = p.add("R2", 0)
    check("0 is DONE and files nothing", rc == 0 and "DONE" in out and len(p.state()["failures"]) == 2 and p.brief("rounds").get("rounds") == [], out)
    rc, out = p.add("R2", 0)
    rc2, out2 = p.open("R3", "G1", 5, "--until-dry", "2")
    check("after DONE no round is added, and the lane may have a new loop", rc == 3 and rc2 == 0 and "after" not in p.loop("R3"), (out, out2))

    before = p.state_file.read_bytes()
    for name, want, args in (
            ("no cap", 2, ["open", "--id", "R4", "--lane", "G4", "--by", "MGR-1"]),
            ("a cap of 0", 2, ["open", "--id", "R4", "--lane", "G4", "--by", "MGR-1", "--cap", "0"]),
            ("no --by", 2, ["open", "--id", "R4", "--lane", "G4", "--cap", "3"]),
            ("until-dry past the cap", 2, ["open", "--id", "R4", "--lane", "G4", "--by", "MGR-1", "--cap", "3", "--until-dry", "4"]),
            ("a loop nobody opened", 2, ["add", "R7", "--value", "1", "--commit", SHA]),
            ("no commit", 2, ["add", "R3", "--value", "1"]),
            ("a value below 0", 2, ["add", "R3", "--value", "-1", "--commit", SHA]),
            ("nan", 2, ["add", "R3", "--value", "nan", "--commit", SHA]),
            ("half a finding", 2, ["add", "R3", "--value", "1.5", "--commit", SHA]),
            ("HEAD for a commit", 2, ["add", "R3", "--value", "1", "--commit", "HEAD"]),
            ("another form's option", 2, ["close", "R3", "--cap", "4"]),
            ("status of an unknown loop", 2, ["status", "R7"]),
            ("status of nothing", 2, ["status"]),
            ("a verb it does not have", 2, ["shut", "R3"])):
        rc, out = p.board("rounds", *args)
        check(f"refused with exit {want}, nothing written: {name}", rc == want and "Traceback" not in out and p.state_file.read_bytes() == before, (rc, out))
    rc, out = p.board("rounds", "--help")
    check("the usage says the value should fall, and lists every form", rc == 0 and "should fall" in out
          and all(f"rounds {v}" in out for v in ("open", "add", "cap", "close", "status", "list")), out)
    rc, out = p.add("R3", 1)
    rc, out = p.add("R3", 0)
    rc2, out2 = p.add("R3", 0)
    check("until-dry 2: one dry round goes on, the second stops", rc == 0 and "GO ON" in out and rc2 == 0 and "STOP, dry" in out2, (out, out2))


def held_and_damaged(base):
    p = Project(base, "held", git=True)
    sha = p.git("rev-parse", "HEAD")
    rc, out = p.open("R1", "G1", 5)
    rc, out = p.add("R1", 4, "0123456789")
    check("a commit git does not know is refused", rc == 2 and "no such commit" in out, out)
    for v in (4, 4):
        rc, out = p.add("R1", v, sha)
    check("a commit it knows is taken", rc == 0 and p.loop("R1")["series"][1]["commit"] == sha, out)
    p.git("add", "-A")
    p.git("commit", "-q", "-m", "map")
    wt = p.root.parent / "held-wt"
    p.git("worktree", "add", "-q", str(wt), "-b", "side")
    rc, out = p.board("rounds", "add", "R1", "--value", "3", "--commit", sha, cwd=wt, env={"FOUNDRY_ROOT": str(wt)})
    rc2, out2 = p.board("rounds", "status", "R1", cwd=wt, env={"FOUNDRY_ROOT": str(wt)})
    check("in a linked worktree a round is refused, and status reads", rc == 3 and rc2 == 0 and out2.startswith("GO ON"), (out, out2))

    p.office.mkdir(exist_ok=True)
    before = p.state_file.read_bytes()
    marker = p.office / "freeze.json"
    import time
    marker.write_text(json.dumps({"by": "MGR-1", "why": "a counted run", "at": time.time(), "max_s": 36000}), encoding="utf-8")
    rc, out = p.add("R1", 4, sha)
    check("a round is held during a freeze", rc == 0 and "held, not written" in out and p.state_file.read_bytes() == before, out)
    rc, out = p.add("R1", 1, sha)
    check("a round after the STOP that is only held is refused at once", rc == 3 and "STOP" in out, out)
    rc, out = p.board("rounds", "status", "R1")
    check("status says an edit is held", rc == 0 and "is held" in out, out)
    rc, out = p.board("rounds", "cap", "R1", "--cap", "7", "--words", "two more")
    check("a cap on it is held after it", rc == 0 and "held" in out, out)
    marker.unlink()
    rc, out = p.board("build")
    x = p.loop("R1")
    check("the replay adds the round, files the STOP once and raises the cap", "applied 2 of 2" in out and len(x["series"]) == 3
          and x["cap"] == 7 and x["caps"][0]["failure"] == "F001" and len(p.state()["failures"]) == 1, (out, x))

    st = p.state()
    st["rounds"] = [{"id": "R1", "lane": "G1", "cap": 5, "series": [{"value": "x"}, 7]}, "text", {"id": "R5"}]
    p.state_file.write_text(json.dumps(st, indent=1) + "\n", encoding="utf-8", newline="\n")
    before = p.state_file.read_bytes()
    rc, out = p.board("check", "--no-build")
    check("a damaged loop is a warning, not a traceback", "Traceback" not in out and "state.rounds[0].series[0].value" in out
          and "UNREADABLE" in out, out)
    rc, out = p.add("R1", 1, sha)
    check("a round on a damaged loop is refused, nothing written", rc == 2 and p.state_file.read_bytes() == before, out)
    rc, out = p.run(sys.executable, TOOLS / "gm.py", "pulse", "--no-goal")
    check("the pulse reads past it", "Traceback" not in out and "PULSE" in out, out)
    st["rounds"] = 5
    p.state_file.write_text(json.dumps(st, indent=1) + "\n", encoding="utf-8", newline="\n")
    rc, out = p.open("R6", "G6", 3)
    rc2, out2 = p.board("rounds", "list")
    check("rounds that are no list are refused and read as none", rc == 2 and rc2 == 0 and "0 loop(s)" in out2, (out, out2))


def the_width(base):
    p = Project(base, "width")
    check("with no build of flow.py the brief has no width lines and does not fail", p.brief("width").get("width") == {"lines": [], "built": None})
    f = p.root / "out" / "flow" / "brief.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({"built": "2030-01-10T10:00-06:00", "width": {"lines": ["Longest chain: 3", "Width: 3"]}}), encoding="utf-8")
    check("the brief repeats flow's lines and when they were built", p.brief("width").get("width")
          == {"lines": ["Longest chain: 3", "Width: 3"], "built": "2030-01-10T10:00-06:00"})
    for name, text in (("cut short", '{"width": {"li'), ("a list", "[]"), ("no width", '{"built": "x"}'), ("lines of the wrong kind", '{"width": {"lines": [1]}}'),
                       ("width a text", '{"width": "x"}')):
        f.write_text(text, encoding="utf-8")
        check(f"a brief.json that is {name} is no lines", (p.brief("width").get("width") or {}).get("lines") == [])
    f.unlink()
    rc, out = p.run(sys.executable, TOOLS / "flow.py", "build")
    check("what flow.py itself writes is read", rc == 0 and p.brief("width")["width"]["built"], out)


def main():
    if "loop_verdict" not in (TOOLS / "board.py").read_text(encoding="utf-8"):
        check("board.py has the rounds", False)
    else:
        the_rule()
    with tempfile.TemporaryDirectory(prefix="foundry-rounds-") as td:
        base = Path(td).resolve()
        for case in (the_commands, held_and_damaged, the_width):
            try:
                case(base)
            except Exception as e:  # one case that cannot go on is a failure, and the next still runs
                check(f"{case.__name__} ran to its end", False, f"{type(e).__name__}: {e}")
    print(f"rounds test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
