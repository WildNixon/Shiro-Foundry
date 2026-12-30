#!/usr/bin/env python3
"""A part of board.py: what the project's own files say, read and compared; no file is written.

The roadmap's requirements, stages, milestones and decisions; the gym's series, preregs and grades; the crew office; the
shared resource's seats and queue; the loops of rounds. From those, what needs attention (attention) and where the state
and the files disagree (consistency). board.py is the command.
"""
import contextlib
import datetime as dt
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import foundry_profile as fp
import office
from board_state import (
    _GOAL, BadInput, BOARD, CHARTS, CONTRACTS, DAMAGE, damage_text, DECISION_STATUSES, default_slots, file_text,
    freeze_facts, freeze_text, git, GOAL, GRADES, GYM, GYM_REL, has_resource, is_record, lane_key, lane_names,
    local_dt, NOT_PASSING, number, OFFICE, P, parse_or_none, PASS_ROW, plain, PREREG, read_shape, REQ_MET, REQ_ROW,
    RES, ROADMAP, ROADMAP_REL, ROOT, said_value, SERIES, STAGE_ROW, STALE_AFTER_H, STATE, STATE_REL, tool_line, TOP,
    TOP_ROLES, unmarked_hold, usage_points, USAGE_STOP)


def lanes_of(f):
    """The lanes a failure entry names: "G18", or several as "G10, G17"."""
    return [x for x in re.split(r"[,\s]+", str(f.get("lane") or "")) if x]


def missing_inputs():
    """One sentence per input the project does not have yet, for Needs attention: the map and the brief are built
    without it, and each line says who writes it."""
    out = []
    if not STATE.is_file():
        out.append(f"no state yet: run founder.py init, or board.py init (it writes {STATE_REL})")
    if not ROADMAP.is_file():
        out.append(f"no roadmap yet: the founder writes {ROADMAP_REL}")
    if not GYM.is_dir():
        out.append(f"no gym yet: the first grader sets up {GYM_REL}/ with the gym skill (lanes, preregs, series); lane checks are skipped")
    return out


open_decisions = office.open_decisions  # the decisions that still wait on the user, as the register keeps them (newest first)


def read_roadmap():
    """The road to the goal from the roadmap: {id: (priority, status)}, the priority being the proposed one where
    the roadmap proposes a change, and the release stages, each with its exit IDs, met count and status."""
    text = roadmap_text()
    if text is None:
        return {}, []
    reqs = {m[1]: (m[3] or m[2], m[4]) for m in REQ_ROW.finditer(text)}
    stages = []
    for sid, title, theme, ids in stage_rows(text, reqs):
        sts = [reqs.get(i, (None, None))[1] for i in ids]
        met = sum(1 for s in sts if s in REQ_MET)
        status = ("done" if ids and met == len(ids) else
                  "partial" if any(s in REQ_MET or s == "Part" for s in sts) else "planned")
        stages.append({"id": sid, "title": title, "theme": theme, "ids": ids, "met": met,
                       "counts": Counter(s or "missing" for s in sts), "status": status})
    return reqs, stages


_FLOW = []  # flow.py once loaded, or None when it could not be; FLOW_ERROR says why
FLOW_ERROR = ""


def flow_tool():
    """flow.py, next to this script, loaded on first use: the board reads a stage's exit cell with flow.py's own
    functions, so the two never disagree about what a stage waits on. None when it cannot be loaded (the map then
    reads numbered stages with full IDs and en-dash runs only, and the check says so)."""
    global FLOW_ERROR
    if not _FLOW:
        try:
            import flow
            _FLOW.append(flow)
        except Exception as e:  # a missing or broken flow.py must not stop the map
            FLOW_ERROR = f"{type(e).__name__}: {e}"
            _FLOW.append(None)
    return _FLOW[0]


MS_PAT = P.get("roadmap.milestone_id") or r"M\d+"
DEC_PAT = P.get("roadmap.decision_id") or r"D\d+"
STARTER_MARK = "<!-- STARTER"  # the first line of the roadmap founder.py init writes, until the founder writes the real one


def roadmap_text():
    """The roadmap's text, or None when there is none or it cannot be read (consistency says which)."""
    return file_text(ROADMAP)[0]


def road_is_starter(text=None):
    """True while the roadmap is the starter founder.py init wrote (its first line opens with <!-- STARTER): its
    rows are examples of the shape, not the project's milestones and decisions."""
    text = roadmap_text() if text is None else text
    return bool(text) and text.lstrip("﻿").startswith(STARTER_MARK)


def row_cells(line):
    """A table row's cells, split on the pipes that are not escaped (a cell may hold `a \\| b`), each stripped and
    with the escape taken off."""
    parts = re.split(r"(?<!\\)\|", line.strip())
    return [c.strip().replace("\\|", "|") for c in parts[1:-1]]


def table_rows(text, pat, cells):
    """(id, cells) of every line that opens like a row of the table whose ids match `pat` (`| D2 | ...`) and has at
    least `cells` cells, and the ids of the lines that open so and have fewer."""
    good, short = [], []
    for m in re.finditer(r"^\| (" + pat + r") \|[^\n]*$", text, re.M):
        row = row_cells(m[0])
        (good if len(row) >= cells else short).append((m[1], row))
    return good, [i for i, _ in short]


def decision_state(stands):
    """A decisions row's Where it stands as the register's word, by flow.py's rule: answered on **Decided, part on
    **Half or a Decided that is Still open, else open."""
    s = stands.strip()
    if s.startswith("**Half") or (s.startswith("**Decided") and "Still open" in s):
        return "part"
    return "answered" if s.startswith("**Decided") else "open"


def road_plan(text=None):
    """What the roadmap's tables name beside the requirements: ({milestone id: {"title", "lane"}} in the tables'
    order, {decision id: {"what", "stands", "need", "state"}}), the state "answered" where the roadmap's Where it
    stands says Decided, else "open" ("part" for half decided). Read by flow.py's own reader (flow.parse_roadmap), so
    the map, the register and the road graph mean the same rows; by this script's own rows (the profile's
    roadmap.milestone_id and roadmap.decision_id, cells split on unescaped pipes) when flow.py cannot be loaded.
    ({}, {}) with no roadmap. The edits read it with no text given, and are refused (BadInput) while the roadmap is
    there and cannot be read: a decision's next id, or a prune, would be worked out from half the facts."""
    if text is None:
        text, why = file_text(ROADMAP)
        if why:
            raise BadInput(f"{ROADMAP.as_posix()} {why}")
    if text is None:
        return {}, {}
    fl = flow_tool()
    if fl is not None:
        try:
            _, _, ms, lanes, decs, _ = fl.parse_roadmap(text)
            return ({k: {"title": str(v.get("theme") or ""), "lane": str(lanes.get(k) or "")} for k, v in ms.items()},
                    {k: {"what": d["what"], "stands": d["stands"], "need": d["need"],
                         "state": {"decided": "answered", "part": "part"}.get(d["state"], "open")} for k, d in decs.items()})
        except Exception:
            pass
    ms, decs = {}, {}
    for i, row in table_rows(text, MS_PAT, 4)[0]:
        ms.setdefault(i, {"title": row[1], "lane": ""})  # of two rows with one id the first is read, as flow.py does
    for i, row in table_rows(text, DEC_PAT, 5)[0]:
        decs.setdefault(i, {"what": row[1], "stands": row[2].replace("**", ""), "need": row[4], "state": decision_state(row[2])})
    return ms, decs


def road_shape_warnings(text=None):
    """What is wrong with the roadmap's own milestone and decision rows, as the check's sentences: a line that opens
    like a decisions row and was not read (too few cells, or a pipe inside a cell that the reader took for a cell's
    end), and an id that two rows carry (the first one is read)."""
    text = roadmap_text() if text is None else text
    if text is None:
        return []
    out = []
    dec_rows, dec_short = table_rows(text, DEC_PAT, 5)
    ms_rows, _ = table_rows(text, MS_PAT, 4)
    read = road_plan(text)[1]
    lost = list(dict.fromkeys([i for i, _ in dec_rows if i not in read] + dec_short))
    if lost:
        out.append(f"{ROADMAP_REL}: the decisions row(s) {', '.join(lost)} open like a row and were not read (a missing "
                   "cell, or a pipe inside a cell: write it another way); the tools do not know these decisions.")
    for what, rows in (("milestone", ms_rows), ("decision", dec_rows)):
        ids = [i for i, _ in rows]
        twice = [i for i in dict.fromkeys(ids) if ids.count(i) > 1]
        if twice:
            out.append(f"{ROADMAP_REL} has more than one {what} row for {', '.join(twice)}: the first one is read; "
                       "give each its own id.")
    return out


