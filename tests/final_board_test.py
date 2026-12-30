#!/usr/bin/env python3
"""The board, the founder's tool and the G.M.'s desk, as the last review before 0.4.0 found them wrong:
`python tests/final_board_test.py`.

  - a held `decide ask` keeps the id it printed, and a held answer lands on the question it was given for: whatever the
    order, with the roadmap's rows added meanwhile, with a question filed meanwhile by another way, and with a pending
    file an earlier version wrote (which kept neither);
  - a held text with U+2028, U+2029 or U+0085 in it is applied; an unknown badge is refused when the reading is held;
  - an answer that is held does not read as waiting on the user;
  - a block with no status is pending, in a shift promoted now or before;
  - a damaged entry of the state, or a null text, stops neither the audit, `push new` nor the pulse, and each is named;
  - what the tools print as the next step can be run as printed.

Every command is its own process, run from a copy of the tools in a scratch project (founder_board_test's). Nothing is
written outside the temp folder.
"""
import datetime as dt
import itertools
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from founder_board_test import Project, PY, ROADMAP

FAILS, OK = [], 0
BACKUPS, FRIDAY = "May we delete the old backups?", "May we ship on Friday?"
ASKS = {"D2": BACKUPS, "D3": FRIDAY}


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1800:]}" if got is not None else ""))


class Scratch(Project):
    """A founded project on a real roadmap whose one decision, D1, is in the register; everything is committed."""

    def __init__(self, base, name):
        super().__init__(base, name)
        code, out = self.founder("init", "--project", "Scratch")
        assert code == 0, out
        self.road.write_text(ROADMAP, encoding="utf-8", newline="\n")
        for args in (("milestone", "sync"), ("decide", "adopt", "D1")):
            code, out = self.board(*args)
            assert code == 0, out
        s = self.state()
        s["decisions"][0]["asked"] = "2020-01-01T06:00+00:00"
        self.write_state(**s)
        self.commit("founded")
        self.fresh = self.state_file.read_text(encoding="utf-8")
        self.pending = self.root / "out" / "foundry" / "pending-state.jsonl"

    def again(self):
        """Back to the state and the roadmap as they were founded, nothing held, no freeze."""
        self.state_file.write_text(self.fresh, encoding="utf-8", newline="\n")
        self.road.write_text(ROADMAP, encoding="utf-8", newline="\n")
        self.pending.unlink(missing_ok=True)
        (self.root / "out" / "foundry" / "freeze.json").unlink(missing_ok=True)

    def rows(self, *rows):
        self.road.write_text(ROADMAP + "".join(f"| {i} | {q} | Open | the user | M2 |\n" for i, q in rows), encoding="utf-8",
                             newline="\n")

    def ask(self, question):
        return self.board("decide", "ask", "--by", "FDR-1", "--question", question, "--needed-before", "M2")

    def answer(self, did, words):
        return self.board("decide", "answer", did, "--words", words)

    def register(self):
        """{question: (id, status, answer)} of the register, D1 left out."""
        return {d["question"]: (d["id"], d["status"], d.get("answer", "")) for d in self.state()["decisions"] if d["id"] != "D1"}

    def replay(self):
        if (self.root / "out" / "foundry" / "freeze.json").exists():
            self.freeze(False)
        return self.board("note", "--by", "MGR-1", "hello there")

    def held(self):
        return [json.loads(x) for x in self.pending.read_text(encoding="utf-8").split("\n") if x] if self.pending.exists() else []


