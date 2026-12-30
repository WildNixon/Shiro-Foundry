#!/usr/bin/env python3
"""The manager's round, and what it leads to: the freeze, the G.M.'s inbox as the round and board.py read it, the
round itself, rotation and retiring, finished worktrees, the hand-off brief and the timers.

A part of office.py, not a command.
"""
import json
import os
import re
import shlex
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import foundry_profile as fp
from office_core import (
    CLOCK_MOVE_MIN, CONTEXT_NOTE, FREEZE_FILE, FREEZE_MAX_S, ROOT, SEEN_FILE, SOLO, TIMERS_FILE, TOP,
    USAGE_FRESH_S, Refused, ago, append_event, archivable, clean_slots, clock_note, copied_over, crew, day_start,
    freeze_facts, freeze_text, git, has_resource, headcount, hhmm, host_words, large_clock, load_key, local, locked, main_branch,
    main_checkout, manager_of, parse_dur, part_main, prof, read_events, read_roster, res_name, retired_sessions,
    rota_slots, rq_facts, safe_state, slot_at, state_locked, sweeps_of, token, tool, unmarked_counted, unread_runs,
    usage_facts, usage_text)
from office_brief import branch_warning, title_of, title_text, workflow_text


def freeze_is_sweeps(fz):
    """Was this freeze set by a counted sweep (sweep.py writes why "counted sweep" and its own id as `by`)?"""
    return bool(str(fz.get("why") or "").strip().lower().startswith("counted sweep")
                or re.search(r"-(?:sweep|counted(?:-[0-9A-Z]+)?)$", str(fz.get("by") or ""), re.I))


def cmd_freeze(a, d, now):
    """freeze on | off | show: the main checkout held still for a counted run. on and off are the manager's, and
    each is a punch in the time clock; show is anyone's and writes nothing."""
    f = d / FREEZE_FILE
    fz = freeze_facts(d, now)
    if a.action == "show":
        if getattr(a, "json", False):
            print(json.dumps(fz, indent=1, ensure_ascii=False))
        elif fz["on"]:
            print(f"FREEZE {freeze_text(fz, now)}")
            print("  change nothing in the main checkout, tracked or untracked, until the manager lifts it: "
                  f"{tool()} freeze off --by \"<the manager's line>\"")
        else:
            print(f"no freeze: the main checkout is open ({f.as_posix()} is absent)")
        return 0
    if not a.by:
        raise Refused(f"freeze {a.action} is the manager's: give --by \"<the manager's line>\"")
    key = load_key(d)
    if a.action == "on":
        why = (a.why or "").strip()
        if not why:
            raise Refused("freeze on needs --why: the run it covers, in a few words (\"counted run of G1\")")
        max_s = parse_dur(a.max, unit=True) if a.max else None
        if max_s is not None and max_s > FREEZE_MAX_S:  # freeze_facts reads a longer one as a damaged file
            raise Refused(f"--max {a.max!r} is more than {FREEZE_MAX_S // 86400} days: write how long the run may take (3h)")
        # the state's lock first (board.py holds it from its look for a freeze to its write), then the office's
        with state_locked(d), locked(d):
            roster = read_roster(d)
            mgr = manager_of(key, roster, a.by, crew(d, now))
            fz = freeze_facts(d, now)  # read again under the lock: a sweep may have set its own since
            if fz["on"]:
                raise Refused(f"a freeze is already on ({freeze_text(fz, now)}). Lift it first (freeze off), then set "
                              "the new one")
            body = {"by": mgr["id"], "why": why, "lane": a.lane or None, "at": now, "max_s": max_s}
            fp.atomic_write(f, json.dumps(body, ensure_ascii=False) + "\n")
            append_event(d, {"at": now, "id": mgr["id"], "ev": "freeze", "on": True, "why": why,
                             **({"lane": a.lane} if a.lane else {}), **({"max_s": max_s} if max_s is not None else {})})
        print(f"FREEZE on {freeze_text(freeze_facts(d, now), now)}")
        print("  the roster and every `me` say FREEZE from now; tell the crew on the clock (one message each) to "
              "commit only in their own worktrees")
        print(f"  lift it when the run's records are committed: {tool()} freeze off --by \"<your line>\"")
        return 0
    with locked(d):
        roster = read_roster(d)
        mgr = manager_of(key, roster, a.by, crew(d, now))
        fz = freeze_facts(d, now)  # read again under the lock: it is this freeze, as it stands now, that is lifted
        if not fz["on"]:
            print("no freeze is on: nothing to lift, nothing written")
            return 0
        if freeze_is_sweeps(fz) and not getattr(a, "force", False):
            raise Refused(f"this freeze is a counted sweep's ({freeze_text(fz, now)}), and the sweep may still be "
                          f"running: see it with `{tool('sweep.py')} status`. A sweep lifts its own freeze at its end; "
                          "lifting it under a running sweep lets a commit into the checkout it measures. If the sweep "
                          "is dead, lift it with: freeze off --force")
        f.unlink(missing_ok=True)
        append_event(d, {"at": now, "id": mgr["id"], "ev": "freeze", "on": False, "was_by": fz["by"],
                         **({"held_s": int(now - fz["at"])} if fz.get("at") is not None else {}),
                         **({"note": a.note} if a.note else {})})
    held = f" after {ago(now - fz['at'])}" if fz.get("at") is not None else ""
    print(f"freeze lifted by {mgr['id']}{held} (it was set by {fz['by']}: {fz['why']}); the main checkout is open")
    return 0


def open_decisions(state):
    return [x for x in state.get("decisions") or [] if isinstance(x, dict) and x.get("status", "open") == "open"]


INBOX = "gm/inbox.jsonl"  # the G.M.'s inbox (gm.py inbox), under the crew office
ASK_EXCEPTIONS = {  # .foundry/rules.md: the three things that still go straight to the user, with a copy to the inbox
    "hook": "a refusal by a hook or a permission prompt", "key": "anything about the key",
    "usage": "a stop at the usage limit"}


def inbox_fold(events):
    """{Q<n>: the question with its status: open, ruled, escalated or closed}, from the inbox's events in order."""
    qs = {}
    for e in events:
        if not isinstance(e, dict) or not isinstance(e.get("id"), str):
            continue
        if e.get("ev") == "ask":
            qs[e["id"]] = dict(e, status="open")
        elif e["id"] in qs and e.get("ev") in ("rule", "escalate", "close"):
            qs[e["id"]].update({k: v for k, v in e.items() if k not in ("ev", "id")})
            qs[e["id"]]["status"] = {"rule": "ruled", "escalate": "escalated", "close": "closed"}[e["ev"]]
    return qs


def jsonl(path):
    """(rows, skipped): a JSON-lines file's objects, and how many other non-blank lines (torn, not UTF-8, not an object)
    were skipped. No file is ([], 0); one that cannot be read raises. One reader: inbox, gm.py, board.py."""
    rows, notes = fp.read_jsonl(path)
    return rows, len(notes)


def inbox(d):
    """The G.M.'s inbox under the office `d`, folded; a line that cannot be read is skipped, a file that cannot is {}."""
    try:
        return inbox_fold(jsonl(Path(d) / INBOX)[0])
    except (OSError, ValueError):
        return {}


def inbox_note(d):
    """One line for the round and gm.py when the inbox holds lines that were left out, or cannot be read, else ''."""
    try:
        notes = fp.read_jsonl(Path(d) / INBOX)[1]
    except OSError as e:
        return f"{INBOX} could not be read ({type(e).__name__}), so the questions at the G.M.'s desk are not known"
    return (f"{INBOX} has {len(notes)} damaged line(s), left out: " + "; ".join(notes[:3]) + (" ..." if len(notes) > 3 else "")
            if notes else "")


def inbox_named(state, every=False):
    """{Q<n>: D<n>}: the questions an open decision names (the map, brief and round leave them out; one answered or
    withdrawn shows again until closed); `every`: any decision's (decide ask's and a ruling's check)."""
    return {x["inbox"]: x.get("id") for x in state.get("decisions") or [] if isinstance(x, dict)
            and isinstance(x.get("inbox"), str) and x["inbox"] and (every or x.get("status", "open") == "open")}


def gm_on(d, now=None):
    """True when the roster's G.M. is on the clock (at the desk)."""
    try:
        return desk_of(crew(d, now))
    except Exception:
        return False


def desk_of(c):
    """True while a G.M. is at the desk to answer; one gone quiet past its limit (STALE) is not there."""
    return any(b["id"] == c.get("gm") and b.get("role") == "GM" and b.get("on") and b.get("status") != "STALE"
               for b in c["badges"])