def next_decision_id(ids):
    """The id `decide ask` files next, or None when it cannot tell: the prefix of the id with the highest number
    among `ids` (the register's and the roadmap's), and that number plus one, as wide as it was written (D007 ->
    D008). Only ids the profile's roadmap.decision_id matches lend their prefix; with none of those, the prefix is
    the pattern's own when it is a plain prefix and \\d+ (an older register's D-numbers are still counted past).
    None when that gives no id the pattern matches: `decide ask` then needs --id."""
    parts = [m for m in (re.fullmatch(r"(.*?)(\d+)", str(i or "")) for i in ids) if m]
    top = max((int(m[2]) for m in parts), default=0)
    own = [m for m in parts if dec_id_ok(m[0])]
    if own:
        best = max(own, key=lambda m: int(m[2]))
        made = best[1] + str(top + 1).zfill(len(best[2]) if best[2].startswith("0") else 0)
    else:
        lit = re.fullmatch(r"([A-Za-z_-]+)\\d(?:\+|\{\d+(?:,\d*)?\})?", DEC_PAT)
        if lit is None:
            return None
        made = lit[1] + str(top + 1)
    return made if dec_id_ok(made) and made not in ids else None


def dec_id_ok(text):
    """True when a text is a decision id by the profile's roadmap.decision_id."""
    try:
        return bool(re.fullmatch(DEC_PAT, str(text)))
    except re.error:
        return False


def milestone_touched(state, m):
    """Why a milestone is not the roadmap's alone to rewrite or drop, or "": anything but planned, a note, a
    forced record, a checkpoint, the shift or a queued shift that carries it, a log entry that names it."""
    mid = str(m.get("id"))
    found = []
    read_shape([m], _GOAL, "milestones", found)
    if any("." in p for p, _ in found):  # a key of the wrong kind; one that is only missing is no work of anyone's
        return "part of it cannot be read"
    if m.get("status", "planned") != "planned":
        return f"it is {m.get('status')}"
    if str(m.get("note") or "").strip():
        return "it has a note"
    if m.get("forced"):
        return "it has a forced record"
    if any(isinstance(cp, dict) and cp.get("milestone") == mid for cp in state.get("checkpoints") or []):
        return "it has a checkpoint"
    shifts = [state.get("shift")] + list(state.get("queue") or [])
    if any(isinstance(s, dict) and s.get("milestone") == mid for s in shifts):
        return "a shift carries it"
    word = re.compile(r"(?<![\w-])" + re.escape(mid) + r"(?![\w-])")
    for e in state.get("log") or []:
        if isinstance(e, dict) and word.search(json.dumps([e.get(k) for k in ("title", "done", "not_done", "verdicts", "next")],
                                                          ensure_ascii=False)):
            return "the log names it"
    return ""


def seed_milestones(state, road_ms=None):
    """Adds to state.milestones every milestone the roadmap's tables name and the state lacks: status planned, the
    title from the roadmap, the lane when the roadmap names one. An existing milestone is never changed or removed.
    The ids added, in the roadmap's order ([] when state.milestones is not a list)."""
    road_ms = road_plan()[0] if road_ms is None else road_ms
    ms = state.setdefault("milestones", [])
    if not isinstance(ms, list):
        return []
    have = {m.get("id") for m in ms if isinstance(m, dict)}
    added = [k for k in road_ms if k not in have]
    ms.extend({"id": k, "title": road_ms[k]["title"], "status": "planned", "lane": road_ms[k]["lane"], "note": ""}
              for k in added)
    return added


def refresh_milestones(state, road_ms):
    """Rewrites the title and the lane of each milestone the roadmap names differently, when the milestone is
    still the roadmap's alone (milestone_touched says ""): one line per change."""
    said = []
    for m in state.get("milestones") or []:
        r = road_ms.get(str(m.get("id"))) if isinstance(m, dict) else None
        if r is None or milestone_touched(state, m):
            continue
        for k in ("title", "lane"):
            if str(m.get(k) or "") != r[k]:
                said.append(f"{m['id']} {k}: {str(m.get(k) or '')[:50]!r} -> {r[k][:50]!r}")
                m[k] = r[k]
    return said


def prune_milestones(state, road_ms):
    """Removes the milestones the roadmap no longer names that are still the roadmap's alone: (the ids removed, a
    line for each one kept and why)."""
    gone, kept, left = [], [], []
    for m in state.get("milestones") or []:
        why = "" if not isinstance(m, dict) or str(m.get("id")) in road_ms else (milestone_touched(state, m) or None)
        if why is None:
            gone.append(str(m.get("id")))
            continue
        if why:
            kept.append(f"{m.get('id')} ({why})")
        left.append(m)
    state["milestones"][:] = left
    return gone, kept


def adopted_decision(did, d, now, by="", needed_before=""):
    """The register entry for a decision the roadmap already names: its question is the roadmap's row, and it is
    answered (the roadmap's Where it stands as the answer) when the roadmap says Decided, else open."""
    stamp = now.isoformat(timespec="minutes")
    done = d["state"] == "answered"
    need = needed_before or ("" if d["need"].strip() in ("", "—", "-", "–") else d["need"].strip())
    return {"id": did, "asked": stamp, "by": by or "roadmap", "question": d["what"], "options": [], "recommend": "",
            "needed_before": need, "status": "answered" if done else "open", "answer": d["stands"] if done else "",
            "answered": stamp if done else "", "brief": "", "from": "roadmap"}


def road_warnings(state):
    """What the roadmap's tables name and the state lacks, as the check's sentences: milestones (the road graph's
    selftest fails on them once the state has any), open decisions the register lacks, and decisions the two call
    answered and open. [] with no state file yet (init seeds both), and [] while the roadmap is still the starter:
    its rows are examples, and a fresh project checks clean."""
    text = roadmap_text()
    if not STATE.exists() or text is None or road_is_starter(text):
        return []
    road_ms, road_decs = road_plan(text)
    out = []
    have = {m.get("id") for m in state.get("milestones") or [] if isinstance(m, dict)}
    lack = [k for k in road_ms if k not in have]
    if lack:
        out.append(f"{ROADMAP_REL}'s milestone tables name {', '.join(lack)}, which the state's milestones lack: run "
                   f"{BOARD} milestone sync.")
    reg = {d.get("id"): d for d in state.get("decisions") or [] if isinstance(d, dict)}
    lack = [k for k, d in road_decs.items() if d["state"] != "answered" and k not in reg]
    if lack:
        out.append(f"{ROADMAP_REL} names the open decision(s) {', '.join(lack)}, which the register lacks: run "
                   + ", ".join(f"{BOARD} decide adopt {k}" for k in lack) + ".")
    odd = [f"{k} ({ROADMAP_REL}: {'decided' if d['state'] == 'answered' else 'open'}; the register: {reg[k].get('status', 'open')})"
           for k, d in road_decs.items() if k in reg and d["state"] != "part"
           and reg[k].get("status", "open") in ("open", "answered") and reg[k].get("status", "open") != d["state"]]
    if odd:
        out.append("The register and the roadmap disagree on whether a decision is answered: " + "; ".join(odd)
                   + ". Record the answer (decide answer) or correct the roadmap's row.")
    # the flow reads what a decision gates from the roadmap's row: without one, what it holds up shows as ready. A
    # hook, a key or the usage stop (`exception`) that is needed before nothing gates no work on the road
    lack = [k for k, d in reg.items() if k not in road_decs and d.get("status", "open") == "open"
            and not (d.get("exception") and not d.get("needed_before"))]
    if lack:
        out.append(f"The register's open decision(s) {', '.join(map(str, lack))} have no row in {ROADMAP_REL}'s decisions table, so "
                   "the flow does not see what they gate: the founder adds the row, then the node and the link "
                   "(flow.py graph node add, graph link).")
    back = [k for k, d in road_decs.items() if d["state"] == "answered" and (reg.get(k) or {}).get("taken_back")
            and "taken back" not in d["stands"].casefold()]
    if back:
        out.append(f"The user took back the answer of {', '.join(back)}, and {ROADMAP_REL} still says decided: the founder "
                   "says so in the row (**Decided:** taken back <date>, asked again as D<n>).")
    return out