def held_asks(p):
    # every order of two questions and their answers, each answer after its question
    steps = [("ask", "D2"), ("ask", "D3"), ("answer", "D2"), ("answer", "D3")]
    orders = [o for o in itertools.permutations(steps) if o.index(steps[0]) < o.index(steps[2]) and o.index(steps[1]) < o.index(steps[3])
              and o.index(steps[0]) < o.index(steps[1])]
    want = {BACKUPS: ("D2", "answered", "words for D2"), FRIDAY: ("D3", "answered", "words for D3")}
    for n, order in enumerate(orders):
        p.again()
        p.freeze(True)
        outs = [p.ask(ASKS[did]) if what == "ask" else p.answer(did, f"words for {did}") for what, did in order]
        check(f"held order {n + 1}: each is held, under the id it prints", all(rc == 0 and out.startswith(did) for (rc, out), (_, did)
              in zip(outs, order)), outs)
        p.rows(*([("D2", BACKUPS), ("D3", FRIDAY)] if n % 2 else [("D2", BACKUPS)]))
        rc, out = p.replay()
        check(f"held order {n + 1}: with the rows added, the ids and the answers are the ones given", rc == 0 and p.register() == want
              and "applied 4 of 4" in out, (order, p.register(), out))

    # the review's own case: only the second question is answered, only the first has its row
    p.again()
    p.freeze(True)
    p.ask(BACKUPS), p.ask(FRIDAY), p.answer("D3", "yes, go ahead")
    p.rows(("D2", BACKUPS))
    rc, out = p.replay()
    check("one row added, one answer: the answer is the asked question's and the other one is open",
          p.register() == {BACKUPS: ("D2", "open", ""), FRIDAY: ("D3", "answered", "yes, go ahead")}, (p.register(), out))

    # a row with the id and other words: which question it is cannot be told, so nothing is filed under it
    p.again()
    p.freeze(True)
    p.ask(BACKUPS), p.answer("D2", "no"), p.ask(FRIDAY), p.answer("D3", "yes")
    p.rows(("D2", "The old backups"))
    rc, out = p.replay()
    left = [h.get("failed") for h in p.held()]
    check("a row under the id with other words: that ask and its answer stay held with the reason, the other pair lands",
          p.register() == {FRIDAY: ("D3", "answered", "yes")} and len(left) == 2 and all(left) and "decide adopt D2" in out,
          (p.register(), left, out))

    # a question filed meanwhile by another way took the number
    for name, rows in (("no row", []), ("its row", [("D2", "Which colour?")])):
        p.again()
        p.freeze(True)
        p.ask(BACKUPS), p.ask(FRIDAY), p.answer("D2", "no, keep them"), p.answer("D3", "yes")
        s = p.state()
        s["decisions"].insert(0, {"id": "D2", "asked": "2030-01-01T06:30+00:00", "by": "FDR-1", "question": "Which colour?", "status": "open",
                                  "answer": ""})
        p.write_state(**s)
        p.rows(*rows)
        rc, out = p.replay()
        got = p.register()
        check(f"another question took D2 meanwhile ({name}): it stays unanswered, and both answers land on their own questions",
              got.get("Which colour?") == ("D2", "open", "") and got.get(BACKUPS) == ("D4", "answered", "no, keep them")
              and got.get(FRIDAY) == ("D3", "answered", "yes") and "held as D2" in out, (got, out))

    # an answer held for a question that is in the register, whose number is another question at the replay
    p.again()
    p.ask(BACKUPS)
    p.freeze(True)
    p.answer("D2", "no"), p.board("blocker", "add", "--what", "the clean-up", "--owner", "EMP-1", "--needs", "D2")
    s = p.state()
    s["decisions"][0]["question"] = "Which colour?"
    p.write_state(**s)
    rc, out = p.replay()
    check("an answer whose question is gone from the register is kept with the reason, and never given to the number's new question",
          p.register() == {"Which colour?": ("D2", "open", "")} and not p.state()["blockers"] and [bool(h.get("failed")) for h in p.held()]
          == [True, True] and "is another question now" in out, (p.register(), out))

    # the number of a held question is taken, and the user's answer comes after that: in the freeze, and as the first command
    # after it, whose own replay gives the held question another number
    for name in ("in the freeze", "after it"):
        p.again()
        p.freeze(True)
        p.ask(BACKUPS)
        s = p.state()
        s["decisions"].insert(0, {"id": "D2", "asked": "2030-01-01T06:30+00:00", "by": "FDR-1", "question": "Which colour?", "status": "open",
                                  "answer": ""})
        p.write_state(**s)
        if name == "after it":
            p.freeze(False)
        rc, out = p.answer("D2", "no, keep them")
        new = (re.search(r"give (D\d+) for it", out) or ["", ""])[1]
        check(f"an answer to a number that means two questions by now, {name}: refused, with the held one's number", rc == 2 and new
              and p.state()["decisions"][0].get("answer") == "", out)
        rc, out = p.answer(new, "no, keep them")
        p.replay()
        rc2, out2 = p.answer("D2", "blue")
        got = p.register()
        check(f"... and both can be answered by their own numbers, {name}", rc == rc2 == 0 and got["Which colour?"] == ("D2", "answered", "blue")
              and got[BACKUPS][1:] == ("answered", "no, keep them"), (got, out, out2))

    # the open list marks the question that was answered, not the one that took its number
    p.again()
    p.freeze(True)
    p.ask(BACKUPS), p.answer("D2", "no")
    s = p.state()
    s["decisions"].insert(0, {"id": "D2", "asked": "2030-01-01T06:30+00:00", "by": "FDR-1", "question": "Which colour?", "status": "open", "answer": ""})
    p.write_state(**s)
    out = p.board("decide", "list", "--open")[1]
    check("a question under the number of a held answer to another one still waits", "Which colour?" in out and "held until" not in out, out)

    # made directly, an id the roadmap or the register has is refused as before
    p.again()
    p.rows(("D2", BACKUPS))
    rc, out = p.board("decide", "ask", "--by", "FDR-1", "--question", BACKUPS, "--id", "D2")
    check("made directly, an id of the roadmap is refused, whatever the words", rc == 2 and "decide adopt D2" in out, out)