def ask_refusal(by, qid, exception, qs, at_desk, named=None):
    """None when `board.py decide ask --by <by>` may file, else the refusal in plain words. It fails closed: only
    the G.M. (GM-n) and the founder (FDR-n), by the first word of --by upper-cased, ask freely; every other --by
    (MGR-n, a misspelt one, a crew badge) is held to the manager's rule: its question goes to the G.M. first
    (.foundry/rules.md), so it is filed only with --from-inbox Q<n> naming a question the G.M. escalated, or one
    still open while no G.M. is at the desk; or with --exception hook|key|usage and --from-inbox naming its copy in
    the inbox: a question still open or escalated, filed by the same --by. `named` ({Q<n>: D<n>}) is the inbox
    questions a decision already names: one question is filed once, whoever files it (the G.M. included)."""
    named = named or {}
    if qid and qid in named:
        return (f"refused: {qid} is already filed as {named[qid]} (board.py decide list); one inbox question is filed "
                f"once. Answer or withdraw {named[qid]}, or file a new question: {tool('gm.py')} inbox ask")
    who = (str(by or "").split() or [""])[0].upper()
    if re.fullmatch(r"(GM|FDR)-\d+", who):
        return None
    ask = f"{tool('gm.py')} inbox ask --from {by} --question \"...\""
    if exception is not None and exception not in ASK_EXCEPTIONS:
        return (f"refused: --exception is one of {', '.join(f'{k} ({v})' for k, v in ASK_EXCEPTIONS.items())}; "
                f"anything else goes to the G.M. first: {ask}")
    if not qid:
        return ("refused: a manager's question goes to the G.M. first, not to the user. File it: " + ask
                + ", then take the next block that does not need it. Ask the user here only after the G.M. escalates it "
                "(--from-inbox Q<n>), or for one of the three that go straight to the user (--exception "
                + "|".join(ASK_EXCEPTIONS) + ", with --from-inbox naming the copy you filed in the inbox)")
    q = qs.get(qid)
    if q is None:
        return f"refused: the inbox has no {qid} ({tool('gm.py')} inbox list); file it first: {ask}"
    if exception:
        # the copy is this question's own: still waiting, and filed by the badge that asks now
        if q["status"] not in ("open", "escalated"):
            return (f"refused: {qid} is {q['status']}; the copy of an --exception question is one still open or "
                    f"escalated that you filed now: {ask}")
        if (str(q.get("from") or "").split() or [""])[0].upper() != who:
            return (f"refused: {qid} was filed by {q.get('from') or 'nobody named'}, not {by}; the copy of an "
                    f"--exception question is one you filed: {ask}")
        return None
    if q["status"] == "escalated" or (q["status"] == "open" and not at_desk):
        return None
    if q["status"] == "open":
        return (f"refused: {qid} is still open at the G.M.'s desk; the G.M. rules on it or takes it to the user. "
                f"Take the next block that does not need it ({tool('gm.py')} inbox show {qid})")
    return (f"refused: {qid} is {q['status']}, not escalated: " + ("the G.M. ruled on it; follow the ruling"
            if q["status"] == "ruled" else "it is settled") + f" ({tool('gm.py')} inbox show {qid})")


def inbox_waiting(qs, named=()):
    """(open, escalated): the inbox's questions still waiting, oldest first, but those `named` (filed as a decision)."""
    row = lambda q: {"id": q["id"], "from": q.get("from"), "at": q.get("at"), "question": str(q.get("question", ""))[:200],
                     "holds": q.get("blocks") or None}
    return tuple([row(q) for q in qs.values() if q["status"] == s and q["id"] not in named] for s in ("open", "escalated"))


def user_blockers(state):
    """The blockers the user must clear: the owner names the user as a word, or there is no owner and the text
    says it waits on the user."""
    out = []
    for b in state.get("blockers") or []:
        if not isinstance(b, dict):
            continue
        owner = b.get("owner")
        if (re.search(r"(?<![\w-])user(?![\w-])", str(owner), re.I) if owner else
                re.search(r"(?<![\w-])the user(?![\w-])", str(b.get("what") or ""), re.I)):
            out.append(b)
    return out


def unfiled_reports(state, reports):
    """The crew's failure reports (R<seq>) that no state.failures entry names in its `from`."""
    filed = set()
    for f in state.get("failures") or []:
        fr = f.get("from") if isinstance(f, dict) else None
        filed.update(str(x) for x in (fr if isinstance(fr, list) else [fr] if fr else []))
    return [r for r in reports if f"R{r['seq']}" not in filed]


def open_failures(state):
    return [f for f in state.get("failures") or [] if isinstance(f, dict) and f.get("status", "open") in ("open", "planned")]


def new_handins(d):
    """(the hand-in files not yet marked seen, every file's stamp): a file is new until a round with --by lists it,
    and new again when a later handin rewrites it."""
    try:
        seen = json.loads((d / SEEN_FILE).read_text(encoding="utf-8")).get("seen", {})
    except (OSError, ValueError, AttributeError):
        seen = {}
    seen = seen if isinstance(seen, dict) else {}
    new, stamps = [], {}
    folder = d / "handins"
    for f in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        if "." in f.stem:  # <id>.<n>.md is an earlier hand-in kept beside the live <id>.md: not a new one
            continue
        try:
            stamp = round(f.stat().st_mtime, 3)
            with open(f, encoding="utf-8", errors="replace") as fh:
                head = fh.readline().strip().lstrip("# ").strip()
        except OSError:
            continue
        stamps[f.name] = stamp
        if seen.get(f.name) != stamp:
            new.append({"file": f.name, "path": f.as_posix(), "at": stamp, "head": head})
    return new, stamps


def journal_standing(d, state, now):
    """(journal.py's facts, None), or (None, why) when the journal cannot be read: never an exception."""
    try:
        import journal
        return journal.facts(d, state, now), None
    except Exception as e:  # the journal never breaks a round or a hand-off
        return None, f"the shift journal could not be read ({type(e).__name__}: {e})"


def state_with_held(state):
    """(the state as it will be once the edits held during a freeze are written, None), or (the state as it is, why the held
    ones could not be read). board.py's own replay, in memory."""
    try:
        import board_edits
        held = board_edits.read_pending()
        return (board_edits.held_state(state, held) if held else state), None
    except (Exception, SystemExit) as e:
        return state, f"the held edits could not be read ({type(e).__name__}: {e}): see `{tool('board.py')} pending`"


def unfiled_lanes(state):
    """The lanes whose latest counted run did not pass and has no failure entry, by board.py's own reading of the gym."""
    import board_facts
    return [l for l in board_facts.read_lanes(state).values()
            if l["verdict"] in board_facts.NOT_PASSING and not board_facts.failure_for(state, l)]