def stage_rows(text, reqs):
    """The roadmap's stage rows as (id, title, theme, exit IDs), in the order the road runs: the numbered stages,
    then the profile's late stages, the goal last. The exit cell is read by flow.py (flow.exit_ids): full IDs, runs
    ("APP-01–03"), short lists ("APP-01, 03, 04"), remarks in parentheses left out, "every P0" and "All P0 except
    ..." for the first tier. An ID the cell names that has no requirement row is kept at the end of the list, so the
    stage counts it as missing and the check names it."""
    fl = flow_tool()
    if fl is None:
        rows = []
        for m in STAGE_ROW.finditer(text):
            ids = []
            for prefix, a, b in re.findall(r"([A-Z0-9]+)-(\d+)(?:–(\d+))?", re.sub(r"\([^)]*\)", "", m[4])):
                ids += [f"{prefix}-{n:0{len(a)}d}" for n in range(int(a), int(b or a) + 1)]
            rows.append((m[1], m[2].strip(), m[3].strip(), ids))
        return rows
    freqs = {i: {"p": p} for i, (p, _) in reqs.items()}
    every = re.compile(r"\b(all|every) " + re.escape(fl.TOP) + r"(?!\w)", re.I)
    seen = {}
    for m in fl.NAMED_ROW.finditer(text):
        name = m["name"].strip()
        sid = (name.split() or [""])[0]
        if not fl.is_stage(sid):
            continue
        ids = fl.exit_ids(m["exit"], freqs)
        named = [i for clause in m["exit"].split(";") if not every.search(clause) for i in fl.ids_in(clause)]
        seen[sid] = (sid, name[len(sid):].strip(" →"), m["theme"].strip(),
                     ids + [i for i in dict.fromkeys(named) if i not in reqs])
    return [seen[s] for s in fl.stage_order(seen)]


def pass_lanes(lanes):
    """The roadmap's PASS rows joined to their lanes' newest counted verdicts (a PASS typed in the roadmap is not a
    lane passing now). A row's lanes are the known lane names (the series, state.lanes) in its Where and note cells. Returns
    (stale, unnamed): stale rows name a lane whose newest run is not PASS, as {"id", "p", "lanes", "stale": [{"lane",
    "verdict", "run_id"}]}; unnamed rows name no known lane, as {"id", "p"}."""
    text = roadmap_text()
    if text is None:
        return [], []
    stale, unnamed = [], []
    for m in PASS_ROW.finditer(text):
        rid, p = m[1], m[3] or m[2]
        named = []
        for x in lane_names(m[4] + " " + m[5]):
            if x in lanes and x not in named:
                named.append(x)
        if not named:
            unnamed.append({"id": rid, "p": p})
            continue
        bad = [{"lane": x, "verdict": lanes[x]["verdict"] or "no run", "run_id": lanes[x]["run_id"]}
               for x in named if lanes[x]["verdict"] != "PASS"]
        if bad:
            stale.append({"id": rid, "p": p, "lanes": named, "stale": bad})
    return stale, unnamed


RUN_ID = re.compile(r"\b(20\d{6}-\d{6}(?:-[0-9a-f]{4})?)\b")


def read_series(f):
    """One series file as (its points, its grader, what is wrong with it or ""). A point the map cannot read keeps its
    place with no verdict, so a damaged newest run never lets an older PASS stand for the lane."""
    text, why = file_text(f)
    if text is None:
        return [], "", why or "could not be read"
    try:
        d = json.loads(text)
    except (ValueError, RecursionError) as e:
        return [], "", f"is not JSON ({e})"
    if not isinstance(d, dict) or not isinstance(d.get("points", []), list):
        return [], "", f"has no list of points ({said_value(d.get('points') if isinstance(d, dict) else d)})"
    pts, odd = [], []
    for i, p in enumerate(d.get("points", [])):
        q = dict(p) if isinstance(p, dict) else {}
        wrong = [] if isinstance(p, dict) else ["not an object"]
        for k in ("verdict", "run_id"):
            if q.get(k) is not None and not isinstance(q[k], str):
                wrong.append(f"{k} {said_value(q.pop(k))}")
        if q.get("ts") is not None:
            try:
                local_dt(q["ts"] if number(q["ts"]) is not None else None)
            except (TypeError, ValueError, OverflowError, OSError):
                wrong.append(f"ts {said_value(q.pop('ts'))}")
        if wrong:
            odd.append(f"point {i + 1}: {', '.join(wrong)}")
        pts.append(q)
    meta = d.get("meta") if isinstance(d.get("meta"), dict) else {}
    return pts, plain(meta.get("grader") or ""), (
        f"has {len(odd)} point(s) the map cannot read whole ({'; '.join(odd[:3])}{'; …' if len(odd) > 3 else ''})" if odd else "")


def series_runs():
    """{lane: [(run id, verdict), oldest first]} from the gym's series."""
    out = {}
    for f in sorted(SERIES.glob("*.json")):
        pts, _, why = read_series(f)
        if pts or not why:
            out[f.stem] = [(p["run_id"], p.get("verdict")) for p in pts if p.get("run_id")]
    return out


# a VOID or STARVED run decided nothing, so it never supersedes the decided run a roadmap row quotes
UNDECIDED = ("VOID", "STARVED")


def roadmap_stale_runs(text, runs):
    """Rows of the roadmap that quote a lane's old counted run and not its newest decided one (a stage row that
    still says FAIL after the lane's counted PASS). `runs` is series_runs(): per lane, (run id, verdict) pairs oldest
    first (a bare id counts as decided). A table row is stale for lane L when it names L, quotes at least one run id
    of L's series (a quoted id matches a series id it is a prefix of), and does not name L's newest decided point
    (a VOID or STARVED point after it changes nothing). The newest counts as named when the row quotes it
    in full or by prefix, or by its four-hex suffix alone as a word ("fixed: G8 PASS 0854"); "run X,
    latest Y" is not stale. Returns [{"row", "lane", "quoted", "newest"}]."""
    stale = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        quoted = RUN_ID.findall(line)
        if not quoted:
            continue
        row = re.sub(r"[*]", "", line.strip("|").split("|")[0].strip())
        named = set(lane_names(line))
        for lane in sorted(named & set(runs)):
            pts = [p if isinstance(p, (tuple, list)) else (p, None) for p in runs[lane]]
            ids = [r for r, _ in pts]
            decided = [r for r, v in pts if v not in UNDECIDED]
            if not decided:
                continue
            newest = decided[-1]
            mine = [q for q in quoted if any(r.startswith(q) for r in ids)]
            if not mine or any(newest.startswith(q) for q in mine):
                continue
            suffix = re.search(r"-([0-9a-f]{4})$", newest)
            if suffix and re.search(rf"(?<![0-9a-f-]){suffix[1]}(?![0-9a-f])", line):
                continue
            stale.append({"row": row, "lane": lane, "quoted": mine, "newest": newest})
    return stale


def roadmap_runs_warning(text, runs):
    """consistency()'s roadmap step: one warning sentence for the rows that quote an old run, or None."""
    old_runs = roadmap_stale_runs(text, runs)
    if not old_runs:
        return None
    shown = "; ".join(f"{s['row']} quotes {s['lane']} {s['quoted'][-1]}, newest decided {s['newest']}" for s in old_runs[:4])
    return (f"{len(old_runs)} row(s) of {ROADMAP_REL} quote a lane's older counted run and not its newest decided one "
            f"({shown}{'; …' if len(old_runs) > 4 else ''}). Update each row's verdict and run id, quoting the newest "
            "run id in full (a VOID or STARVED run never replaces a decided one).")


def stale_text(row):
    """'APP-03 is marked PASS on G2, whose latest run 20300110-113607-0121 is VOID'."""
    on = ", ".join(row["lanes"])
    if len(row["lanes"]) == 1 and row["stale"][0]["run_id"]:
        s = row["stale"][0]
        return f"{row['id']} is marked PASS on {on}, whose latest run {s['run_id']} is {s['verdict']}"
    why = "; ".join(f"{s['lane']}'s latest run {s['run_id']} is {s['verdict']}" if s["run_id"] else f"{s['lane']} has no run"
                    for s in row["stale"])
    return f"{row['id']} is marked PASS on {on}: {why}"