def old_pending(p):
    """What an earlier version left in the pending file: no --id on an ask, no ref on an answer."""
    at = lambda s: (dt.datetime(2030, 1, 1, 8, 0, s, tzinfo=dt.timezone.utc)).isoformat()
    ask = lambda q: ["decide", "ask", "--by", "FDR-1", "--question", q, "--needed-before", "M2"]
    answer = lambda did, w: ["decide", "answer", did, "--words", w]

    def write(*argvs):
        p.pending.write_text("".join(json.dumps({"id": f"20300101T0800{i:02d}-aaaaaaaa", "at": at(i), "argv": a}) + "\n"
                                     for i, a in enumerate(argvs)), encoding="utf-8", newline="\n")
    pair = (ask(BACKUPS), ask(FRIDAY), answer("D3", "yes, go ahead"))
    for name, rows in (("no row added", []), ("a row for each", [("D2", BACKUPS), ("D3", FRIDAY)])):
        p.again()
        write(*pair)
        p.rows(*rows)
        rc, out = p.replay()
        check(f"held by an earlier version, {name}: the ids are the ones it printed and the answer lands on its question",
              p.register() == {BACKUPS: ("D2", "open", ""), FRIDAY: ("D3", "answered", "yes, go ahead")}, (p.register(), out))
    # the first one's row alone: it was added since (D3 is Friday), or it stood there before the ask, not committed, and
    # that version printed D3 for the backups. The two look the same afterwards
    p.again()
    write(*pair)
    p.rows(("D2", BACKUPS))
    rc, out = p.answer("D3", "yes, go ahead")
    reg = p.register()
    check("held by an earlier version, the first one's row: the ids fit the roadmap, and the answer is kept, not guessed; nor is one "
          "given in the same breath", rc == 2 and reg == {BACKUPS: ("D2", "open", ""), FRIDAY: ("D3", "open", "")}
          and [h["argv"][1] for h in p.held()] == ["answer"] and "earlier version" in out, (reg, out))
    rc, out = p.answer("D3", "yes, go ahead")
    check("... and is given by hand after a look at the list", rc == 0 and p.register()[FRIDAY] == ("D3", "answered", "yes, go ahead"), out)
    for name, rows, took in (("a row in other words", [("D2", "The old backups")], None), ("another question under D2", [], "Which colour?")):
        p.again()
        write(*pair, answer("D2", "no"))
        p.rows(*rows)
        if took:
            s = p.state()
            s["decisions"].insert(0, {"id": "D2", "asked": "2030-01-01T09:00+00:00", "by": "FDR-1", "question": took, "status": "open", "answer": ""})
            p.write_state(**s)
        rc, out = p.replay()
        reg = p.register()
        check(f"held by an earlier version, {name}: no question gets an answer that may be another's; both are kept and named",
              reg and all(v[1] == "open" for v in reg.values()) and BACKUPS in reg and FRIDAY in reg
              and [h["argv"][1] for h in p.held()] == ["answer"] * 2 and "earlier version" in out, (reg, out))
        rc, out = p.board("note", "--by", "MGR-1", "again")
        check("... and the next command leaves them as they are", len(p.held()) == 2 and p.register() == reg, out)
    p.again()
    write(["decide", "adopt", "D2"], answer("D2", "no"), answer("D1", "no"))
    p.rows(("D2", BACKUPS))
    rc, out = p.replay()
    check("held by an earlier version, an adopted row and its answer: applied as they were", p.register() == {BACKUPS: ("D2", "answered", "no")}, out)
    # the same question stood in the roadmap already, unadopted: that version counted past its row
    p.again()
    p.rows(("D2", BACKUPS))
    p.commit("a row nobody adopted")
    write(ask(BACKUPS), ask(FRIDAY), answer("D3", "no"))
    rc, out = p.replay()
    check("held by an earlier version, the question's own row committed before the ask: the ids are still the printed ones",
          p.register() == {BACKUPS: ("D3", "answered", "no"), FRIDAY: ("D4", "open", "")}, (p.register(), out))
    p.again()
    p.commit("back")
    # and more edits held by this version on top of it, in the same freeze
    p.again()
    write(*pair)
    p.freeze(True)
    rc, out = p.answer("D2", "no")
    third = p.ask("Which colour?")[1]
    p.rows(("D2", BACKUPS))
    p.replay()
    check("this version's edits on top of an earlier one's: each answer on its own question, the new one numbered after them",
          rc == 0 and third.startswith("D4 filed") and p.register() == {BACKUPS: ("D2", "answered", "no"), FRIDAY: ("D3", "answered", "yes, go ahead"),
                                                                        "Which colour?": ("D4", "open", "")}, (p.register(), out, third))


