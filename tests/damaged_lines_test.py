#!/usr/bin/env python3
"""Damaged and wrong-typed input to the journal, the flow tools and the plan charts:
`python tests/damaged_lines_test.py`.

  - a line file (the journal, the time clock as flow.py reads it, the graph's edit log) with a line that is cut off,
    not UTF-8, or JSON but no object: the line is left out and said, and the next append starts on a fresh line;
  - the graph's edit log is a signed chain, so there such a line still reads as tampering;
  - a graph node with no type, and a road 1,200 links long;
  - one wrong-typed value in one plan file, which is that plan's problem and no other's;
  - an error no tool expected: one line that names the file, exit 2, the traceback with FOUNDRY_DEBUG=1.

Everything runs on a scratch project and a scratch crew office in a temp folder.
"""
import copy
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
FAILS, OK = [], 0
WRONG = (None, 5, "zz", [], {})  # what each value of a file is replaced with, one at a time

ROADMAP = """# Fixture

| **R0 Boots** | boots | BOOT-01 | M1 | x |
| **1.0** | ga | every P0 PASS | none | x |

| M1 | Boot | BOOT-01 | First |
| M2 | Core | SYS-01 | Needs M1 and D1 |

| BOOT-01 | P0 | Open | M1 | n |
| SYS-01 | P0 | Open | M2 | n |

| D1 | Thing | Open: x | the user | M2 (SYS-01) |
"""
STATE = {"milestones": [{"id": "M1", "title": "Boot", "status": "planned", "lane": "G1"}, {"id": "M2", "title": "Core", "status": "planned"}],
         "phases": [{"id": "P1", "title": "One", "status": "planned"}],
         "failures": [{"id": "F001", "what": "x", "status": "open", "lane": "G1", "at": "2026-01-02"}],
         "research_review": [{"kind": "review", "topic": "M1", "date": "2026-01-02", "findings": ["GO"]}],
         "usage": {"stop": 80, "reset": "2026-01-08T00:00", "points": [{"at": "2026-01-02T00:00", "weekly": 5}, {"at": "2026-01-02T05:00", "weekly": 9}]},
         "shift": {"blocks": [{"title": "Q1: M1 boot", "status": "pending", "time": "1h", "checkpoint": "G1"}]}}
PLAN = {"meta": {"title": "A plan", "question": "Why?", "buys": ["speed"]},
        "stage": [{"id": "S1", "title": "First", "about": "x"}],
        "step": [{"id": "A1", "stage": "S1", "title": "One", "what": "do it", "state": "new", "effort": "S", "confidence": "read", "needs": [],
                  "anchor": ["docs/ROADMAP.md", "Fixture"]},
                 {"id": "A2", "stage": "S1", "title": "Two", "state": "have", "effort": "M", "confidence": "memory", "needs": ["A1"]}],
        "decision": [{"id": "Q1", "title": "Which", "question": "Which?", "options": ["a", "b"], "lean": "a", "answer": "", "gates": ["S1"], "roadmap": "D1"}],
        "lane": [{"id": "L1", "of": "S1", "title": "Proof", "checks": ["one"]}],
        "section": [{"title": "More", "items": ["x"]}]}


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1200:]}" if got is not None else ""))