def read_lanes(state):
    """One record per lane, from the gym's series plus the files that exist for lanes with no run yet. A project
    with no gym folder has only the lanes its state names. Each record is built on its own: a gym file that cannot be
    read costs that lane what the file would say, `problems` keeps why for the check, and the other lanes stand."""
    lanes = {}
    for f in sorted(SERIES.glob("*.json")):
        pts, grader, why = read_series(f)
        rec = lanes[f.stem] = blank_lane(f.stem)
        if why:
            rec["problems"].append(f"{GYM_REL}/series/{f.name} {why}")
        try:
            last = pts[-1] if pts else {}
            first_pass = next((p for p in pts if p.get("verdict") == "PASS" and p.get("ts")), None)
            rec.update({
                "grader": grader,
                "runs": len(pts),
                "counts": Counter(p.get("verdict") for p in pts),
                "verdict": last.get("verdict"),
                "prev": pts[-2].get("verdict") if len(pts) > 1 else None,
                "n": last.get("n"),
                "run_id": last.get("run_id"),
                "when": local_dt(last["ts"]) if last.get("ts") else None,
                "first_pass": first_pass["ts"] if first_pass else None,
                "history": [(p.get("verdict"), p.get("run_id"), p.get("n"), p.get("ts")) for p in pts[-12:]],
            })
        except Exception as e:  # one lane's file never takes the others' records with it
            rec["problems"].append(f"{GYM_REL}/series/{f.name} could not be read ({type(e).__name__}: {e})")
    named = state.get("lanes") if isinstance(state.get("lanes"), dict) else {}
    for name in named:
        lanes.setdefault(name, blank_lane(name))
    for name, rec in lanes.items():
        rec["checkpoint"] = named.get(name, "")
        try:
            base = re.sub(r"[a-z]+$", "", name)
            rec["prereg"] = next((p for p in (PREREG / f"{name}.json", PREREG / f"{base}.json") if p.exists()), None)
            contract = CONTRACTS / f"{name}-artifacts.md"
            if contract.exists():
                rec["contract"] = contract
                text, why = file_text(contract)
                if why or not (text or "").strip():
                    rec["problems"].append(f"{GYM_REL}/contracts/{contract.name} {why or 'is empty'}")
                rec["draft"] = "DRAFT" in ((text or "").splitlines() or [""])[0]
            chart = CHARTS / f"{name}.html"
            rec["chart"] = chart if chart.exists() else None
            if rec["run_id"]:
                hits = sorted(GRADES.glob(f"*{rec['run_id']}.md"))
                hits = [h for h in hits if len(hits) == 1 or f"-{name}-" in h.name]
                rec["grade"] = hits[0] if hits else None
        except Exception as e:
            rec["problems"].append(f"{name}'s gym files could not be read ({type(e).__name__}: {e})")
    return dict(sorted(lanes.items(), key=lambda kv: lane_key(kv[0])))


def blank_lane(name):
    """The record of a lane with no run and no file."""
    return {"lane": name, "grader": "", "runs": 0, "counts": Counter(), "verdict": None, "prev": None, "n": None,
            "run_id": None, "when": None, "first_pass": None, "history": [], "checkpoint": "", "prereg": None,
            "contract": None, "draft": False, "chart": None, "grade": None, "problems": []}


def read_crew(state, now):
    """The crew office (office.py's folder in the main checkout) at build time; empty until a badge is issued."""
    ts = now.timestamp()
    crew = {"dir": "", "manager": None, "badges": [], "reports": [], "events": [], "error": "",
            "slot": office.slot_at((state.get("rota") or {}).get("slots"), ts)}
    try:
        d = office.office_dir()
        if (d / "roster.json").exists():
            crew.update(office.crew(d, ts))
            crew["events"] = [e for e in office.read_events(d) if e["at"] <= ts]
        crew["dir"] = d.as_posix()
    except Exception as e:  # the map still builds when the office cannot be read, whatever is wrong with its files
        crew["error"] = f"{type(e).__name__}: {e}"
    for b in crew["badges"]:
        try:
            p = Path(b["plate"])
            b["svg"] = p.read_text(encoding="utf-8") if p.exists() else ""
        except Exception:
            b["svg"] = ""
    return crew


def default_seat():
    """The seat whose files carry no suffix (rq.lock, rq.last): the first one the profile names."""
    return str((P.get("resource.seats") or ["main"])[0])


def read_resource(crew, now):
    """The shared resource's seats from the crew office's queue files (rq.seats, rq.lock[.<seat>]/hold.json,
    rq.queue.json, rq.last[.<seat>]): who holds each seat, since when and for how long, and who waits.
    Local files only; nothing is asked of the resource. Empty when the project has no shared resource or the office
    has no queue. The files are read by rq.py's rules (its seats, holder and live waiters), so the map and the queue
    agree, and no file, however mangled, stops the build."""
    d = Path(crew["dir"]) if crew.get("dir") else None
    res = {"seats": [], "queue": []}
    if not has_resource() or not d or not d.exists():
        return res
    try:
        # rq.py's seats: one seat per line, blanks and `#` lines skipped; a missing or empty file means the profile's
        names = [l.strip() for l in (d / "rq.seats").read_bytes().decode("utf-8", "replace").splitlines()
                 if l.strip() and not l.startswith("#")]
    except Exception:
        names = None
    if names is None and not any((d / f).exists() for f in ("rq.last", "rq.lock", "rq.queue.json")):
        return res  # an office with no queue at all
    names = names or [str(s) for s in (P.get("resource.seats") or ["main"])]
    ts = now.timestamp()
    for seat in names:
        suffix = "" if seat == default_seat() else "." + seat
        rec = {"seat": seat, "hold": None, "last": ""}
        with contextlib.suppress(Exception):
            rec["hold"] = read_hold(d / ("rq.lock" + suffix), ts)
        with contextlib.suppress(Exception):
            rec["last"] = ((d / ("rq.last" + suffix)).read_bytes().decode("utf-8", "replace").strip().splitlines() or [""])[0]
        res["seats"].append(rec)
    try:
        q = json.loads((d / "rq.queue.json").read_bytes().decode("utf-8", "replace"))
        res["queue"] = live_waiters(q if isinstance(q, list) else [], ts)
    except Exception:
        pass
    return res


def read_hold(lk, ts):
    """rq.py's holder: a seat is held while its lock dir exists. hold.json says by whom, since when and for how long;
    without it (an old-style or half-written hold) the holder file names it, else "unknown", since the dir's mtime."""
    if not lk.is_dir():
        return None
    h = {}
    try:
        j = json.loads((lk / "hold.json").read_bytes().decode("utf-8", "replace"))
        h = j if isinstance(j, dict) else {}
    except Exception:
        pass
    who = h.get("id")
    if not isinstance(who, str) or not who.strip():
        try:
            who = (lk / "holder").read_bytes().decode("utf-8", "replace").strip() or "unknown"
        except Exception:
            who = "unknown"
    since = number(h.get("since"))
    if since is None:
        since = lk.stat().st_mtime
    mx = number(h.get("max"))
    mx = int(mx) if mx and mx > 0 else office.RQ_MAX_S  # the limit of a hold that names none
    return {"id": who, "job": str(h.get("job") or ""), "since": since, "max": mx, "all": bool(h.get("all")),
            "overdue": ts - since > mx}


def live_waiters(q, ts):
    """rq.py's live waiters, by its own rule (rq.live): those still polling, in queue order (prio, then first come), a
    long wait ranking at prio 2. Entries without numeric at, beat and prio are not waiters rq.py could have written;
    they are left out."""
    import rq  # here only: most commands read no queue
    return rq.live([dict(e, id=str(e.get("id", "?")), job=str(e.get("job") or "")) for e in q
                    if isinstance(e, dict) and not any(number(e.get(k)) is None for k in ("at", "beat", "prio"))], ts)


def recent_runs(lanes, now, hours=24):
    """Lanes whose latest graded run is younger than `hours`, oldest first: a sweep reads as one row per lane."""
    cut = now - dt.timedelta(hours=hours)
    return sorted((l for l in lanes.values() if l["when"] and l["when"] >= cut), key=lambda l: l["when"])