def round_facts(d, state, missing, now):
    """What needs the manager, most pressing first, as {"needs": [{"kind", "act", "text"}], "notes", "crew",
    "seats", "first", "handins"}. `act` False marks a line that is there to be known, not acted on (a counted run or
    a freeze going as it should)."""
    c = crew(d, now)
    needs, notes = [], [n for n in (missing, clock_note(d), inbox_note(d)) if n]
    cmd, board = tool(), tool("board.py")

    def need(kind, text, act=True):
        needs.append({"kind": kind, "act": act, "text": text})

    # (a) usage
    u = usage_facts(state, now)
    if u["over"]:
        need("usage", f"usage {u['last']:g}% is at or past the stop at {u['stop']:g}%: start no new work, and ask the "
                      "user whether to go on")
    if u["old"] and not missing:
        last = f"the last is {u['last']:g}% at {hhmm(u['at'], now)}" if u["last"] is not None else "none is recorded"
        need("usage", f"no usage point in the last {USAGE_FRESH_S // 3600} hours ({last}): read the plan's weekly usage "
                      f"and record it, `{board} usage <percent>`")
    for bid in unread_runs(state, c):
        need("usage", f"the workflow {bid} has ended and has a usage reading from before it and none from after: read the "
                      f"week's usage and record it, `{board} usage <percent> --badge {bid} --when after`")
    # (b) what waits on the user
    then, why = state_with_held(state)
    if why:
        notes.append(why)
    still = {str(x.get("id")) for x in open_decisions(then)}
    for x in open_decisions(state):
        if str(x.get("id")) not in still:  # answered or withdrawn during a freeze: open in the file, and nothing to ask
            need("decision", f"{x.get('id', '?')} is settled by an edit that is held, and stays open in the state until the freeze "
                             f"ends (`{board} pending`): do not ask the user again", act=False)
            continue
        before = f" (needed before {x['needed_before']})" if x.get("needed_before") else ""
        need("decision", f"{x.get('id', '?')} waits on the user{before}: {str(x.get('question', ''))[:160]}: ask the user, "
                         "in the open, with the options")
    for b in user_blockers(state):
        need("blocker", f"a blocker waits on the user: {str(b.get('what', ''))[:160]}: ask the user")
    qo, qe = inbox_waiting(inbox(d), inbox_named(state))  # one a decision names is listed with the decisions
    desk = desk_of(c)
    for q in qo:
        need("inbox", f"{q['id']} waits at the G.M.'s desk: {q['question'][:160]}: " + (
            "take the next block that does not need it" if desk else "no G.M. is at the desk: file it at once with "
            f"`{board} decide ask --by {c.get('manager') or 'MGR-n'} --from-inbox {q['id']} ...`, then ask the user"), act=not desk)
    for q in qe:
        need("inbox", f"{q['id']} was escalated to the user by the G.M.: {q['question'][:160]}", act=False)
    # (c) a counted run or a freeze
    rq = rq_facts(d, now)
    for s in sweeps_of(rq, now):
        if s["dead"]:
            need("counted", f"the counted run {s['id']} looks dead (its hold on {res_name()} is past its limit, since "
                            f"{hhmm(s['since'], now)}): check the session that started it, then free the seat with "
                            f"`{tool('rq.py')} force-release`")
        else:
            need("counted", f"the counted run {s['id']} is in the queue of {res_name()}: change nothing in the main "
                            "checkout until it ends and its records are committed", act=False)
    for bid in unmarked_counted(rq):
        need("counted", f"{bid} holds or waits for the whole of {res_name()} under a plain id: if it is a counted run, "
                        f"freeze the main checkout (`{cmd} freeze on`) until it ends")
    fz = c["freeze"]
    if fz["on"] and fz["stale"]:
        need("freeze", f"the freeze {freeze_text(fz, now)}: check the run it covers; when its records are committed, "
                       f"`{cmd} freeze off --by \"<your line>\"`")
    elif fz["on"]:
        need("freeze", f"a freeze is in force {freeze_text(fz, now)}: change nothing in the main checkout; lift it when "
                       f"the run's records are committed (`{cmd} freeze off --by \"<your line>\"`)", act=False)
    # (d) failure reports not filed
    for r in unfiled_reports(state, c["reports"]) if not missing else []:
        where = " ".join(str(r[k]) for k in ("lane", "verdict") if r.get(k))
        need("report", f"R{r['seq']} from {r['id']} is not filed ({(where + ': ') if where else ''}"
                       f"{str(r.get('what', ''))[:120]}): file it, `{board} fail --from R{r['seq']} --what \"...\"`")
    if missing and c["reports"]:
        notes.append(f"{len(c['reports'])} failure report(s) in the time clock could not be checked against the state's failures")
    # (d2) counted runs that did not pass and that no failure entry names
    try:
        lanes = [] if missing else unfiled_lanes(then)
    except (Exception, SystemExit) as e:  # the gym's records never break a round
        lanes = []
        notes.append(f"the lanes' latest runs could not be read ({type(e).__name__}: {e})")
    for l in lanes:
        need("lane", f"{l['lane']} {l['verdict']}, run {l['run_id']}: no failure entry names it: file it, `{board} fail --what "
                     f"\"...\" --lane {l['lane']}{(' --run-id ' + l['run_id']) if l['run_id'] else ''} --verdict {l['verdict']} --plan \"...\"`")
    # (e) new hand-ins
    new, stamps = new_handins(d)
    for h in new:
        need("handin", f"a new hand-in, {h['file']} ({h['head'] or 'no heading'}; written {hhmm(h['at'], now)}): read it "
                       f"({h['path']}), then merge its commits or send it back")
    # (f) the crew
    for b in c["badges"]:
        if b["role"] in TOP:
            continue
        who = f"{b['id']} {b['name']} ({title_text(b)})"
        sess = (f"it runs in {host_words(b)}" if b["kind"] == "WORKFLOW" else
                f"session {b['session']}" if b.get("session") else "no session recorded")
        if b["status"] in ("STALE", "OVERDUE"):
            need("crew", f"{who} is {b.get('status_text') or b['status']}, last heard {hhmm(b['heard'], now)} ({sess}): "
                         "look at its session, then message it or clock it out as lost")
        if b["kind"] == "SESSION" and not b.get("session") and b["status"] in ("HIRED", "UP", "STALE", "OVERDUE"):
            need("crew", f"{who} is a session badge with no session: start or re-badge a bench and record it, "
                         f"`{cmd} assign {b['id']} --session local_...`, or clock it out")
    # (f2) rotation: one line when a SPENT session or a short pool exists
    try:
        rf = rotate_facts(d, state, now, quick=True, c=c)
    except Exception as e:  # the rotation list never breaks a round
        rf = None
        notes.append(f"the rotation list could not be read ({type(e).__name__}: {e})")
    spent = [r["id"] for r in rf["rows"] if r["word"] == "SPENT"] if rf else []
    if spent or (rf and rf["short"]):
        need("rotate", (f"{len(spent)} SPENT session(s) can be retired ({', '.join(spent[:6])}" + (" …" if len(spent) > 6 else "")
                        + "). " if spent else "") + (rf["sentence"] + " " if rf["short"] else "")
             + f"See `{cmd} rotate --by \"<your line>\"`")
    # (g) the journal's plan
    jf, why = journal_standing(d, state, now)
    if why:
        notes.append(why)
    elif jf["state"] == "DUE":
        need("journal", f"the shift journal's plan is due (since {hhmm(jf['due'], now)}; {len(jf['unplanned'])} with no "
                        f"plan, {len(jf['pending'])} awaiting approval): `{tool('journal.py')} ready`, then ask the user "
                        "to approve it")
    elif jf["state"] == "READY":
        need("journal", f"the shift journal's plan waits for the user's approval ({len(jf['pending'])} entries"
                        f"{', ' + str(jf['file']) if jf.get('file') else ''}): ask the user, then record the words with "
                        f"`{tool('journal.py')} approve`")
    # (h) a large time clock, said only near a slot's start or end, when the archive has enough to move
    if size := large_clock(d, state, now):
        day = f"{local(now):%Y-%m-%d}"
        if (n := len(archivable(d, c, day_start(day))[0])) >= CLOCK_MOVE_MIN:
            need("clock", f"the time clock is {size / 1e6:.1f} MB, and every command of the office reads it whole: move the {n} old "
                          f"progress post(s) out at this slot boundary, `{cmd} clock archive --before {day} --by \"<your line>\"`")
    rows = []
    for b in headcount(c):
        eta = f"finish ~{hhmm(b['eta'], now)}" if b.get("eta") else "no estimate"
        rows.append({"id": b["id"], "name": b["name"], "title": title_of(b), "role": b["role"], "kind": b["kind"],
                     "status": b["status"], "pct": b["pct"], "eta": b.get("eta"), "heard": b.get("heard"),
                     "session": b.get("session"),
                     "text": f"{b['id']} {b['name']} {title_text(b)} {b['kind'].lower()}: "
                             f"{b.get('status_text') or b['status']} {b['pct']}% {eta}; heard {hhmm(b['heard'], now)}"
                             + (f"; {res_name()}: {b['vm']}" if b.get("vm") else "")
                             + (f"; {workflow_text(b)}; runs in {host_words(b)}" if b["kind"] == "WORKFLOW" else
                                f"; {b.get('session') or 'no session'}")})
    seats = []
    if has_resource():
        held = {h["lane"]: h for h in rq["holds"]}
        for s in rq["seats"]:
            h = held.get(s)
            seats.append({"seat": s, "id": h["id"] if h else None, "overdue": bool(h and h["overdue"]),
                          "text": (f"seat {s}: {h['id']} since {hhmm(h['since'], now)} ({int((now - h['since']) // 60)} of "
                                   f"{int(h['max'] // 60)} min{', OVERDUE' if h['overdue'] else ''}): {h['job']}") if h
                                  else f"seat {s}: free"})
        if rq["queue"]:
            seats.append({"seat": None, "id": None, "overdue": False,
                          "text": f"waiting ({len(rq['queue'])}): " + ", ".join(e["id"] for e in rq["queue"])})
    acts = [n for n in needs if n["act"]]
    first = acts[0]["text"] if acts else "nothing needs you; end the turn"
    return {"at": now, "office": d.as_posix(), "manager": c.get("manager"), "needs": needs, "notes": notes,
            "crew": rows, "seats": seats, "usage": u, "freeze": fz, "first": first,
            "inbox": {"open": qo, "escalated": qe, "gm_at_desk": desk},
            "handins": [h["file"] for h in new], "_stamps": stamps, "_crew": c}