def value(v):
    """One value as TOML."""
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k} = {value(x)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "[" + ", ".join(value(x) for x in v) + "]"
    return json.dumps(v)


def toml(doc):
    """A plan as TOML text, whatever kind each value has; None is a key left out."""
    return "".join(f"{k} = {value(v)}\n" for k, v in drop(doc).items())


def drop(v):
    if isinstance(v, dict):
        return {k: drop(x) for k, x in v.items() if x is not None}
    return [drop(x) for x in v if x is not None] if isinstance(v, list) else v


def mutants(doc, pre=()):
    """(where, a copy of the document with that one value replaced) for every value in it and every wrong kind."""
    def places(v, at):
        yield at
        for k, x in v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ():
            yield from places(x, at + (k,))
    for at in list(places(doc, pre))[1:]:
        for w in WRONG:
            new = copy.deepcopy(doc)
            cur = new
            for k in at[:-1]:
                cur = cur[k]
            cur[at[-1]] = copy.deepcopy(w)
            yield f"{'.'.join(map(str, at))} = {w!r}", new


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-damaged-lines-") as td:
        base = Path(td).resolve()
        root, off = base / "proj", base / "office"
        flow_dir = root / "docs" / "flow"
        for d in (root / "docs" / "progress", flow_dir, off, root / "gym" / "series"):
            d.mkdir(parents=True)
        road, state = root / "docs" / "ROADMAP.md", root / "docs" / "progress" / "state.json"
        road.write_text(ROADMAP, encoding="utf-8")
        state.write_text(json.dumps(STATE), encoding="utf-8")
        for k in [k for k in os.environ if k.startswith(("FOUNDRY_", "GIT_"))]:
            os.environ.pop(k)
        os.environ.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_PATHS_OFFICE=str(off),
                          GIT_CEILING_DIRECTORIES=str(base), PYTHONDONTWRITEBYTECODE="1")
        sys.path.insert(0, str(TOOLS))
        sys.dont_write_bytecode = True
        import flow
        import flow_graph
        import foundry_profile as fp
        import journal
        import office
        import plan_flow

        def run(tool, *args, **env):
            r = subprocess.run([sys.executable, str(TOOLS / tool), *map(str, args)], cwd=str(root), env={**os.environ, **env},
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            return r.returncode, (r.stdout or "") + (r.stderr or "")

        # --- the reader and the writer of a line file ---
        f = base / "lines.jsonl"
        check("read_jsonl: a missing file is no line and no note", fp.read_jsonl(f) == ([], []))
        fp.append_jsonl(f, {"a": "caf\u00e9 \u2028 x"})
        check("append_jsonl: one line, the letters as they are", f.read_bytes() == '{"a": "caf\u00e9 \u2028 x"}\n'.encode("utf-8"), f.read_bytes())
        with open(f, "ab") as fh:
            fh.write(b'\n5\n[1]\n\xff{}\n{"b": 2}\r\n' + b"[" * 100000 + b'\n{"cut": ')
        fp.append_jsonl(f, {"c": 3})
        rows, notes = fp.read_jsonl(f)
        check("append_jsonl: a cut-off last line is not glued to the new one; read_jsonl: the objects, a U+2028 cuts none",
              rows == [{"a": "caf\u00e9 \u2028 x"}, {"b": 2}, {"c": 3}], rows)
        check("read_jsonl: each line that is no JSON object is one note with its line number, a blank line is none",
              [n.split(":")[0] for n in notes] == [f"line {n}" for n in (3, 4, 5, 7, 8)], notes)

        # --- the graph's edit log is a signed chain ---
        key = office.load_key(off)
        mgr = office.make_line(key, {"ID": "MGR-1", "NAME": "TEST", "ROLE": "MANAGER", "KIND": "SESSION", "SHIFT": "T1", "SLOT": "DAY", "ISSUED": "1"})
        office.write_roster(off, {"v": 1, "manager": "MGR-1", "badges": {"MGR-1": {"id": "MGR-1", "line": mgr, "role": "MANAGER", "name": "TEST"}}})
        G = ("flow.py", "graph")
        code, out = run(*G, "seed", "--by", mgr)
        code2, out2 = run(*G, "node", "set", "M1", "--note", "first \u2028 line", "--by", mgr)
        check("the scratch graph is seeded and edited", code == code2 == 0, out + out2)
        asset, log = flow_dir / "road.graph.json", flow_dir / "road.edits.jsonl"
        whole, sound = log.read_bytes(), asset.read_bytes()
        code, out = run(*G, "verify")
        check("a log whose text holds a U+2028 is sound", code == 0 and "graph ok" in out, out)
        first, last = whole.split(b"\n")[:2]
        for what, text in (("a list between two entries", first + b"\n[1]\n" + last + b"\n"), ("a number at the end", whole + b"5\n"),
                           ("a line that is not UTF-8", first + b"\n\xff\xfe\n" + last + b"\n"), ("half a line at the end", whole + b'{"seq": 3, "by'),
                           ("null as the only line", b"null\n"), ("an entry cut in two", first[:50] + b"\n" + first[50:] + b"\n" + last + b"\n")):
            log.write_bytes(text)
            code, out = run(*G, "verify")
            check(f"the edit log with {what}: verify says TAMPERED and why, exit 1", code == 1 and "TAMPERED" in out and "(line " in out
                  and "Traceback" not in out, (code, out))
            code, out = run(*G, "node", "set", "M2", "--note", "x", "--by", mgr)
            check(f"the edit log with {what}: no edit goes on top of it", code == 3 and "refused" in out and "Traceback" not in out
                  and log.read_bytes() == text, (code, out))
            code, out = run("flow.py", "brief")
            check(f"the edit log with {what}: the brief still prints and says so", code == 0 and "TAMPERED" in out and "Traceback" not in out, (code, out))
            code, out = run(*G, "repair", "--by", mgr)
            mended = what == "half a line at the end"
            check(f"the edit log with {what}: repair {'takes the cut line out' if mended else 'refuses, and writes nothing'}",
                  (code == 0 and log.read_bytes() == whole) if mended else (code == 3 and log.read_bytes() == text), (code, out))
        log.write_bytes(whole[:-1])  # a whole entry that lost its newline: nothing is damaged, and the next one is not glued to it
        code, out = run(*G, "node", "set", "M2", "--note", "x", "--by", mgr)
        check("an edit after an entry with no newline starts on a fresh line", code == 0 and run(*G, "verify")[0] == 0
              and log.read_bytes().count(b"\n") == 3, out)
        log.write_bytes(whole)
        asset.write_bytes(sound)

        # --- a graph node with no type, and links of a wrong shape ---
        for what, change, word in (("a node with no type", lambda g: g["nodes"]["M1"].pop("type"), "node M1 has no known type"),
                                   ("a node that is no table", lambda g: g["nodes"].update(M1=5), "node M1 has no known type"),
                                   ("a node of an unknown type", lambda g: g["nodes"]["M1"].update(type=["x"]), "node M1 has no known type"),
                                   ("a link with ids that are no list", lambda g: g["edges"][0].update(ids=5), "ids that are not a list")):
            g = json.loads(sound)
            change(g)
            asset.write_text(json.dumps(g), encoding="utf-8")
            for args in (("graph", "show"), ("graph", "show", "M1"), ("graph", "trace", "M1"), ("graph", "verify"), ("edges",), ("brief",), ("build",), ("selftest",),
                         ("graph", "link", "M1", "M2", "--by", mgr)):
                code, out = run("flow.py", *args)
                check(f"{what}: `flow.py {' '.join(args[:3])}` does not trace back", "Traceback" not in out and "did not expect" not in out, (code, out))
                if args[-1] in ("verify", "edges", "brief", "selftest") or "link" in args:
                    check(f"{what}: `flow.py {' '.join(args[:2])}` names it", word in out, (code, out))
        asset.write_bytes(sound)

        # --- a long road, and loops ---
        n = 1200
        ids = [f"M{i}" for i in range(1, n + 1)]
        chain = [{"from": a, "out": "done", "to": b, "in": "after"} for a, b in zip(ids, ids[1:])]
        check("cycle: a chain of 1,200 links has none", flow_graph.cycle(chain) is None)
        loop = flow_graph.cycle(chain + [{"from": ids[-1], "to": ids[0]}])
        check("cycle: closed, the whole chain is the loop", loop == ids + ids[:1], loop and len(loop))
        rnd = random.Random(7)
        for _ in range(300):  # against the plain meaning: a loop exists when some node reaches itself
            es = [{"from": a, "to": b} for a, b in {(rnd.choice("abcdef"), rnd.choice("abcdef")) for _ in range(rnd.randint(1, 9))}]
            got, pairs = flow_graph.cycle(es), {(e["from"], e["to"]) for e in es}
            real = any(e["to"] == x or any(l["to"] == x for _, l in flow_graph.trace({"edges": es}, e["to"], False)) for x in "abcdef" for e in es if e["from"] == x)
            if bool(got) != real or (got and (got[0] != got[-1] or any(p not in pairs for p in zip(got, got[1:])))):
                check("cycle: what it names is a loop, and it finds one when there is one", False, (es, got))
                break
        else:
            check("cycle: what it names is a loop, and it finds one when there is one", True)
        asset.write_text(json.dumps({"v": 1, "head": None, "nodes": {i: {"type": "milestone"} for i in ids}, "edges": chain}), encoding="utf-8")
        code, out = run("flow.py", "brief")
        got = json.loads(out[out.index("{"):]) if code == 0 else {}
        check("a road of 1,200 milestones, one after the other, is read to its end",
              code == 0 and got["width"]["chain"] == ids and set(ids) <= set(got["milestones"]), (code, out[-600:]))
        steps = {f"A{i}": [f"A{i - 1}"] if i > 1 else [] for i in range(n, 0, -1)}
        check("a plan's 1,200 steps, each needing the one before, hold no cycle; closed, they do",
              plan_flow.cycle(list(steps), steps) is None and plan_flow.cycle(list(steps), {**steps, "A1": [f"A{n}"]}) in steps)
        asset.write_bytes(sound)

        # --- the journal ---
        J = ("journal.py",)
        code, out = run(*J, "add", "--badge", mgr, "--kind", "hole", "--what", "the first")
        check("an entry is logged", code == 0 and out.startswith("J1 logged"), out)
        jf = off / "journal.jsonl"
        good = jf.read_bytes()
        entry = json.loads(good)
        odd = [5, [1], None, "x", {"ev": "add"}, {"ev": 5, "at": 1}, {"ev": "plan", "at": entry["at"], "by": "MGR-1", "ids": 5},
               {"ev": "status", "at": entry["at"], "by": "MGR-1", "ids": [1]}] + [{**entry, k: w} for k in entry if k != "ev" for w in (5, [], {}) if type(w) is not type(entry[k])
                                                                              and not (k == "at" and w == 5)]
        for v in odd:
            jf.write_bytes(good + (json.dumps(v) + "\n").encode())
            try:
                f0 = journal.facts(off, {}, entry["at"] + 5)
                said = f0["skipped"] == 1 and len(f0["entries"]) == 1 and any("malformed" in w for w in journal.warnings(off, {}, entry["at"] + 5))
            except Exception as e:  # noqa: BLE001 - a traceback is what this case is about
                said = f"{type(e).__name__}: {e}"
            check(f"a journal line {json.dumps(v)[:70]} is left out and counted", said is True, said)
        jf.write_bytes(good + b'5\n\xff\n{"at": 1, "ev": "a')
        for args in (("mine", "--badge", mgr), ("show", "--badge", mgr, "J1"), ("due",), ("add", "--badge", mgr, "--kind", "hole", "--what", "the second"), ("mine", "--badge", mgr)):
            code, out = run(*J, *args)
            check(f"`journal.py {args[0]}` goes on past damaged lines and names them", code == 0 and "3 damaged line(s)" in out and "line 2:" in out
                  and "Traceback" not in out, (code, out))
        check("the entry after a cut-off line is whole, with the next id", "J2 hole" in out and "the second" in out, out)

        # a line damaged after it was whole moves no other entry's id, so no plan or approval passes to another entry
        jf.unlink()
        for w in ("one", "two", "three", "four"):
            run(*J, "add", "--badge", mgr, "--kind", "hole", "--what", w)
        lines = jf.read_bytes().split(b"\n")
        named = [{"at": entry["at"], "ev": "plan", "by": "MGR-1", "ids": [3], "fix": "f"}, {"at": entry["at"], "ev": "approve", "by": "MGR-1", "ids": [3], "words": "yes"}]
        jf.write_bytes(b"\n".join([lines[0], b"\xff" + lines[1], *lines[2:4], *(json.dumps(e).encode() for e in named), b""]))
        es = journal.fold(journal.read_j(off))[0]
        check("an `add` damaged later: the others keep their ids, and the approval its entry",
              {n: x["what"] for n, x in es.items()} == {1: "one", 3: "three", 4: "four"} and [n for n, x in es.items() if x["approved"]] == [3], es)
        code, out = run(*J, "add", "--badge", mgr, "--kind", "hole", "--what", "five")
        check("the next entry's number is the highest and one", "J5 logged" in out, out)
        old = [{k: v for k, v in entry.items() if k != "n"}] * 3
        jf.write_text("".join(json.dumps(e) + "\n" for e in old), encoding="utf-8")
        check("lines from before the number was written are numbered by their place", list(journal.fold(journal.read_j(off))[0]) == [1, 2, 3])
        pack = base / "pack.jsonl"
        pack.write_bytes(b'{"crew": "other", "id": "J1", "what": "x"}\n5\n{"crew": "oth')
        rows, why = journal.read_pack(str(pack))
        check("another crew's file: the whole lines are read and the damaged ones named", len(rows) == 1 and "2 damaged" in why and "line 2:" in why, (rows, why))

        # --- one wrong value in the state, or one bad line in the clock: the page and the brief are still built ---
        real_git, flow.git = flow.git, lambda *a, **k: ""  # git is asked once per build and has nothing to say here
        now, bad = 1767400000.0, []

        def build(what):
            try:
                M = flow.build_model(root, now)
                F = flow.flow_numbers(M)
                finds = flow.findings(M, F)
                flow.render(M, F, finds)
                return flow.brief(M, F, finds)
            except Exception as e:  # noqa: BLE001
                bad.append(f"{what}: {type(e).__name__}: {e}")

        for what, doc in mutants(STATE):
            state.write_text(json.dumps(doc), encoding="utf-8")
            build(what)
        check("flow.py builds whatever one value of state.json is", not bad, bad[:8])
        state.write_text(json.dumps(STATE), encoding="utf-8")
        del bad[:]
        clock = off / "timeclock.jsonl"
        punch = {"at": now - 60, "ev": "progress", "id": "MGR-1", "pct": 5, "eta": now + 60, "note": "x", "waiting_on": "y"}
        for line in [json.dumps(v).encode() for v in (5, [], None, {"ev": "in"})] + [b"\xff\xfe", b'{"at": 1, "ev'] + \
                    [json.dumps({**punch, k: w}).encode() for k in punch for w in (*WRONG, 1795572961000)]:
            clock.write_bytes(json.dumps({**punch, "ev": "in"}).encode() + b"\n" + line + b"\n")
            b = build(f"clock line {line[:80]!r}")
            if b and b'"waiting_on"' not in line and not any("timeclock lines" in w for w in b["warnings"]):
                bad.append(f"clock line {line[:80]!r} was left out in silence")
        check("flow.py builds whatever one line of the time clock is, and says when it left it out", not bad, bad[:8])
        clock.unlink()
        flow.git = real_git

        # --- one wrong value in one plan ---
        (flow_dir / "good.plan.toml").write_text(toml(PLAN), encoding="utf-8")
        poor = flow_dir / "poor.plan.toml"
        poor.write_text(toml(PLAN), encoding="utf-8")
        code, out = run("plan_flow.py", "selftest")
        check("the scratch plans are sound", code == 0, out)
        plan_flow.flow.git, real_git = (lambda *a, **k: ""), plan_flow.flow.git
        del bad[:]
        for what, doc in mutants(PLAN):
            poor.write_text(toml(doc), encoding="utf-8")
            try:
                nodes, edges, probs, meta = plan_flow.chart("poor")["model"](root)
                if nodes:
                    plan_flow.render(plan_flow.graph_data(root, nodes, edges, probs, meta, now))
            except Exception as e:  # noqa: BLE001
                bad.append(f"{what}: {type(e).__name__}: {e}")
        check("a plan is modelled and drawn whatever one value of it is", not bad, bad[:8])
        plan_flow.flow.git = real_git
        for key_, w in (("title", 5), ("state", ["new"]), ("effort", {}), ("what", 5), ("needs", "A1"), ("anchor", 5), ("stage", ["S1"])):
            doc = copy.deepcopy(PLAN)
            doc["step"][1][key_] = w
            poor.write_text(toml(doc), encoding="utf-8")
            probs = plan_flow.chart("poor")["model"](root)[2]
            check(f"a step's {key_} = {w!r} is one problem that names the step", len(probs) == 1 and probs[0].startswith("A2: "), probs)
        for what, data in (("a wrong-typed state", toml({**PLAN, "step": [{**PLAN["step"][0], "state": ["new"]}]}).encode()), ("not UTF-8", b'x = "\xff"\n'), ("not TOML", b"x = \n")):
            poor.write_bytes(data)
            code, out = run("plan_flow.py", "list")
            check(f"{what} in one plan: list still names both", code == 0 and "good " in out and "poor " in out and "1 problems" in out and "Traceback" not in out, (code, out))
            out_dir = base / ("out-" + what.replace(" ", "-"))
            code, out = run("plan_flow.py", "build", "--out", out_dir)
            check(f"{what} in one plan: the other is still built, with one PROBLEM line", (out_dir / "good.html").is_file()
                  and out.count("PROBLEM") == 1 and "Traceback" not in out, (code, out))
            code, out = run("plan_flow.py", "selftest")
            check(f"{what} in one plan: selftest fails on it alone", code == 1 and out.count("PROBLEM") == 1 and "good flow selftest" in out
                  and "Traceback" not in out, (code, out))
        poor.write_text(toml(PLAN).replace('"A plan"', '"A plan", written = 2026-01-02'), encoding="utf-8")
        check("a date written without quotes is a text on the page, not a problem", plan_flow.chart("poor")["model"](root)[2:][0] == []
              and plan_flow.chart("poor")["model"](root)[3]["plan"]["written"] == "2026-01-02")

        # --- an error no tool expected ---
        table = root / "gym" / "lane-inputs.toml"
        table.write_text("[lanes]\nG1 = 5\n", encoding="utf-8")
        blocked = base / "file"
        blocked.write_text("x", encoding="utf-8")
        latin = base / "latin.txt"
        latin.write_bytes(b"caf\xe9")
        code, out = run("lanes_for.py", "no-such-revision")
        check("lanes_for.py: a git error is exit 2, as its help says", code == 2 and out.startswith("lanes_for: ") and "Traceback" not in out, (code, out))
        for tool, args, named in (("lanes_for.py", ("--files", "a"), "lane-inputs.toml"), ("plan_flow.py", ("build", "good", "--out", blocked / "x"), str(blocked)),
                                  ("flow.py", ("build", f"--out={blocked / 'x'}"), str(blocked)),
                                  ("journal.py", ("add", "--badge", mgr, "--kind", "hole", "--what-file", latin), "latin.txt")):
            code, out = run(tool, *args)
            err = [x for x in out.splitlines() if x.startswith(tool + ": stopped")]
            check(f"{tool}: an error it did not expect is one line that names the file, exit 2", code == 2 and len(err) == 1 and named in err[0]
                  and "Traceback" not in out, (code, out))
            code, out = run(tool, *args, FOUNDRY_DEBUG="1")
            check(f"{tool}: FOUNDRY_DEBUG=1 adds the traceback, exit 2", code == 2 and "Traceback" in out and tool + ": stopped" in out, (code, out))

        if os.name != "nt":  # Windows gives a closed pipe another error
            code = "import sys; sys.path.insert(0, sys.argv[1]); import foundry_profile as fp\n" \
                   "sys.exit(fp.guarded('x', lambda: [print('y' * 99) for _ in range(9999)]))"
            p = subprocess.Popen([sys.executable, "-c", code, str(TOOLS)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            p.stdout.close()
            err = p.stderr.read()
            p.stderr.close()
            check("a reader that stops early (`| head`) is no error in a file: nothing is said, exit 1", p.wait(60) == 1 and err == b"", err)

    print(f"damaged lines test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