def failure_for(state, rec):
    """The failures entry that covers a lane's latest run, or None: one naming the run id, else one naming the lane
    with no run id that is still open, planned or dropped. A fixed entry with no run id was about an earlier run,
    so it does not cover a new failing one. An entry naming several lanes ("G10, G17") covers each of them."""
    mine = [f for f in state.get("failures", []) if rec["lane"] in lanes_of(f)]
    exact = [f for f in mine if rec["run_id"] and f.get("run_id") == rec["run_id"]]
    loose = [f for f in mine if not f.get("run_id") and f.get("status", "open") != "fixed"]
    return (exact or loose or [None])[-1]


def attention(state, lanes, crew, res, now):
    """What the manager acts on next, most pressing first, as (css class, group, sentence, anchor). The warnings
    box says where the map disagrees with the tree; this list says what the project itself is waiting for."""
    out = []
    for line in missing_inputs():
        out.append(("s-next", "setup", line, "keeping"))
    fz = freeze_facts(now.timestamp())
    if fz["on"]:
        out.append(("s-bad" if fz["stale"] else "s-warn", "freeze", freeze_text(fz) + ": change nothing in the main "
                    "checkout until it ends" + (f" (if no counted run is going, end it: {OFFICE} freeze off --by \"<your line>\")"
                                                if fz["stale"] else ""), "keeping"))
    from board_edits import held_settled  # here only: board_edits is built on this file
    held = held_settled(state)
    for d in open_decisions(state):
        if d.get("id") in held:  # the user has spoken: open still, for whatever it gates, but not to be asked again
            out.append(("s-plan", "held", f"{d.get('id')} {held[d.get('id')]}, held until the freeze ends (board.py pending): "
                        f"{d.get('question', '')}", "decisions"))
            continue
        before = f" (needed before {d['needed_before']})" if d.get("needed_before") else ""
        out.append(("s-next", "the user", f"{d.get('id', '?')} waits on the user{before}: {d.get('question', '')}",
                    "decisions"))
    for b in state.get("blockers", []):
        if waits_on_user(b):
            out.append(("s-next", "the user", b.get("what", ""), "blockers"))
    week_ago, old = now - dt.timedelta(days=7), []
    for l in lanes.values():
        if l["verdict"] not in NOT_PASSING:
            continue
        f = failure_for(state, l)
        if f and f.get("status") == "dropped":
            continue  # decided not to pursue
        filed = f"{f['id']} {f.get('status', 'open')}" if f else "no failure entry"
        if f and l["when"] and l["when"] < week_ago:
            old.append(f"{l['lane']} {l['verdict']} ({filed})")  # long known: one line for all of them, below
            continue
        was = f" (was {l['prev']})" if l["prev"] and l["prev"] != l["verdict"] else ""
        owner = f", owner {(f.get('owner') or 'none')[:60]}" if f else ""
        out.append(("s-bad" if not f or f.get("status", "open") == "open" else "s-warn", "lane",
                    f"{l['lane']} {l['verdict']}{was}, run {l['run_id']}: {filed}{owner}", "runs"))
    if old:
        out.append(("s-plan", "lane", f"{len(old)} lane(s) not passing for over a week: " + ", ".join(old), "lanes"))
    unplanned = [f for f in state.get("failures", []) if f.get("status", "open") == "open" and not f.get("plan")]
    if unplanned:
        out.append(("s-warn", "failures", f"{len(unplanned)} open failure(s) have no plan yet: "
                    + ", ".join(f.get("id", "?") for f in unplanned[:12]) + (" …" if len(unplanned) > 12 else ""), "failures"))
    for b in crew["badges"]:
        if b["role"] in TOP_ROLES:
            continue
        if b["status"] in ("STALE", "OVERDUE"):
            out.append(("s-bad" if b["status"] == "OVERDUE" else "s-warn", "crew",
                        f"{b['id']} {b['name']} is {b.get('status_text') or b['status']}; chase it or clock it out", "crew"))
        elif (b["status"] == "HIRED" and b.get("kind") == "SESSION" and not b.get("session")
              and now.timestamp() - b["issued"] > 900):
            # a session badge nobody assigned a session to counts toward crew_max and never clocks in
            out.append(("s-bad", "crew", f"{b['id']} hired at {local_dt(b['issued']):%H:%M}, no session: assign a bench "
                        "or clock it out", "crew"))
        elif b["status"] == "HIRED" and now.timestamp() - b["issued"] > 900:
            out.append(("s-next", "crew", f"{b['id']} {b['name']} was hired at {local_dt(b['issued']):%H:%M} and has not "
                        "clocked in; start its session or clock it out", "crew"))
    for rec in res["seats"]:
        h = rec["hold"]
        if h and h["overdue"]:
            out.append(("s-bad", "resource", f"seat {rec['seat']} is held by {h['id']} past its {h['max'] // 60} min "
                        f"(since {local_dt(h['since']):%H:%M})", "resource"))
    u = (state.get("usage") or {})
    pts, _ = usage_points(u)
    stop = usage_stop(u)
    if pts and stop is not None and pts[-1][1] >= stop:
        out.append(("s-bad", "usage", f"weekly usage {pts[-1][1]:g}% is at or past the stop at {stop:g}%; "
                    "ask the user before new work", "usage"))
    return out


def usage_stop(usage):
    """The usage stop in force: the one the state records, else the profile's limits.usage_stop."""
    stop = number((usage or {}).get("stop"))
    return stop if stop is not None else number(USAGE_STOP)


def waits_on_user(b):
    """A blocker the user must clear: its owner names the user as a word ("the user", "User"; not "app-user builder"),
    or it has no owner and its text says it waits on the user."""
    word = re.compile(r"(?<![\w-])user(?![\w-])", re.I)
    owner = b.get("owner")
    if owner:
        return bool(word.search(str(owner)))
    return bool(re.search(r"(?<![\w-])the user(?![\w-])", str(b.get("what") or ""), re.I))


def crew_intervals(crew, now):
    """(badge id, start, end) of every stretch an employee was on the clock, from the in and out punches."""
    roles = {b["id"]: b["role"] for b in crew["badges"]}
    open_, out = {}, []
    for e in crew["events"]:
        if roles.get(e["id"], "MANAGER") in TOP_ROLES:
            continue
        if e["ev"] == "in":
            open_[e["id"]] = e["at"]
        elif e["ev"] == "out" and e["id"] in open_:
            out.append((e["id"], open_.pop(e["id"]), e["at"]))
    return out + [(i, a, now.timestamp()) for i, a in open_.items()]


def untriaged(state, crew):
    """Failure reports from the crew (office.py fail, R<seq>) that no state.failures entry names in its "from"
    (one report id, or a list of them when one failure files several reports)."""
    filed = set()
    for f in state.get("failures", []):
        fr = f.get("from")
        filed.update(fr if isinstance(fr, list) else [fr] if fr else [])
    return [r for r in crew["reports"] if f"R{r['seq']}" not in filed]


ENDS_NEXT_DAY_MAX_S = 4 * 3600  # a next-morning `ends` reads up to this far past the slot's end


def read_ends(sid, s0, s1, text):
    """A rota `ends` ("HH:MM", local, 00:00-23:59) for the slot `sid` that ran s0..s1, as (epoch seconds,
    None), or (None, why it is refused), or (None, None) when there is none. The end is the HH:MM on the slot's start
    date when that is after the start. An HH:MM at or before the start reads as the next day only for a slot that
    crosses midnight (a night slot's "07:30"), and only up to the slot's length or ENDS_NEXT_DAY_MAX_S past its end,
    whichever is less; any other end before the start is a typo, refused, and the check warns. So is an
    `ends` that is not a time ("24:00", "7:3", "07:30pm"). The time is built on the calendar date and then
    made local, so a next-morning end keeps its wall-clock time across a DST change."""
    raw = str(text or "").strip()
    if not raw:
        return None, None
    m = re.match(r"^([01]?\d|2[0-3]):([0-5]\d)$", raw)
    if not m:
        return None, (f"`ends` {text!r} for the {sid} slot of {local_dt(s0):%Y-%m-%d} is not a time HH:MM "
                      "(00:00-23:59); it is ignored.")
    start = local_dt(s0)
    hm = dt.time(int(m.group(1)), int(m.group(2)))
    t = dt.datetime.combine(start.date(), hm).astimezone()
    if t.timestamp() > s0:
        return t.timestamp(), None
    crosses = local_dt(s1).date() > start.date()
    t = dt.datetime.combine(start.date() + dt.timedelta(days=1), hm).astimezone()
    late = min(s1 - s0, ENDS_NEXT_DAY_MAX_S)
    if crosses and t.timestamp() - s1 <= late:
        return t.timestamp(), None
    why = (f"`ends` {text} for the {sid} slot of {start:%Y-%m-%d} is at or before the slot's start ({start:%H:%M}), "
           + (f"and more than {late // 3600:g} h past the slot's end ({local_dt(s1):%H:%M}); " if crosses
              else "and the slot does not cross midnight; ")
           + "it is ignored. Write an end after the slot's start"
           + (f" (or the next morning, until {local_dt(s1 + late):%H:%M}, for this slot)." if crosses else "."))
    return None, why