def cmd_round(a, d, now):
    """The manager's wake-up in one command: what needs the manager, most pressing first, then the crew and the
    seats, then the first thing to do. Without --by it writes nothing; with --by it also posts the manager's
    heartbeat and marks the listed hand-ins seen."""
    state, missing = safe_state()
    mgr = None
    if a.by:  # checked before anything is printed, so a wrong line writes and prints nothing
        mgr = manager_of(load_key(d), read_roster(d), a.by, crew(d, now))
    r = round_facts(d, state, missing, now)
    stamps, c = r.pop("_stamps"), r.pop("_crew")
    wrote = None
    if mgr:
        me = next(b for b in c["badges"] if b["id"] == mgr["id"])
        acts = sum(1 for n in r["needs"] if n["act"])
        with locked(d):
            append_event(d, {"at": now, "id": mgr["id"], "ev": "progress", "pct": me["pct"],
                             "note": f"round: {acts} to act on" if acts else "round: nothing to act on"})
            if r["handins"]:
                try:
                    seen = json.loads((d / SEEN_FILE).read_text(encoding="utf-8")).get("seen", {})
                except (OSError, ValueError, AttributeError):
                    seen = {}
                seen = {k: v for k, v in (seen if isinstance(seen, dict) else {}).items() if k in stamps}
                seen.update({name: stamps[name] for name in r["handins"]})
                fp.atomic_write(d / SEEN_FILE, json.dumps({"seen": seen, "at": now, "by": mgr["id"]}, indent=1) + "\n")
        wrote = {"heartbeat": mgr["id"], "handins_seen": r["handins"]}
    r["by"], r["wrote"] = (mgr["id"] if mgr else None), wrote
    bw = branch_warning()  # first in the output, and only when the branches differ
    if a.json:
        print(json.dumps({**({"branch_warning": bw} if bw else {}), **r}, indent=1, ensure_ascii=False))
        return 0
    if bw:
        print(bw)
    print(f"Round at {local(now):%Y-%m-%d %H:%M} ({d.as_posix()}); manager {r['manager'] or 'none appointed'}")
    print(f"  needs you ({len(r['needs'])}):" if r["needs"] else "  needs you: nothing")
    for i, n in enumerate(r["needs"], 1):
        print(f"    {i}. [{n['kind']}] {n['text']}" + ("" if n["act"] else "  (to know, nothing to do)"))
    for n in r["notes"]:
        print(f"  note: {n}")
    print(f"  usage: {usage_text(r['usage'], now)}")
    print(f"  crew ({len(r['crew'])}):" if r["crew"] else "  crew: nobody hired or on the clock")
    for b in r["crew"]:
        print(f"    {b['text']}")
    if r["seats"]:
        print(f"  {res_name()}:")
        for s in r["seats"]:
            print(f"    {s['text']}")
    if wrote:
        print(f"  posted {mgr['id']}'s heartbeat" + (f"; marked seen: {', '.join(r['handins'])}" if r["handins"] else ""))
    else:
        print(f"  nothing written (no --by): `{tool()} round --by \"<your line>\"` posts your heartbeat and marks the "
              "hand-ins seen")
    print(f"first: {r['first']}")
    return 0


# --- rotation: who is spent, who may not be retired, how many fresh seats the next block needs ---
LIVE = ("HIRED", "UP", "STALE", "OVERDUE")
BENCH_READY = re.compile(r"\bBENCH-READY Bench \S+ session ([\w-]+) cleared at (?:(\d{4}-\d\d-\d\d) )?(\d\d:\d\d); context Messages \d")
ROTATE_CANNOT = ("It cannot know whether a session is running, pinned or open on the user's screen (the app answers "
                 "that: get_session, and archive_session refuses such a one), nor how full its context is (only the "
                 "session itself can read that; `context` above is its own newest `my context N%` note).")


def newest_handoffs(d):
    """The newest hand-off file in each place one is written: <office>/briefs/handoff-*.md (office.py handoff) and
    the profile's handoff folder (*.md, not its subfolders)."""
    out = []
    for folder, pat in ((Path(d) / "briefs", "handoff-*.md"), (prof().path("handoff"), "*.md")):
        try:
            fs = [f for f in folder.glob(pat) if f.is_file()] if folder.is_dir() else []
            if fs:
                out.append(max(fs, key=lambda f: f.stat().st_mtime))
        except OSError:
            continue
    return out


def ready_benches(events, badges):
    """The cleared benches with no badge: a manager's progress note holds the line /foundry-bench sends (its SKILL.md,
    step 6), whose clearing is later than the minute the session's last badge left it, and it was never retired. A line
    quoted later proves nothing new: a time with no date is of the day of the note that first gave it."""
    sess = {b["id"]: b.get("session") for b in badges}
    mgrs = {b["id"] for b in badges if b["role"] == "MANAGER"}
    cleared, left = {}, {}
    for e in events:
        at = f"{local(e['at']):%Y-%m-%d %H:%M}"
        if e["ev"] == "progress" and e["id"] in mgrs:
            for s, day, hm in BENCH_READY.findall(str(e.get("note") or "")):
                when = f"{day or at[:10]} {hm}"
                if when <= at:
                    cleared.setdefault((s, day, hm), when)
        elif e["ev"] in ("assign", "out"):
            left.update(dict.fromkeys((e.get("old"), e.get("new") or sess.get(e["id"])), at))
    out = {b.get("session") for b in badges if b["status"] in LIVE} | set(retired_sessions(events))
    return list(dict.fromkeys(s for (s, _, _), when in cleared.items() if s not in out and when > left.get(s, "")))


def block_session_hires(state):
    """(hires, the block's title, the text they were read from) for the next block: the shift's first block not
    done or skipped, else the first block of the first queued shift's file. The count is an estimate: the times the
    block's `time` text says "session" (as in "a reviewer in an own session"), "no session" left out."""
    sh = state.get("shift") if isinstance(state.get("shift"), dict) else {}
    nxt = next((b for b in sh.get("blocks") or [] if isinstance(b, dict) and b.get("status") not in ("done", "skipped")), None)
    if nxt is None:
        q = next((x for x in state.get("queue") or [] if isinstance(x, dict) and x.get("id")), None)
        try:
            doc = json.loads((prof().path("handoff") / "shifts" / f"{q['id']}.json").read_text(encoding="utf-8")) if q else {}
            nxt = next((b for b in doc.get("blocks") or [] if isinstance(b, dict)), None)
        except (OSError, ValueError, TypeError):
            nxt = None
    if nxt is None:
        return 0, None, ""
    text = str(nxt.get("time") or "")
    return len(re.findall(r"(?<!\bno )\bsessions?\b", text, re.I)), str(nxt.get("title") or "(no title)"), text