def held_text_and_badge(p):
    p.again()
    p.freeze(True)
    for ch in ("\u2028", "\u2029", "\x85"):
        p.board("note", "--by", "MGR-1", f"before{ch}after")
    rc, out = p.board("pending")
    check("a held text with a line separator in it is one edit", "UNREADABLE" not in out and out.startswith("3 edit(s)"), out)
    p.freeze(False)
    rc, out = p.board("usage", "41")
    check("... and is applied after the freeze", {n["text"] for n in p.state().get("notes", [])} >= {f"before{c}after" for c in ("\u2028", "\u2029", "\x85")}
          and "cannot be read" not in out and not p.pending.exists(), out)
    p.freeze(True)
    rc, out = p.board("usage", "40", "--badge", "NOPE-77", "--when", "before")
    check("an unknown badge is refused when the reading is held", rc == 2 and "is on no roster line" in out and not p.held(), out)


def waiting(p):
    p.again()
    p.ask(BACKUPS), p.ask(FRIDAY)
    p.freeze(True)
    p.answer("D2", "no")
    line = lambda text, did: next((x for x in text.splitlines() if x.strip().startswith(did)), "")
    out = p.board("decide", "list", "--open")[1]
    check("decide list --open keeps the answered one and marks it held", "2 decision(s) open" in out and "answered, held until" in line(out, "D2")
          and "held until" not in line(out, "D3"), out)
    attn = json.loads(p.board("brief", "--keys", "attention")[1])["attention"]
    check("the brief says so too, and only the other one waits on the user", any(a.startswith("[held] D2 answered, held until") for a in attn)
          and not any("D2 waits" in a for a in attn) and any("D3 waits on the user" in a for a in attn), attn)
    held = p.held()
    p.pending.write_text(json.dumps({**held[0], "failed": "why"}) + "\n", encoding="utf-8")
    attn = json.loads(p.board("brief", "--keys", "attention")[1])["attention"]
    check("a held answer marked failed is not an answer: it waits again", any("D2 waits on the user" in a for a in attn), attn)
    f = p.root / "out" / "foundry" / "freeze.json"
    f.write_text(json.dumps({**json.loads(f.read_text(encoding="utf-8")), "at": time.time() - 7200, "max_s": 60}), encoding="utf-8")
    attn = json.loads(p.board("brief", "--keys", "attention")[1])["attention"]
    check("a freeze past its limit names the command that lifts it whole", any('freeze off --by "' in a for a in attn), attn)
    rc, out = p.board("note", "--by", "MGR-1", "x y z")
    check("... and so does an edit held under it", rc == 4 and 'freeze off --by "' in out, out)