def user_end_why(state, b):
    """The end the user set for a manager's slot, as (epoch seconds, None), (None, why it is refused) or
    (None, None). It is `ends` in the rota.days entry of the badge's own slot as it clocked in, keyed (like every
    rota entry) by the date the slot started, so a night manager who clocks in after midnight reads the night that
    began the evening before, and a manager appointed and clocked in just before its slot starts reads
    that slot (office.badge_slot). read_ends says how an end before the start reads."""
    try:
        slots = (state.get("rota") or {}).get("slots")
        own = office.badge_slot(slots, b)
        if own is None:
            return None, None  # the badge's slot is not the one it clocked in during, nor the next: no entry to read
        sid, s0, s1 = own
        day = f"{local_dt(s0):%Y-%m-%d}"
        entry = next((e for e in (state.get("rota") or {}).get("days", [])
                      if isinstance(e, dict) and e.get("date") == day), {}).get(sid) or {}
        return read_ends(sid, s0, s1, entry.get("ends") if isinstance(entry, dict) else None)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None, None


def user_end(state, b):
    """The user's end for the manager's slot as epoch seconds, or None (see user_end_why)."""
    return user_end_why(state, b)[0]


def rota_names_manager(state, slot, s0, bid):
    """True when the rota.days entry of the slot now (keyed by the date it started) names `bid` as its manager,
    as the first word of its `manager` text: a manager re-badged before the boundary whose badge reads the slot that
    ended is still this slot's manager when the rota says so."""
    try:
        day = f"{local_dt(s0):%Y-%m-%d}"
        entry = next((e for e in (state.get("rota") or {}).get("days", [])
                      if isinstance(e, dict) and e.get("date") == day), {}).get(slot) or {}
        words = str(entry.get("manager") or "").split()
        return bool(words) and words[0] == bid
    except (AttributeError, TypeError, ValueError):
        return False


def stale_contract_pins(prereg_dir=None, root=None):
    """Lanes whose contract file in this checkout has a sha256 (and git blob) that no pin in the lane's
    prereg names, as warning sentences. A merge that brings a contract amendment leaves the counted lane's pin stale
    until its grader re-pins. A prereg with no contract path, or whose contract is not in this checkout (a lane on an
    unmerged branch), is skipped. A prereg's contract path is relative to the checkout (`root`)."""
    prereg_dir = Path(prereg_dir or PREREG)
    root = Path(root or ROOT)
    out = []
    for p in sorted(prereg_dir.glob("*.json"), key=lambda p: lane_key(p.stem)):
        try:
            text = p.read_text(encoding="utf-8")
            c = json.loads(text).get("contract")
            path = c.get("path") if isinstance(c, dict) else None
            f = root / path if path else None
            if not f or not f.is_file():
                continue
            body = f.read_bytes()
        except (OSError, ValueError, AttributeError, TypeError):
            continue
        sha = hashlib.sha256(body).hexdigest()
        blob = hashlib.sha1(b"blob %d\0" % len(body) + body).hexdigest()
        if sha not in text and blob not in text:
            out.append(f"{p.stem}'s prereg pins no version of {path} as it is in this checkout (sha256 {sha[:12]}); "
                       f"a contract change came in without the grader's re-pin: no counted {p.stem} until it is re-pinned.")
    return out


def ends_typos(state, now):
    """Every rota.days `ends` from the last two days that read_ends refuses, as warning sentences. A days
    entry that is not an object with a YYYY-MM-DD date is skipped with its own warning, never stopping the scan or the
    check."""
    out = []
    rota = state.get("rota") or {}
    slots = rota.get("slots") if isinstance(rota, dict) else None
    days = rota.get("days", []) if isinstance(rota, dict) else []
    for i, e in enumerate(days if isinstance(days, list) else []):
        try:
            if not isinstance(e, dict):
                out.append(f"The rota's days entry {i + 1} is not an object ({str(e)[:40]!r}); it is skipped.")
                continue
            date = dt.date.fromisoformat(str(e.get("date")))
        except ValueError:
            out.append(f"The rota's days entry {i + 1} has a bad date ({str(e.get('date'))[:20]!r}); it is skipped.")
            continue
        for sid, v in e.items():
            if not isinstance(v, dict) or not v.get("ends"):
                continue
            try:
                start = next((x["start"] for x in (slots or default_slots()) if x["id"] == sid), None)
                if not start:
                    continue
                t0 = dt.datetime.fromisoformat(f"{date.isoformat()}T{start}:00").astimezone()
                if (now - t0).total_seconds() > 2 * 86400:
                    continue
                _, s0, s1 = office.slot_at(slots, t0.timestamp())
                _, why = read_ends(sid, s0, s1, v.get("ends"))
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            if why:
                out.append("The rota's " + why)
    return out