def rotate_facts(d, state, now, quick=False, c=None, only=None):
    """The rotation list as {"rows", "idle", "need", "block", "short", "retired", "sentence"}. One row per session the
    roster knows, named by the badge hired last on it, with what every badge it held leaves behind: SPENT, HOLD with its
    reasons, or NEVER. It reads the roster, the time clock, the hand-ins folder, the state and git, and writes nothing. quick: stop at a row's first HOLD reason (the
    round's one line needs only the words). only: the row of this badge alone (retire asks under the office's lock)."""
    c = c or crew(d, now)
    # the whole list prints how many notes a badge posted, so it reads what `clock archive` moved out too
    events = [e for e in read_events(d, archived=not quick) if e["at"] <= now]
    retired = retired_sessions(events)
    fz, vm = c["freeze"], c["vm"]
    counted = {t.split(" ")[0] for t in vm["sweeps"]} | set(vm.get("unmarked") or [])
    try:
        qs = inbox(d)
    except Exception:
        qs = {}
    mb, main = main_branch(), main_checkout()
    texts = []

    def left_behind(hi, hf, earlier=False):
        """(branch, tip, worktree, [what holds the session]) of one hand-in: its worktree's state, and its branch when it is
        neither merged nor named in the newest hand-off. An earlier badge's branch that is gone holds nothing: there
        is no work left on it to lose, and one deleted after its merge would hold the session for ever."""
        why, (wt, br) = [], (hi.get("worktree"), str(hi.get("branch") or ""))
        if not wt:  # a hand-in from before the time clock kept the worktree: its file names it
            m = re.search(r"^- worktree: (.+?)(?: \(the main checkout\))?$", hf, re.M)
            wt = m.group(1).strip() if m else None
        rc, tip = git(["rev-parse", "--verify", "--quiet", f"refs/heads/{br}"], main, timeout=20) if br else (1, "")
        gone = rc == 1  # git's answer, not a git that failed
        tip = tip.strip() if rc == 0 else str(hi.get("tip") or "")
        if wt and Path(wt).is_dir() and Path(wt).resolve() != Path(main).resolve():
            rc, st = git(["status", "--porcelain", "--untracked-files=all"], wt, timeout=30)
            n = len([x for x in st.splitlines() if x.strip()]) if rc == 0 else None
            if n is None:
                why.append(f"its worktree {wt} cannot be read by git")
            elif n:
                why.append(f"worktree dirty ({n} changed file{'s' if n != 1 else ''} in {wt})")
        if br and br != mb and not (earlier and gone):
            merged = bool(tip) and git(["merge-base", "--is-ancestor", tip, mb], main, timeout=20)[0] == 0
            if not merged:
                if not texts:
                    texts.append("")
                    for f in newest_handoffs(d):
                        try:
                            texts.append(f.read_text(encoding="utf-8", errors="replace"))
                        except OSError:
                            pass
                # the name whole: `claude/fix-lexer` in the hand-off does not name claude/fix, nor claude/fix a branch fix
                whole = re.compile(r"(?:(?<![\w./-])|(?<=origin/)|(?<=heads/)|(?<=tree/))" + re.escape(br) + r"(?![\w/-]|\.\w)")
                # a cherry-picked branch is merged as copies: asked last, it is the dearest question
                if not any(whole.search(t) for t in texts) and not (quick and why):
                    not_there = copied_over(main, mb, tip) if tip else "git finds no such branch"
                    if not_there:
                        why.append(f"branch {br} at {tip[:8] or '?'} is neither merged into {mb} nor named in the newest "
                                   f"hand-off: {not_there}")
        return br or None, tip[:8] or None, wt, why

    sessions = {}
    for b in c["badges"]:
        if b.get("session"):
            sessions.setdefault(b["session"], []).append(b)
    rows = []
    for sess, held in sessions.items():
        if sess in retired:
            continue
        b, bid = held[-1], held[-1]["id"]
        if only and bid != only:
            continue
        mine = [e for e in events if e.get("for", e["id"]) == bid]
        prog = [e for e in events if e["id"] == bid and e["ev"] == "progress"]
        ctx = next(((int(m.group(1)), e["at"]) for e in reversed(prog) if (m := CONTEXT_NOTE.search(str(e.get("note") or "")))), None)
        row = {"id": bid, "name": b["name"], "role": b["role"], "session": sess, "earlier": len(held) - 1,
               "status": b["status"], "notes": len(prog), "context": ctx, "branch": None, "tip": None, "worktree": None}
        if b["role"] in SOLO or (b["role"] == "MANAGER" and bid == c.get("manager") and b["status"] in LIVE):
            row.update(word="NEVER", why=["the founder" if b["role"] == "FOUNDER" else "the G.M." if b["role"] == "GM"
                                          else "the manager on the clock"])
            rows.append(row)
            continue
        why = []
        for kind, what in (("WORKFLOW", "the workflow"), ("TEMP", "the temp")):
            # one hired and not clocked in yet is about to start there: archiving the session would end it too
            hosted = [x["id"] for x in c["badges"] if x["kind"] == kind and x["status"] in LIVE and x.get("host_session") == sess]
            if hosted:
                why.append(f"{what} {', '.join(hosted)} runs in it and ends with it")
        if b["status"] in LIVE:
            why.append("on the clock" if b["status"] != "HIRED" else "hired, not clocked in yet")
        # every badge the session held counts, not only the one hired last: another may be at work in it now. Of an earlier
        # one only what archiving would end or lose is asked, never a hand-in or a report, which nobody can file any more
        why += [f"{x['id']}, of this session too, is " + ("on the clock" if x["status"] != "HIRED" else "hired, not clocked in yet")
                for x in held[:-1] if x["status"] in LIVE]
        hi = next((e for e in reversed(mine) if e["ev"] == "handin"), None)
        try:
            hf = (Path(d) / "handins" / f"{bid}.md").read_text(encoding="utf-8", errors="replace") if hi else ""
        except OSError:  # moved by a hand-in at this moment, or not readable
            hf = ""
        if b["role"] == "MANAGER":
            if not any(e["ev"] == "handoff" and e["id"] == bid for e in events):
                why.append("no hand-off written")
        elif not hf:
            why.append("its hand-in file is missing or cannot be read" if hi else "no hand-in filed")
        elif not hi.get("ok"):
            why.append("its newest hand-in check is NOT READY")
        elif not hi.get("report", "## The employee's report" in hf):  # an event from before the `report` key: the file says
            why.append("its hand-in has no report")
        if hi and not (quick and why):
            row["branch"], row["tip"], row["worktree"], left = left_behind(hi, hf)
            why += left
        for x in reversed(held[:-1]):  # what an earlier badge handed in, and is not merged or not committed, goes with the session too
            if quick and why:
                break
            hx = next((e for e in reversed(events) if e["ev"] == "handin" and e.get("for", e["id"]) == x["id"]), None)
            if hx:
                try:
                    text = (Path(d) / "handins" / f"{x['id']}.md").read_text(encoding="utf-8", errors="replace")
                except OSError:
                    text = ""
                *_, left = left_behind(hx, text, earlier=True)
                why += [f"{x['id']}, an earlier badge of it: {w}" for w in left if not any(w in y for y in why)]
        if fz["on"]:
            why.append(f"a freeze is on (set by {fz['by']}): nothing is retired while it is")
        ids = [x["id"] for x in held]
        jobs = sorted({e["id"] for e in vm["holds"] + vm["queue"] if any(e["id"] == x or e["id"].startswith(x + "-") for x in ids)})
        if jobs:
            why.append(f"{'a counted run' if set(jobs) & counted else 'a job'} of its own is queued or running "
                       f"({', '.join(jobs)})")
        asks = [q["id"] for q in qs.values() if q.get("status") in ("open", "escalated")
                and (str(q.get("from") or "").split() or [""])[0].upper() in ids]
        if asks:
            why.append(f"a question of its own waits at the desk ({', '.join(asks)})")
        row.update(word="HOLD" if why else "SPENT", why=why)
        rows.append(row)
    idle = ready_benches(events, c["badges"])
    need, title, text = block_session_hires(state)
    short = max(0, need - len(idle))
    off = [r["word"] for r in rows if r["status"] not in LIVE and r["session"] not in idle]
    knows = (f"the roster knows {len(idle)} cleared bench(es) with no badge ({off.count('HOLD')} HOLD and "
             f"{off.count('SPENT')} SPENT session(s) are not counted as idle)")
    ask = (f"please open {short} new session(s) titled `Bench <n> (waits for a badge)` and type /foundry-bench in each."
           if short else "no new session is needed for it.")
    sentence = (f"No next block is planned, so no session hire is counted; {knows}." if title is None else
                f"The next block ({title[:60]}) needs about {need} session hire(s) (an estimate read from its time text) "
                f"and {knows}: {ask}" if need else f"The time text of the next block ({title[:60]}) names no session hire "
                f"(an estimate: one it does not name is not counted); {knows}.")
    return {"rows": rows, "idle": idle, "need": need, "need_is": "an estimate read from block_text",
            "block": title, "block_text": text, "short": short, "retired": len(retired), "sentence": sentence}


def rotate_line(r, now):
    ctx = (f"context {r['context'][0]}% ({ago(now - r['context'][1])} ago)" if r["context"] else "context not posted")
    head = f"{r['word']:<5} {r['id']} {r['name']} ({r['role'].lower()}), session {r['session']}"
    tail = (f"; branch {r['branch']} at {r['tip']}" if r.get("branch") else "") + f"; {ctx}; {r['notes']} progress note(s)"
    tail += f"; {r['earlier']} earlier badge(s) on it" if r["earlier"] else ""
    return head + (": " + "; ".join(r["why"]) if r["why"] else "") + tail