def statusless(p):
    p.again()
    plan = lambda n: {"id": f"S{n}", "title": f"Shift {n}", "crew_max": 2, "blocks": [
        {"title": f"b{n}{i}", "time": "1h", "done_when": "it runs"} for i in (1, 2)]}
    p.write_state(queue=[plan(2), plan(3)])
    rc, out = p.board("promote")
    check("promote writes pending on a block with no status", rc == 0 and [b.get("status") for b in p.state()["shift"]["blocks"]] == ["pending"] * 2, out)
    s = p.state()
    for b in s["shift"]["blocks"]:
        b.pop("status", None)  # as an earlier version's promote left them
    p.write_state(**s)
    out = p.board("check")[1]
    check("check names the first block of a shift with no statuses", "next block: 1h b21" in out and "none pending" not in out, out)
    doc = json.loads(p.board("brief", "--keys", "blocks,next_block")[1])
    check("... and so does the brief", (doc["next_block"] or {}).get("title") == "b21" and [b["status"] for b in doc["blocks"]] == ["pending"] * 2, doc)


def damaged(p):
    p.again()
    say = p.root / "goal.py"
    say.write_text("print('[MET    ] APP-1 it starts')\n", encoding="utf-8")
    (p.root / ".foundry" / "gm.toml").write_text(f"[goal]\ncommand = '\"{PY}\" goal.py'\n", encoding="utf-8")
    p.run("git", "status")
    good = p.state()
    good.update(shift={"id": "S1", "title": "one", "milestone": "M1", "crew_max": 2,
                       "blocks": [{"title": "b1", "time": "1h", "done_when": "APP-1", "status": "pending", "checkpoint": "G1"}]},
                queue=[{"id": "S2", "title": "two", "milestone": "M2", "crew_max": 2, "blocks": [{"title": "b2", "time": "1h", "done_when": "x", "checkpoint": "G1"}]}],
                failures=[{"id": "F001", "what": "it fell over", "status": "planned", "plan": "p", "owner": "o"}],
                usage={"stop": 80, "points": [{"at": "2030-01-01T06:00+00:00", "weekly": 10}]})
    p.write_state(**good)
    base = len(json.loads(p.founder("audit", "--json")[1])["problems"])
    check("the fixture's audit is clean", base == 0, p.founder("audit", "--json")[1])
    good = p.state()

    def put(path, v):
        s = json.loads(json.dumps(good))
        at = s
        for k in path[:-1]:
            at = at[k]
        at[path[-1]] = v
        p.write_state(**s)
    cases = [(("decisions", 0), None, "decisions[0]"), (("decisions", 0, "question"), None, "decisions[0]"), (("decisions", 0), 7, "decisions[0]"),
             (("failures", 0), None, "failures[0]"), (("failures", 0), "x", "failures[0]"), (("queue", 0), None, "queue[0]"),
             (("usage", "points"), [3], "usage.points[0]"), (("usage", "points", 0, "weekly"), "x", "usage.points[0]"),
             (("usage", "stop"), "x", "usage.stop"), (("usage", "stop"), None, ""), (("usage",), [3], "usage"),
             (("shift", "blocks", 0, "done_when"), None, ""), (("queue", 0, "blocks", 0, "title"), None, "")]
    for n, (path, v, named) in enumerate(cases):
        put(path, v)
        what = f"{'.'.join(map(str, path))} = {json.dumps(v)}"
        rc, out = p.founder("audit", "--json")
        probs = json.loads(out)["problems"] if out.startswith("{") else [out]
        check(f"audit, {what}: it runs" + (", names the entry and does not end clean" if named else ""), out.startswith("{") and
              (rc == 1 and any("state.json: " + named in x for x in probs) if named else rc == 0), (rc, probs))
        rc, out = p.founder("push", "new", f"case-{n}")
        check(f"push new, {what}: the draft is written" + (" and the entry named" if named else ""),
              rc == 0 and "wrote " in out and ("state.json: " + named in out if named else "! " not in out), out)
        rc, out = p.tool("gm", "pulse", "--json")
        todo = json.loads(out)["todo"] if out.startswith("{") else [out]
        check(f"pulse, {what}: it is drawn" + (" and the entry named" if named else ""), out.startswith("{")
              and (any("state.json: " + named in x for x in todo) if named else not any("state.json" in x for x in todo)), (rc, todo))
    put(("decisions", 0), None)
    F = json.loads(p.founder("audit", "--json")[1])["findings"]
    check("a damaged decision still counts as an open one", F["decisions_open"] == 1, F)
    put(("usage", "points", 0), {"at": "t", "weekly": 95})
    out = p.founder("audit")[1]
    check("a reading past the stop counts whatever its time says", "is at or past the stop" in out, out)
    for text in ("[1]", "{"):
        p.state_file.write_text(text, encoding="utf-8")
        a, g = p.founder("audit"), p.tool("gm", "pulse", "--no-goal")
        check(f"a state that is {text!r}: the audit and the pulse say so and do not end clean", a[0] == 1 and "PROBLEM   docs/progress/state.json" in a[1]
              and g[0] == 1 and "docs/progress/state.json" in g[1], (a, g))