def consistency(state, lanes, facts, now, crew):
    """Everything that makes the map untrustworthy, as plain sentences."""
    warn = []
    updated = parse_or_none(state.get("updated")) or now
    age_h = (now - updated).total_seconds() / 3600
    if age_h > STALE_AFTER_H:
        warn.append(f"The state is {age_h / 24:.1f} days old (updated {state['updated']}); update it before trusting Now.")
    found = state.get(DAMAGE) or []
    if found:
        warn.append(f"{len(found)} part(s) of {STATE_REL} cannot be read as they stand: {damage_text(found, 6)}. The map "
                    "reads around them and leaves the file as it is; fix them by hand.")
    for rec in lanes.values():
        for why in rec.get("problems") or []:
            warn.append(f"{why}; {rec['lane']} is drawn without it.")
        if rec["when"] and rec["when"] > updated:
            warn.append(f"{rec['lane']} ran at {rec['when']:%Y-%m-%d %H:%M} ({rec['verdict']}), after the state's last update.")
    for group in ("milestones", "phases"):
        for item in state.get(group, []):
            lane = lanes.get(item.get("lane", ""))
            v = lane["verdict"] if lane else None
            if item.get("status") == "done" and v != "PASS":
                forced = item.get("forced") if isinstance(item.get("forced"), dict) else None
                warn.append(f"{item.get('id')} is marked done but its lane {item.get('lane')} has {v or 'no run'}"
                            + (f" (done on the user's override of {str(forced.get('at', ''))[:10]}: \"{forced.get('words', '')}\")."
                               if forced else "."))
            if item.get("status") != "done" and v == "PASS" and group == "milestones":
                warn.append(f"{item.get('id')} is not marked done but {item['lane']} is PASS; update the status or say why.")
    blocks = state.get("shift", {}).get("blocks", [])
    queue = state.get("queue", [])
    if blocks and all(b.get("status") in ("done", "skipped") for b in blocks):
        if queue:
            warn.append(f"The shift is complete; promote the next queued shift ({BOARD} promote): "
                        f"{queue[0].get('title', '')[:70]}")
        else:
            warn.append("Every block of the shift plan is done or skipped and nothing is queued; write the next shift plan.")
    for b in blocks:
        if b.get("status") == "in-progress":
            warn.append(f"Block {b.get('time')} is marked in progress: it is running now, or the last block did not end with an update.")
    # the queue: what a promote would move into the shift must already have the shift's shape
    for i, q in enumerate(queue, 2):
        if not q.get("id") or not q.get("title") or not q.get("blocks"):
            warn.append(f"Queued shift {i} lacks an id, a title or blocks.")
        if q.get("crew_max") is None:
            warn.append(f"Queued shift {q.get('id', i)} has no crew_max; the manager sets the headcount per shift.")
        for b in q.get("blocks", []):
            if any(b.get(k) is None for k in ("time", "title", "done_when")):
                warn.append(f"Queued shift {q.get('id', i)}: a block lacks time, title or done_when.")
            if b.get("status", "pending") != "pending":
                warn.append(f"Queued shift {q.get('id', i)}: block {b.get('time')} is {b.get('status')}, not pending.")
    ids = [x for x in [state.get("shift", {}).get("id")] + [q.get("id") for q in queue] if x]
    for dup in sorted({x for x in ids if ids.count(x) > 1}):
        warn.append(f"The shift id {dup} is used more than once.")
    m = re.search(r"\b[0-9a-f]{7,}\b", str((state.get("now") or {}).get("tree") or ""))
    if m and facts["head"] != "?" and not facts["head"].startswith(m.group(0)) and not m.group(0).startswith(facts["head"]):
        # commits on top that touch only records (the map's own files, reports and notes, a counted run's series,
        # charts and grades) are the routine, not a surprise: Now's tree names the last code commit, and the
        # warning names what changed
        between = [f.strip() for f in git("diff", "--name-only", f"{m.group(0)}..HEAD").splitlines() if f.strip()]
        known = bool(git("cat-file", "-t", m.group(0)))
        code = [f for f in between if not is_record(f)]
        if not known or code:
            warn.append(f"Now says the tree is at {m.group(0)} but HEAD is {facts['head']}; something was committed after the last update"
                        + (f" ({', '.join(code[:3])}{', …' if len(code) > 3 else ''})." if code else "."))
    if facts["dirty"]:
        warn.append(f"The tree is dirty ({len(facts['dirty'])} tracked files changed); look at git status first.")
    # every lane with a prereg has a row; the failures list covers every lane whose latest run did not pass
    known_lanes = set(state.get("lanes", {}))
    known_lanes |= {re.sub(r"[a-z]+$", "", x) for x in known_lanes}
    for p in sorted(PREREG.glob("*.json"), key=lambda p: lane_key(p.stem)):
        if p.stem not in known_lanes:
            warn.append(f"{p.stem} has a prereg but no row in state.lanes; add it with its checkpoint.")
    for rec in lanes.values():
        if rec["verdict"] in NOT_PASSING and not failure_for(state, rec):
            warn.append(f"{rec['lane']}'s latest run is {rec['verdict']} ({rec['run_id']}) and no failure entry names it "
                        "(a fixed entry with no run id does not cover a new run).")
    # gym checkpoints: a milestone in the shift has one, each has a prereg and a grader who is not its builder
    shift = state.get("shift", {})
    cps = state.get("checkpoints", [])
    ms = shift.get("milestone")
    if ms and not any(cp.get("milestone") == ms for cp in cps):
        warn.append(f"The shift's milestone {ms} has no gym checkpoint; the manager sets one (lane, builder, grader).")
    if ms and blocks and not any(b.get("checkpoint") for b in blocks):
        warn.append(f"No block of the shift carries the checkpoint (the counted gym run of {ms}'s lane).")
    for cp in cps:
        lane = lanes.get(cp.get("lane", ""))
        if not lane or not lane["prereg"]:
            warn.append(f"Checkpoint {cp.get('lane')} ({cp.get('milestone')}) has no prereg yet; its grader writes it before any data.")
        if not cp.get("grader"):
            warn.append(f"Checkpoint {cp.get('lane')} has no grader; hire an independent GRADER session for it.")
        elif cp.get("grader") == cp.get("builder"):
            warn.append(f"Checkpoint {cp.get('lane')}: the grader is its builder ({cp.get('grader')}); a grader is independent.")
    # the crew: one manager, inside its slot; the headcount; nobody silent or late; every report triaged
    on = [b for b in crew["badges"] if b["on"]]
    mgrs = [b for b in on if b["role"] == "MANAGER"]
    slot, s0, _ = crew["slot"]
    if len(mgrs) > 1:
        warn.append(f"{len(mgrs)} managers are on the clock ({', '.join(b['id'] for b in mgrs)}); there is one manager.")
    if not mgrs and any(b["role"] not in TOP_ROLES for b in on):
        warn.append(f"Employees are on the clock and no manager is; the manager clocks in (/{P.skill('manager')}).")
    for b in mgrs:
        if b.get("slot") != slot and b["in_at"] < s0 and not rota_names_manager(state, slot, s0, b["id"]):
            end, _ = user_end_why(state, b)  # a refused end is warned by ends_typos below, and reads as none
            if end and now.timestamp() < end:
                pass  # the user's own end for this manager's slot (rota ends): it is still on the clock
            elif end:
                warn.append(f"The manager {b['id']} ran past the user's end for its {b.get('slot')} slot "
                            f"({local_dt(end):%H:%M}); hand off (office.py end-shift, the log entry, clock out).")
            else:
                warn.append(f"The manager {b['id']} clocked in for the {b.get('slot')} slot, which ended at "
                            f"{local_dt(s0):%H:%M}; hand off (office.py end-shift, the log entry, clock out) before the {slot} slot's work. "
                            "If the user set a later end, write it as `ends` in the slot's rota.days entry.")
        if b["status"] == "STALE":
            warn.append(f"The manager {b['id']} has not been heard from since {local_dt(b['heard']):%H:%M}.")
    warn.extend(ends_typos(state, now))
    if mgrs and crew.get("dir"):
        try:
            import journal
            warn.extend(journal.warnings(Path(crew["dir"]), state, now.timestamp()))
        except Exception as exc:
            warn.append(f"NOTE: journal.py could not be loaded ({type(exc).__name__}: {exc}); run {tool_line('journal.py')} due.")
    warn.extend(stale_contract_pins())
    if shift.get("crew_max") is None:
        warn.append(f"The shift {shift.get('id')} has no crew_max; the manager sets the headcount per shift.")
    elif len(office.headcount(crew)) > int(shift["crew_max"]):
        warn.append(f"{len(office.headcount(crew))} employees hold badges on a shift whose crew_max is {shift['crew_max']}.")
    for b in crew["badges"]:
        if b["role"] not in TOP_ROLES and b["status"] in ("STALE", "OVERDUE"):
            why = (f"not heard from since {local_dt(b['heard']):%H:%M}" if b["status"] == "STALE"
                   else f"past its approximate finish {local_dt(b['eta']):%H:%M}")
            warn.append(f"{b['id']} {b['name']} is {b.get('status_text') or b['status']}: {why}; the manager chases it or clocks it out.")
    if crew["error"]:
        warn.append(f"The crew office could not be read ({crew['error']}).")
    unmarked = unmarked_hold()
    if unmarked:
        warn.append(f"{', '.join(unmarked)} holds or waits for {RES} at prio 0 or for every seat under a plain id, which the "
                    "counted-run guard cannot see: if it is a counted run, change nothing in the main checkout until it ends "
                    "(queue the next one as <badge>-counted-<lane>).")
    _, bad = usage_points(state.get("usage"))
    if bad:
        warn.append(f"state.usage.points has {len(bad)} point(s) the map cannot read (index {', '.join(map(str, bad))}: "
                    "`at` must be an ISO time, `weekly` a number); they are left off the chart. Fix or remove them.")
    new = untriaged(state, crew)
    if new:
        warn.append(f"{len(new)} failure report(s) from the crew are not triaged ({', '.join('R' + str(r['seq']) for r in new)}); "
                    "file each in state.failures with a plan and an owner.")
    # the state's stop and slot hours are the ones in force: a profile that says otherwise is said out loud
    warn += P.state_differs(state, BOARD)
    # every slot since rota.rr_since runs its research-and-review window and files what it found
    rota = state.get("rota") or {}
    w = rr_window(rota, slot, s0)
    since = rota.get("rr_since")
    if w and since and s0 >= dt.datetime.fromisoformat(since).timestamp() and now.timestamp() > w[1]:
        day = f"{local_dt(s0):%Y-%m-%d}"
        if not any(r.get("date") == day and r.get("slot") == slot for r in state.get("research_review", [])):
            warn.append(f"The {slot} slot's research-and-review window ({local_dt(w[0]):%H:%M}–{local_dt(w[1]):%H:%M}) "
                        "has ended and research_review has no entry for it; file the reports, or a note saying why not.")
    # the decisions register: every entry has an id of its own and a status the map knows
    dec_ids = [str(d.get("id")) for d in state.get("decisions") or [] if isinstance(d, dict)]
    for dup in sorted({x for x in dec_ids if dec_ids.count(x) > 1}):
        warn.append(f"The decision id {dup} is used more than once in state.decisions.")
    for d in state.get("decisions") or []:
        if isinstance(d, dict) and d.get("status", "open") not in DECISION_STATUSES:
            warn.append(f"Decision {d.get('id')} has the status {d.get('status')!r}; it is one of {', '.join(DECISION_STATUSES)}.")
        if isinstance(d, dict) and d.get("status") == "answered" and not str(d.get("answer") or "").strip():
            warn.append(f"Decision {d.get('id')} is marked answered with no answer; record the user's own words "
                        f"(board.py decide answer {d.get('id')} --words ...), or set it back to open.")
    # the road to the goal: the roadmap's tables parse, and every release stage's exit ID has a requirement row
    # (a project with no roadmap yet has one line under Needs attention, not a warning)
    reqs, stages = read_roadmap()
    _, unread = file_text(ROADMAP)
    if unread:
        warn.append(f"{ROADMAP_REL} {unread}. Road to {GOAL} is empty until then, and the roadmap's milestones and "
                    "decisions are not checked.")
    elif ROADMAP.is_file() and (not reqs or not stages):
        warn.append(f"{ROADMAP_REL} has no requirement rows or release stages the map can read; Road to {GOAL} is empty.")
    if ROADMAP.is_file() and flow_tool() is None:
        warn.append(f"NOTE: flow.py could not be loaded ({FLOW_ERROR}), so the map reads only numbered stages whose exit "
                    "cell holds full IDs and en-dash runs; short lists, \"every " + TOP + "\", late stages and the goal row "
                    "are not read until it loads.")
    for st in stages:
        missing = [i for i in st["ids"] if i not in reqs]
        if missing:
            warn.append(f"Release stage {st['id']} names {', '.join(missing)}, which no requirement row of {ROADMAP_REL} has.")
    warn += road_shape_warnings() + road_warnings(state)
    # a PASS row counts as met as typed; say when the lane it names does not pass now, or when it names none
    stale, unnamed = pass_lanes(lanes)
    for row in stale:
        warn.append(stale_text(row) + f"; the row counts as met as typed. Rerun the lane, or mark the row Part in {ROADMAP_REL}.")
    # a row quoting a lane's old counted run and not its newest has gone stale since that run
    old_runs = roadmap_runs_warning(roadmap_text() or "", series_runs())
    if old_runs:
        warn.append(old_runs)
    if unnamed:
        warn.append(f"{len(unnamed)} PASS row(s) of {ROADMAP_REL} name no lane, so the map cannot check them "
                    f"({', '.join(r['id'] for r in unnamed)}): PASS with no lane named; name the lane and run in the row.")
    return warn