def cmd_rotate(a, d, now):
    """The rotation list. Reads; writes nothing."""
    state, missing = safe_state()
    manager_of(load_key(d), read_roster(d), a.by, crew(d, now))
    f = rotate_facts(d, state, now)
    if a.json:
        print(json.dumps(f, indent=1, ensure_ascii=False))
        return 0
    print(f"Rotation at {local(now):%Y-%m-%d %H:%M} ({d.as_posix()}): {len(f['rows'])} session(s), "
          f"{sum(r['word'] == 'SPENT' for r in f['rows'])} SPENT; {f['retired']} retired before")
    for r in f["rows"]:
        print(f"  {rotate_line(r, now)}")
    if not f["rows"]:
        print("  no badge on the roster has a session")
    print(f"idle benches in the roster (cleared, no badge): {len(f['idle'])}"
          + (f": {', '.join(f['idle'])}" if f["idle"] else "") + " (a bench counts once a progress note of the "
          "manager's holds its BENCH-READY line, cleared after its last badge; check the clear in the app before a badge)")
    print(f"next block's session hires, an estimate: {f['need']}"
          + (f" (the word in its time text: \"{f['block_text'][:120]}\")" if f["block"] else ""))
    print(f["sentence"])
    if missing:
        print(f"note: {missing}")
    print(ROTATE_CANNOT)
    return 0


def worktree_list(main):
    """Every worktree git has registered, the main one first: [{"path", "head", "branch", "bare", "detached", "locked",
    "prunable"}]; `locked` and `prunable` hold git's reason, or None. One git command."""
    rc, out = git(["worktree", "list", "--porcelain", "-z"], main)
    end = "\0"
    if rc not in (0, None):  # git before 2.36 has no -z
        rc, out = git(["worktree", "list", "--porcelain"], main)
        end = "\n"
    if rc != 0:
        raise Refused(f"git cannot list the worktrees of {main.as_posix()}: is it a git checkout?")
    rows = []
    for part in out.split(end + end):
        keys = dict((l.split(" ", 1) + [""])[:2] for l in part.split(end) if l)
        if "worktree" in keys:
            rows.append({"path": keys["worktree"], "head": keys.get("HEAD", ""),
                         "branch": keys.get("branch", "").removeprefix("refs/heads/"), "bare": "bare" in keys,
                         "detached": "detached" in keys, "locked": keys.get("locked"), "prunable": keys.get("prunable")})
    return rows


def same_path(p):
    """A path in the one spelling two of them are compared in."""
    return os.path.normcase(os.path.realpath(str(p)))


def shell_path(p):
    """A path as one word of a command line that is to be pasted."""
    if re.fullmatch(r"[\w./:+@%=-]+", p):
        return p
    return f'"{p}"' if os.name == "nt" or not re.search(r"[\"$`!\\]", p) else shlex.quote(p)


def live_worktrees(d, c):
    """(what the badges on the clock are known to work in: [(badge id, how the office knows, a test of a worktree's
    path and branch)], by badge id those it knows nothing of). A badge is tied to a worktree by a hand-in from it (its own,
    or an earlier badge's of its session), by a run folder it posted, by its job's text and by its notes."""
    live = [b for b in c["badges"] if b["status"] in LIVE and b["role"] not in SOLO]
    sess = {b["id"]: b.get("session") for b in c["badges"]}
    events, ties, main = read_events(d), [], same_path(main_checkout())
    for e in events:
        who = e.get("for", e["id"]) if e["ev"] == "handin" else e["id"]
        for b in live:
            if who != b["id"] and not (e["ev"] == "handin" and b.get("session") and sess.get(who) == b["session"]):
                continue
            if e["ev"] == "handin" and e.get("worktree"):
                at = same_path(e["worktree"])
                ties.append((b["id"], "handed in from it" if who == b["id"] else f"its session handed in from it as {who}",
                             lambda path, branch, at=at: path == at))
            elif e["ev"] == "progress" and e.get("run"):
                run = same_path(e["run"])
                ties.append((b["id"], "posted a run folder in it",
                             lambda path, branch, run=run: run.startswith(path.rstrip(os.sep) + os.sep)))
    for b in live:
        job = " ".join(str(b.get(k) or "") for k in ("job", "done_when", "files"))
        notes = " ".join(str(e.get("note") or "") for e in events if e["id"] == b["id"])
        for how, text in (("its job names it", job), ("a note it posted names it", notes)):
            text = os.path.normcase(text).replace("\\", "/")

            def named(path, branch, text=text):
                # the branch as a word, a remote's copy of it too; the folder whole or from the main checkout, and what is in it
                spots = [path]
                try:
                    spots.append(os.path.relpath(path, main))
                except ValueError:  # another drive
                    pass
                names = [(r"(?:refs/heads/|(?:refs/remotes/)?origin/)?", os.path.normcase(branch), r"(?![\w/-])")] if branch else []
                names += [(r"(?:\./)?", x, r"(?![\w-])") for x in spots]
                # `in` first: with hundreds of worktrees most names are in no text, and a pattern costs far more
                return any(x in text and re.search(r"(?<![\w./-])" + pre + re.escape(x) + post, text)
                           for pre, x, post in ((a, x.replace("\\", "/"), z) for a, x, z in names))
            ties.append((b["id"], how, named))
    return live, ties


def never_moved(common, branch, head, main_head):
    """True when no commit was ever made on the branch: its log has the one line of its birth. With no log to read, when it
    stands where the main branch does."""
    try:
        with open(common / "logs" / "refs" / "heads" / branch, "rb") as fh:
            return sum(1 for _ in fh) <= 1
    except (OSError, ValueError):
        return head == main_head


def worktree_facts(d, now):
    """{"main", "main_branch", "removable": [...], "held": [...], "notes"}: every worktree but the main checkout. One git
    command lists them and one names the merged branches. Whether another branch's commits are in the main branch as
    copies, and git's status, are asked only where nothing else holds the worktree."""
    main, mb, c = main_checkout(), main_branch(), crew(d, now)
    rows = worktree_list(main)
    rc, out = git(["for-each-ref", f"--merged=refs/heads/{mb}", "--format=%(objectname) %(refname)", "refs/heads"], main)
    if rc != 0:
        raise Refused(f"git cannot say which branches are merged into {mb}: is there such a branch in {main.as_posix()}? (the "
                      "profile's main_branch)")
    merged = {name.removeprefix("refs/heads/"): sha for sha, name in (l.split(" ", 1) for l in out.splitlines() if " " in l)}
    rc, common = git(["rev-parse", "--git-common-dir"], main)
    common = main / common.strip()  # an absolute answer stands as it is
    live, ties = live_worktrees(d, c)
    here = [same_path(x) for x in (Path.cwd(), ROOT)]
    rel = prof().rel("office")  # an office named by its whole path is in no worktree: there the usual place is looked at
    private = (fp.DEFAULTS["paths"]["office"] if os.path.isabs(rel) else rel).strip("/") + "/private"
    runs = {}
    for e in read_events(d):
        if e["ev"] == "progress" and e.get("run"):
            runs.setdefault(same_path(e["run"]), e["id"])
    out_rows, tied = [], set()
    for n, w in enumerate(rows):
        path = same_path(w["path"])
        if n == 0 or path == same_path(main):
            continue
        br, why, notes = w["branch"], [], []
        under = path.rstrip(os.sep) + os.sep
        names = {}
        for bid, how, test in ties:
            if test(path, br):
                names.setdefault(bid, how)
        tied |= set(names)
        if w["locked"] is not None:
            why.append("locked" + (f" ({w['locked']})" if w["locked"] else ""))
        if w["prunable"] is not None or not Path(w["path"]).is_dir():
            why.append("its folder is gone: `git worktree prune` drops the entry")
        if not br:
            why.append(f"a detached HEAD at {w['head'][:8]}: it has no branch to check, and none keeps its commits")
        elif br == mb:
            why.append(f"it has the main branch {mb} checked out")
        why += [f"{bid} is on the clock: {how}" for bid, how in names.items()]
        if any((x + os.sep).startswith(under) for x in here):
            why.append("this command runs in it")
        try:
            if any((Path(w["path"]) / private).iterdir()):
                why.append(f"{private}/ holds files git ignores: copy them to the main checkout first")
        except OSError:
            pass
        n_runs = sorted({bid for r, bid in runs.items() if r.startswith(under) and Path(r).is_dir()})
        if n_runs:
            notes.append(f"a run folder {', '.join(n_runs)} posted goes with it")
        apart = bool(br) and br != mb and br not in merged
        if apart and why:
            why.append(f"branch {br} is not merged into {mb} (its commits were not compared: `git cherry {mb} {br}`)")
        out_rows.append({"path": w["path"], "branch": br or None, "head": w["head"][:8], "why": why, "notes": notes, "apart": apart,
                         "fresh": bool(br in merged and br != mb and not why
                                       and never_moved(common, br, merged[br], merged.get(mb)))})
    lost = [b["id"] for b in live if b["role"] != "MANAGER" and b["id"] not in tied]
    for r in out_rows:
        if r.pop("fresh"):
            if lost:
                r["why"].append(f"no commit was ever made on it, and the office knows no worktree of {', '.join(lost)}, on the "
                                "clock: it may be a new one")
            else:
                r["notes"].append("no commit was ever made on it")
    apart = [r for r in out_rows if r.pop("apart") and not r["why"]]

    def copied(r):
        return copied_over(main, f"refs/heads/{mb}", f"refs/heads/{r['branch']}")

    def status(r):  # no lock taken: the worktree's own session may be at work in it
        return git(["--no-optional-locks", "status", "--porcelain", "-z", "--untracked-files=normal"], r["path"])

    with ThreadPoolExecutor(max_workers=8) as pool:
        for r, not_there in zip(apart, pool.map(copied, apart)):
            if not_there:
                r["why"].append(f"branch {r['branch']} is not merged into {mb}: {not_there}")
            else:
                r["notes"].append(f"every commit of it is in {mb} as a copy (`git cherry`)")
        asked = [r for r in out_rows if not r["why"]]
        for r, (rc, st) in zip(asked, pool.map(status, asked)):
            n = len([x for x in st.split("\0") if x])
            if rc != 0:
                r["why"].append("git cannot read its state" + (" in time" if rc is None else ""))
            elif n:
                r["why"].append(f"not clean ({n} changed or untracked: first {st.split(chr(0))[0][3:]})")
    go = [{**r, "remove": f"git worktree remove {shell_path(r['path'])}"} for r in out_rows if not r["why"]]
    notes = []
    if lost and go:
        notes.append(f"the office knows no worktree of {', '.join(lost)}, on the clock: ask before you remove one they may "
                     "be in")
    if go and c["freeze"]["on"]:
        notes.append(f"a freeze is on (set by {c['freeze']['by']}): remove nothing until it is lifted")
    return {"main": main.as_posix(), "main_branch": mb, "removable": [{k: v for k, v in r.items() if k != "why"} for r in go],
            "held": [r for r in out_rows if r["why"]], "notes": notes}