def printed(p):
    p.again()
    p.road.write_text(ROADMAP.replace("| M2 | Store", "| M1 | Second title | APP-01 | dup |\n| M2 | Store"), encoding="utf-8", newline="\n")
    out = p.board("check")[1]
    check("two rows with one id: the check says the first is read, as the tools do", "more than one milestone row for M1: the first one is read" in out, out)
    # the road graph's two files are committed with the map: Now's tree stands
    p.again()
    p.commit("back")
    p.board("now", "--headline", "h", "--position", "p", "--tree", "auto")
    flow = p.root / "docs" / "flow"
    flow.mkdir(parents=True, exist_ok=True)
    for n in ("road.graph.json", "road.edits.jsonl"):
        (flow / n).write_text("{}\n", encoding="utf-8")
    p.commit("state, map and graph")
    out = p.board("check", "--no-build")[1]
    check("the road graph's files committed with the map are no work after Now", "Now says the tree" not in out, out)
    (flow / "road.graph.json").write_text("{ }\n", encoding="utf-8")
    out = p.board("check", "--no-build")[1]
    check("... and one that is not committed still reads as dirty", "The tree is dirty" in out, out)
    (flow / "x.plan.toml").write_text("x\n", encoding="utf-8")
    p.commit("a plan")
    out = p.board("check", "--no-build")[1]
    check("... and a plan file beside them still is work", re.search(r"Now says the tree.*x\.plan\.toml", out), out)


def unborn(base):
    p = Project(base, "unborn")
    p.founder("init", "--project", "Scratch")
    rc, out = p.founder("doctor")
    check("doctor in a repository with no commit asks for the first commit, not for another main_branch",
          rc == 1 and re.search(r"PROBLEM main_branch \(main\) has no commit yet", out) and "Set main_branch" not in out, out)
    p.commit("first")
    out = p.founder("doctor")[1]
    check("... and is content with it after that", "no commit yet" not in out and "PROBLEM main_branch" not in out, out)
    p.git("branch", "-m", "trunk")
    rc, out = p.founder("doctor")
    check("a main_branch that is no branch is named as before", rc == 1 and "Set main_branch in the profile" in out, out)


def next_step(base):
    p = Project(base, "plans")
    p.founder("init", "--project", "Scratch")
    p.commit("first")
    rc, minted = p.tool("office", "found", "--name", "root")
    badge = next((x[7:].strip() for x in minted.splitlines() if x.startswith("badge: FB1 ")), "")
    rc, out = p.tool("plan_flow", "new", "p1", "--title", "P", "--by", badge)
    check("plan_flow.py new prints a build that runs as printed, with --by", rc == 0 and 'plan_flow.py build p1 --by "<your line>"' in out, (badge, out, minted))
    rc, out = p.tool("plan_flow", "build", "p1", "--by", badge)
    check("... which it does", rc in (0, 1) and "takes the manager's badge" not in out, (rc, out))


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-final-board-", ignore_cleanup_errors=True) as td:
        base = Path(td).resolve()
        p = Scratch(base, "proj")
        for part in (held_asks, old_pending, held_text_and_badge, waiting, statusless, damaged, printed):
            part(p)
        unborn(base)
        next_step(base)
    print(f"final_board_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