def rr_window(rota, slot_id, s0):
    """A slot's research-and-review window (rota.slots[].rr, "22:15–23:45") as epoch seconds inside the slot that starts at s0."""
    sl = next((x for x in rota.get("slots") or [] if x.get("id") == slot_id), None)
    m = re.match(r"\s*(\d{1,2}):(\d{2})\s*[–-]\s*(\d{1,2}):(\d{2})", (sl or {}).get("rr", ""))
    if not m:
        return None
    base = local_dt(s0).replace(hour=0, minute=0, second=0, microsecond=0)
    a = base + dt.timedelta(hours=int(m.group(1)), minutes=int(m.group(2)))
    if a.timestamp() < s0:  # a night slot's window after midnight
        a += dt.timedelta(days=1)
    b = base + dt.timedelta(hours=int(m.group(3)), minutes=int(m.group(4)))
    while b <= a:
        b += dt.timedelta(days=1)
    return a.timestamp(), b.timestamp()


def check_item(c):
    """A checklist item as (text, when it was ticked or ""): a plain line, or {"text", "done"} once ticked."""
    if isinstance(c, dict):
        return str(c.get("text", "")), str(c.get("done") or "")
    return str(c), ""


def milestone_lane(state, item):
    """A milestone's gym lane: its own `lane`, else the lane of its checkpoint, else the state.lanes row that names
    it; "" when none does."""
    if item.get("lane"):
        return str(item["lane"])
    mid = str(item.get("id"))
    cps = [cp for cp in state.get("checkpoints") or [] if isinstance(cp, dict) and cp.get("milestone") == mid and cp.get("lane")]
    if cps:
        return str(cps[-1]["lane"])
    lanes = state.get("lanes") if isinstance(state.get("lanes"), dict) else {}
    word = re.compile(rf"(?<![\w-]){re.escape(mid)}(?![\w-])")
    return next((name for name, text in lanes.items() if word.search(str(text))), "")


def loops_of(state):
    """state.rounds as a list of objects, whatever someone typed there."""
    return [x for x in state.get("rounds") or [] if isinstance(x, dict)] if isinstance(state.get("rounds"), list) else []


def loop_series(loop):
    """The rounds of a loop, first to last, as objects; one that is no object reads as one with no value."""
    got = loop.get("series")
    return [x if isinstance(x, dict) else {} for x in got] if isinstance(got, list) else []


def loop_verdict(loop):
    """Where a loop of rounds stands, from its series alone: (GO ON | DONE | STOP | UNREADABLE, the reason). A falling
    measure is DONE at 0; else the first rule that applies: the cap, then two rounds in a row with no strict fall
    against the round before (round one has none before it, so it never counts). With until_dry N: the cap, then N rounds
    in a row that found nothing new. Raising the cap at a STOP starts both rows afresh: only rounds after it count."""
    vals = [number(x.get("value")) for x in loop_series(loop)]
    cap, dry, n = number(loop.get("cap")), loop.get("until_dry"), len(vals)
    if cap is None or None in vals or (dry is not None and not number(dry)):
        what = "its cap" if cap is None else f"round {vals.index(None) + 1}" if None in vals else "its until_dry"
        return "UNREADABLE", f"{what} is not a number; fix state.rounds by hand"
    caps = loop.get("caps") if isinstance(loop.get("caps"), list) else []
    since = max([int(number(c.get("from_round")) or 0) for c in caps if isinstance(c, dict)] or [0])
    if dry is None and n and vals[-1] == 0:
        return "DONE", f"round {n} reached 0"
    if n >= cap:
        return "STOP", f"at the cap of {cap} round{'' if cap == 1 else 's'}"
    idle = 0  # the rounds at the end of the series that gained nothing
    while n - idle > since and (vals[n - 1 - idle] == 0 if dry is not None else
                                n - idle > 1 and vals[n - 1 - idle] >= vals[n - 2 - idle]):
        idle += 1
    if dry is not None:
        if idle >= dry:
            return "STOP", f"dry: {idle} round{'' if idle == 1 else 's in a row'} found nothing new"
        return "GO ON", f"{idle} of {dry} dry rounds in a row"
    if idle >= 2:
        rose = " (it rose twice in a row)" if vals[-1] > vals[-2] > vals[-3] else ""
        return "STOP", f"two rounds in a row with no strict fall, {n - 1} and {n}{rose}"
    if n and n == since:
        return "GO ON", "the user raised the cap at a STOP; no round since"
    return "GO ON", "no round yet" if not n else "the last round did not fall; one more like it stops the loop" if idle else (
        "it fell in the last round" if n > 1 else "round 1 has no round before it")


def loop_open(loop):
    """Whether a loop still runs or stands at a STOP: not closed, and not DONE."""
    return not loop.get("closed") and loop_verdict(loop)[0] != "DONE"


def loop_values(loop, last=0):
    """The series as one text: "5, 3, 3" (with `last`, no more than that many, the newest)."""
    vals = [str(x.get("value")) for x in loop_series(loop)]
    return ("…, " if last and len(vals) > last else "") + ", ".join(vals[-last:] if last else vals) or "none yet"


def loop_line(loop):
    """One loop as a line: its id and lane, where it stands and why, its rounds."""
    word, why = loop_verdict(loop)
    closed = loop.get("closed") if isinstance(loop.get("closed"), dict) else None
    return (f"{loop.get('id')} on {loop.get('lane')}: " + (f"closed ({closed.get('note') or 'no note'}), was " if closed else "")
            + f"{word}, {why}; round {len(loop_series(loop))} of at most {loop.get('cap')}: {loop_values(loop, 12)}"
            + (f"; filed as {loop['failure']}" if loop.get("failure") else ""))


if __name__ == "__main__":  # a part of board.py, not a command: it says so, and what it is
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not fp.handle_version("board_facts.py", sys.argv[1:], __doc__):
        print("board_facts.py is a part of board.py and has no commands of its own; see `board.py --help`", file=sys.stderr)
        sys.exit(2)