def cmd_worktrees(a, d, now):
    """The finished worktrees, each with the line that removes it, and the others with what holds them. Reads only."""
    f = worktree_facts(d, now)
    if a.json:
        print(json.dumps(f, indent=1, ensure_ascii=False))
        return 0
    print(f"Worktrees of {f['main']}: {len(f['removable'])} finished (merged into {f['main_branch']}, clean, named by no badge on "
          f"the clock), {len(f['held'])} held")
    for r in f["removable"]:
        print(f"  {r['remove']}")
        print(f"      branch {r['branch']} at {r['head']}" + "".join(f"; {x}" for x in r["notes"]))
    if f["held"]:
        print("held:")
    for r in f["held"]:
        print(f"  {r['path']} ({r['branch'] or 'no branch'}): {'; '.join(r['why'])}")
    for x in f["notes"]:
        print(f"note: {x}")
    if f["removable"]:
        print("Nothing was removed. Run the lines in the main checkout, on the user's word: the branch stays; files git ignores "
              "(run folders, builds) go with the folder")
    return 0


def cmd_retire(a, d, now):
    """Record that the manager archived a SPENT session; refused for any other."""
    if not a.archived:
        raise Refused("retire records an archive already made: archive the session in the app first, then pass --archived")
    if not (a.words or "").strip():
        raise Refused("--words is required: the user's word that allowed archiving this session, quoted")
    state, _ = safe_state()
    key = load_key(d)
    with locked(d):
        mgr = manager_of(key, read_roster(d), a.by, crew(d, now))
        f = rotate_facts(d, state, now, only=a.id)
        row = next((r for r in f["rows"] if r["id"] == a.id), None)
        if row is None:
            raise Refused(f"{a.id} is not on the rotation list: it has no session recorded, a newer badge holds its "
                          f"session, or its session is already retired (`{tool()} rotate --by ...`)")
        if row["word"] != "SPENT":
            raise Refused(f"{a.id} reads {row['word']} on the rotation list, not SPENT: {'; '.join(row['why'])}. Only a "
                          "SPENT session is retired")
        append_event(d, {"at": now, "id": mgr["id"], "ev": "retire", "for": a.id, "session": row["session"],
                         "branch": row.get("branch"), "tip": row.get("tip"), "worktree": row.get("worktree"),
                         "words": a.words.strip(), "archived": True})
    print(f"{a.id}'s session {row['session']} recorded as archived by {mgr['id']} at {hhmm(now, now)}"
          + (f"; branch {row['branch']} at {row['tip']}" if row.get("branch") else "")
          + f"; the user's word: \"{a.words.strip()}\". assign refuses this session for a new badge from now on")
    return 0


def free_path(p):
    """`p` when no file is there, else the first of <stem>-2, <stem>-3, ... that is free: nothing is overwritten."""
    if not p.exists():
        return p
    n = 2
    while p.with_name(f"{p.stem}-{n}{p.suffix}").exists():
        n += 1
    return p.with_name(f"{p.stem}-{n}{p.suffix}")


def cmd_handoff(a, d, now):
    """Write the next manager's hand-off brief as Markdown: what the office and the state know, and three sections
    the manager fills by hand. Never overwrites: a second call writes <name>-2."""
    state, missing = safe_state()
    key = load_key(d)
    c = crew(d, now)
    mgr = manager_of(key, read_roster(d), a.by, c)
    slot = mgr.get("slot") or slot_at(rota_slots(state), now)[0]
    if a.out:
        out = Path(a.out).expanduser()
        out = out if out.is_absolute() else Path.cwd() / out
        if not out.parent.is_dir():
            raise Refused(f"--out {a.out}: its folder does not exist")
    else:
        out = d / "briefs" / f"handoff-{token(slot, 12).lower()}-{local(now):%Y%m%d}.md"
    fill = lambda what: [f"_Fill by hand: {what}_", "", "- "]
    L = [f"# Hand-off brief: {slot} slot, {local(now):%Y-%m-%d %H:%M}",
         "",
         f"Written by {mgr['id']} {mgr['name']} with `office.py handoff` for the next manager. The office and the state "
         "filled what they know; the three sections at the end are the manager's to write.",
         ""]
    if missing:
        L += [f"**Missing:** {missing}", ""]
    L += ["## Now", ""]
    nw = state.get("now") if isinstance(state.get("now"), dict) else {}
    shown = [(k, str(nw.get(k) or "").strip()) for k in ("headline", "position", "tree", "plan_file")]
    L += [f"- {k.replace('_', ' ')}: {v}" for k, v in shown if v] or ["- (the state has no `now`)"]
    sh = state.get("shift") if isinstance(state.get("shift"), dict) else {}
    L += ["", f"## Shift {sh.get('id', 'none')} (crew_max {sh.get('crew_max', 'not set')})", ""]
    blocks = [b for b in sh.get("blocks") or [] if isinstance(b, dict)]
    for b in blocks:
        L.append(" ".join(str(x) for x in ("-", f"[{b.get('status') or 'pending'}]", b.get("time"),
                                           b.get("title") or "(no title)") if x)
                 + (f" (checkpoint {b['checkpoint']})" if b.get("checkpoint") else "")
                 + (f"; done when: {b['done_when']}" if b.get("done_when") else ""))
    if not blocks:
        L.append("- (the shift has no blocks)")
    on = [b for b in c["badges"] if b["on"]]
    L += ["", f"## On the clock ({len(on)})", ""]
    for b in on:
        eta = hhmm(b["eta"], now) if b.get("eta") and b["role"] not in SOLO else "none"
        where = (f"runs in {host_words(b)} and ends with that session" if b["kind"] == "WORKFLOW" else
                 f"session {b.get('session') or 'not recorded'}")
        L.append(f"- {b['id']} {b['name']}, {title_text(b)}, {b['kind'].lower()}, {where}: "
                 f"{b.get('job') or '(no job text)'}; {b['pct']}%, finish ~{eta}; {b.get('status_text') or b['status']}")
    if not on:
        L.append("- nobody")
    hired = [b for b in c["badges"] if b["status"] == "HIRED" and b["role"] not in TOP]
    if hired:
        L.append("- hired, not clocked in: " + ", ".join(f"{b['id']} {b['name']} ({title_text(b)})" for b in hired))
    L += ["", "Benches: ", "", "_Fill by hand: each bench session, its title as it reads now, and whether it is cleared._"]
    fails = open_failures(state)
    L += ["", f"## Open failures ({len(fails)})", ""]
    L += [f"- {f.get('id', '?')} {f.get('status', 'open')}, owner {f.get('owner') or 'none'}: {str(f.get('what', ''))[:200]}"
          for f in fails] or ["- none" if not missing else "- not read (no state)"]
    unfiled = unfiled_reports(state, c["reports"]) if not missing else []
    if unfiled:
        L.append("- reports not filed yet: " + ", ".join(f"R{r['seq']}" for r in unfiled))
    decs = open_decisions(state)
    L += ["", f"## Open decisions ({len(decs)})", ""]
    L += [f"- {x.get('id', '?')}" + (f" (needed before {x['needed_before']})" if x.get("needed_before") else "")
          + f": {str(x.get('question', ''))[:200]}" for x in decs] or ["- none" if not missing else "- not read (no state)"]
    L += ["", "## Freeze and counted runs", ""]
    fz = c["freeze"]
    frozen = [f"- FREEZE {freeze_text(fz, now)}"] if fz["on"] else []
    frozen += [f"- counted run in the queue of {res_name()}: {t}" for t in c["vm"]["sweeps"]]
    frozen += [f"- {bid} holds or waits for the whole of {res_name()} under a plain id: a counted run?" for bid in c["vm"].get("unmarked") or []]
    L += frozen or ["- none in force: the main checkout is open"]
    if frozen:
        L.append("- the session that started a counted run keeps it as a background job: do not stop or archive that "
                 "session, and change nothing in the main checkout until the run ends")
    L += ["", "## Journal", ""]
    try:
        import journal
        line = journal.end_shift_line(d, state, now) or "the shift journal's plan is approved: nothing waits"
    except Exception as e:  # the journal never breaks a hand-off
        line = f"the shift journal could not be read ({type(e).__name__}: {e})"
    L.append(f"- {line}")
    L += ["", "## Usage", "", f"- {usage_text(usage_facts(state, now), now)}" if not missing else "- not read (no state)"]
    L += ["", "## The user's words this slot (quoted, with the time)", ""]
    L += fill("every instruction, approval or refusal the user gave this slot, word for word, each with its time; the "
              "next manager acts on these and on nothing remembered")
    L += ["", "## Promised to the crew", ""]
    L += fill("what you told an employee it would get or when (a review, a merge, a seat, an answer), by badge id, so "
              "the next manager keeps it")
    L += ["", "## Background jobs this session started", ""]
    L += fill("each job still running in this session (a queued run, a watcher), what ends it, and that this session "
              "must not be stopped or archived until it has")
    with locked(d):
        out = free_path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
        append_event(d, {"at": now, "id": mgr["id"], "ev": "handoff", "file": out.as_posix()})
    print(out.as_posix())
    print(f"hand-off brief for the {slot} slot written by {mgr['id']}; fill its three hand-written sections and the "
          "benches line before the next manager reads it")
    if missing:
        print(f"  note: {missing}")
    return 0


def timer_slots(state):
    """The rota's slots in clock order, each with its end (the next slot's start): state.json's, else the profile's."""
    slots = clean_slots(rota_slots(state))
    return [{"id": str(s["id"]), "start": s["start"], "end": slots[(i + 1) % len(slots)]["start"]}
            for i, s in enumerate(slots)]


HANDOFF_LEAD_MIN = 40  # the hand-off timer fires this long before a slot's end


def timers_doc(state):
    skill = prof().skill("manager")
    out = [{"name": "round", "recurring": True, "every": str(prof().get("slots.round_every", "2h") or "2h"),
            "prompt": f"/{skill} status, then the round"}]
    for s in timer_slots(state):
        h, m = map(int, s["end"].split(":"))
        t = (h * 60 + m - HANDOFF_LEAD_MIN) % (24 * 60)
        out.append({"name": f"handoff-{s['id']}", "recurring": True, "at": f"{t // 60:02d}:{t % 60:02d}",
                    "prompt": f"/{skill} shift-change"})
        out.append({"name": f"start-{s['id']}", "recurring": True, "at": s["start"], "prompt": f"/{skill} start"})
    return {"timers": out}


def timers_problems(doc):
    """What is wrong with a manager-timers.json, one sentence per bad entry; [] when its shape is right."""
    if not isinstance(doc, dict) or not isinstance(doc.get("timers"), list):
        return ["the file is not {\"timers\": [...]}"]
    bad = []
    for i, t in enumerate(doc["timers"], 1):
        if not isinstance(t, dict):
            bad.append(f"entry {i}: not an object")
            continue
        why = []
        if not isinstance(t.get("name"), str) or not t["name"].strip():
            why.append("no name")
        if not isinstance(t.get("recurring"), bool):
            why.append("recurring is not true or false")
        every, at = t.get("every"), t.get("at")
        if every is None and at is None:
            why.append("neither every nor at")
        if every is not None:
            try:
                if parse_dur(every) <= 0:
                    raise Refused("zero")
            except Refused:
                why.append(f"every {every!r} is not a duration (2h, 90m)")
        if at is not None:
            m = re.fullmatch(r"(\d{2}):(\d{2})", str(at))
            if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
                why.append(f"at {at!r} is not a clock time (HH:MM)")
        if not isinstance(t.get("prompt"), str) or not t["prompt"].strip():
            why.append("no prompt")
        if why:
            bad.append(f"entry {i} ({t.get('name') if isinstance(t.get('name'), str) and t['name'].strip() else 'unnamed'}): "
                       + ", ".join(why))
    return bad


def cmd_timers(a, d, now):
    """timers init | show: the list of the manager's timers, as a file. The tool creates no timer itself."""
    f = d / TIMERS_FILE
    said = "this tool creates no timer: the manager creates them in its session: this file is the list"
    if a.action == "init":
        if not a.by:
            raise Refused("timers init is the manager's: give --by \"<the manager's line>\"")
        state, missing = safe_state()
        with locked(d):
            mgr = manager_of(load_key(d), read_roster(d), a.by, crew(d, now))
            if f.exists():
                print(f"{f.as_posix()} is already there: nothing written (`{tool()} timers show` prints and checks it; "
                      "edit it by hand, or remove it and run init again)")
                return 0
            doc = timers_doc(state)
            f.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            append_event(d, {"at": now, "id": mgr["id"], "ev": "timers", "file": f.as_posix(), "n": len(doc["timers"])})
        rota = state.get("rota") if isinstance(state.get("rota"), dict) else {}
        print(f"wrote {f.as_posix()}: {len(doc['timers'])} timers from the rota's slots ("
              + ("the state's" if rota.get("slots") else "the profile's: there is no state file" if missing
                 else "the profile's: the state names none") + ")")
        for t in doc["timers"]:
            print(f"    {t['name']}: {'every ' + t['every'] if t.get('every') else 'at ' + t['at']}, "
                  f"{'recurring' if t['recurring'] else 'once'}: {t['prompt']}")
        print(said)
        return 0
    if not f.exists():
        print(f"no {TIMERS_FILE} in the office ({f.as_posix()}): `{tool()} timers init --by \"<the manager's line>\"` "
              "writes it")
        return 1
    try:
        doc = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"{f.as_posix()} cannot be read ({type(e).__name__}: {e})")
        return 1
    bad = timers_problems(doc)
    print(f"{f.as_posix()}:")
    for t in (doc.get("timers") if isinstance(doc, dict) and isinstance(doc.get("timers"), list) else []):
        if isinstance(t, dict):
            when = f"every {t['every']}" if t.get("every") is not None else f"at {t.get('at')}"
            print(f"    {t.get('name')}: {when}, {'recurring' if t.get('recurring') is True else 'once'}: {t.get('prompt')}")
    for b in bad:
        print(f"  BAD {b}")
    print("  each entry needs: name, recurring (true or false), every (a duration) or at (HH:MM), prompt" if bad else
          f"  {len(doc['timers'])} timers, the shape is right")
    print(said)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(part_main("office_round.py", __doc__))
