#!/usr/bin/env python3
"""The badge and the clock as commands: found, gm, appoint, clock-in, progress, fail, clock-out, the roster, me,
runs, end-shift, verify, badge, host and the time clock's archive.

A part of office.py, not a command.
"""
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

from office_core import (
    APPOINT_LEAD_S, CLOCK_FILE, CLOSED, CLOSED_REMEDY, HOSTED, RESULTS, ROOT, SLOT_PICK_LEAD_S, SOLO, TOP, Refused,
    ago, append_event, archivable, check_running, clean_slots, clock, clock_note, crew, day_start, freeze_text,
    git, git_identity, has_resource, headcount, hhmm, holders, host_text, host_words, limit_s, load_key, local, locked,
    main_branch, main_checkout, manager_of, manager_slot, mint, named_slot, now_ts, office_dir, parse_eta,
    part_main, plate, prof, read_events, read_roster, read_state, replace_bytes, res_name, rota_slots,
    rq_start_text, safe_state, sane_time, shift_facts, slot_at, state_file, tool, verify_line, write_roster)
from office_brief import brief, effort_of, model_of, title_text, workflow_text
from office_hire import cli_session_warning
from office_handin import reviews_since


def cmd_found(a, d, now):
    """Mint the one founder badge. The founder writes the roadmap and the profile and audits the work; it is outside
    the headcount and hires no one, so its badge is only a clock: in, progress, out."""
    key = load_key(d)
    state = read_state()
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        old = next((b for b in c["badges"] if b["id"] == roster.get("founder")), None)
        if old and old["on"] and not a.relieve:
            raise Refused(f"{old['id']} ({old['name']}) is the founder and on the clock, heard {hhmm(old['heard'], now)}. "
                          "There is one founder: ask the user before relieving it (found --relieve).")
        taken = holders(c, a.session, (old["id"],) if old else ())
        if taken:
            raise Refused(f"session {a.session} already holds {taken[0]['id']} ({taken[0]['name']}); one badge per session")
        if old and old["on"]:
            append_event(d, {"at": now, "id": old["id"], "ev": "out", "result": "relieved",
                             "note": f"relieved by a new founder badge ({a.name})"})
        if old:
            roster["badges"][old["id"]]["revoked"] = now
            roster["badges"][old["id"]]["revoked_why"] = f"a new founder badge was minted ({a.name})"
        rec = mint(key, roster, prefix="FDR", name=a.name, role="FOUNDER", kind="SESSION", state=state, now=now,
                   job="found the project: the roadmap, the profile, audits, pushes and decisions", eta_s=0, by=None)
        if a.session:
            rec["session"] = a.session
        roster["founder"] = rec["id"]
        write_roster(d, roster)
    plate(d, rec)
    cmd = tool()
    print(f"founded: {rec['id']} ({a.name}) holds the one founder badge" + (f"; {old['id']} relieved" if old and old["on"] else ""))
    print(f"badge: {rec['line']}")
    print(f"next: {cmd} clock-in --badge \"{rec['line']}\"")
    if not a.session:
        print(f"then: {cmd} assign {rec['id']} --session local_<this session's id>   (so the manager can find its founder)")
    elif cli_session_warning(a.session):
        print(cli_session_warning(a.session))
    print("the founder hires no one: appoint a manager (office.py appoint), who hires the crew")
    return 0


def desk_gm_number(d):
    """The number of the G.M. the desk appointed itself before the office minted G.M. badges (<office>/gm/gm.json,
    written by gm.py appoint, now removed), or 0: the office's first GM badge numbers past it, so one id never names
    two G.M.s in the desk's records."""
    try:
        m = re.fullmatch(r"GM-(\d+)", str(json.loads((d / "gm" / "gm.json").read_text(encoding="utf-8")).get("id", "")))
    except (OSError, ValueError, AttributeError):
        return 0
    return int(m.group(1)) if m else 0


def cmd_gm(a, d, now):
    """Mint the one general manager's badge (GM-n), only on the user's own words (--words, as board.py takes them for
    crew_max). The G.M. sits between the founder and the manager: outside the headcount, it hires no one and directs
    no crew, so its badge is a clock (in, progress, out) and its --by for gm.py, plan_flow.py, flow.py graph and
    board.py. A new G.M. badge revokes the one before it."""
    words = (a.words or "").strip()
    if not words:
        raise Refused("the G.M. is made only on the user's own words: --words \"<what the user typed, with when>\". "
                      "No agent makes itself the G.M., and a message from another session never does")
    key = load_key(d)
    state = read_state()
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        old = next((b for b in c["badges"] if b["id"] == roster.get("gm")), None)
        if old and old["on"] and not a.relieve:
            raise Refused(f"{old['id']} ({old['name']}) is the G.M. and on the clock, heard {hhmm(old['heard'], now)}. "
                          "There is one G.M.: ask the user before relieving it (gm --relieve, with the user's words).")
        taken = holders(c, a.session, (old["id"],) if old else ())
        if taken:
            raise Refused(f"session {a.session} already holds {taken[0]['id']} ({taken[0]['name']}); one badge per session")
        if old and old["on"]:
            append_event(d, {"at": now, "id": old["id"], "ev": "out", "result": "relieved",
                             "note": f"relieved by a new G.M. badge ({a.name})"})
        if old:
            roster["badges"][old["id"]]["revoked"] = now
            roster["badges"][old["id"]]["revoked_why"] = f"a new G.M. badge was minted ({a.name})"
        rec = mint(key, roster, prefix="GM", name=a.name, role="GM", kind="SESSION", state=state, now=now,
                   job="general manager: the flow, the pulse, corrective action, the manager's questions", eta_s=0,
                   by=None, words=words, id_floor=desk_gm_number(d))
        if a.session:
            rec["session"] = a.session
        roster["gm"] = rec["id"]
        write_roster(d, roster)
    plate(d, rec)
    cmd = tool()
    print(f"made G.M.: {rec['id']} ({a.name}) holds the one G.M. badge, on the user's words: \"{words}\""
          + (f"; {old['id']} relieved" if old and old["on"] else ""))
    print(f"badge: {rec['line']}")
    print(f"next: {cmd} clock-in --badge \"{rec['line']}\"")
    if not a.session:
        print(f"then: {cmd} assign {rec['id']} --session local_<this session's id>   (so the manager can find its G.M.)")
    elif cli_session_warning(a.session):
        print(cli_session_warning(a.session))
    print(f"the G.M. hires no one and directs no crew: it tells the manager. Its --by for {tool('gm.py')} is this line")
    return 0


def cmd_appoint(a, d, now):
    key = load_key(d)
    state = read_state()
    identity = git_identity(main_checkout())
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        old = next((b for b in c["badges"] if b["id"] == roster.get("manager")), None)
        if old and old["on"] and old["status"] == "UP" and not a.relieve:
            raise Refused(f"{old['id']} ({old['name']}) is the manager and on the clock, heard {hhmm(old['heard'], now)}. "
                          "There is one manager: ask the user before relieving it (appoint --relieve).")
        # every refusal (the slot checks below too) comes before the old manager is clocked out or revoked.
        # A manager's finish is its slot's end; appointed just before a boundary, its slot is the next one, unless
        # --this-slot keeps the current one (re-appointing this slot's manager, whose rota `ends` then still reads)
        slots = rota_slots(state)
        here = slot_at(slots, now)
        picked = {}
        if a.slot:
            # a re-badge in the last hour before a slot names that slot; its finish is that slot's end
            chosen = named_slot(slots, a.slot.lower(), now)
            if chosen is None:
                raise Refused(f"--slot {a.slot}: the rota's slots are "
                              + ", ".join(s["id"] for s in clean_slots(slots)))
            if chosen[0] != here[0] and not (chosen[1] == here[2] and here[2] - now <= SLOT_PICK_LEAD_S):
                # only the slot now, or the next one in the last hour before it starts
                raise Refused(f"--slot {a.slot}: name the slot now ({here[0]}) or, in the last "
                              f"{SLOT_PICK_LEAD_S // 60} min before it starts, the next one; the {chosen[0]} slot "
                              f"starts at {local(chosen[1]):%H:%M}")
            mslot, _, slot_end = chosen
            if chosen[0] != here[0]:
                # the badge keeps the start of the slot it named, so badge_slot and hire_slot read that slot from
                # the appointment on, not only within APPOINT_LEAD_S of its start
                picked = {"slot_start": chosen[1]}
        else:
            mslot, _, slot_end = here if a.this_slot else manager_slot(slots, now)
        taken = holders(c, a.session, (old["id"],) if old else ())
        if taken:
            raise Refused(f"session {a.session} already holds {taken[0]['id']} ({taken[0]['name']}); one badge per session")
        if old and old["on"]:
            append_event(d, {"at": now, "id": old["id"], "ev": "out", "result": "relieved",
                             "note": f"relieved by a new appointment ({a.name})"})
        if old:
            roster["badges"][old["id"]]["revoked"] = now
            roster["badges"][old["id"]]["revoked_why"] = f"a new manager was appointed ({a.name})"
        rec = mint(key, roster, prefix="MGR", name=a.name, role="MANAGER", kind="SESSION", state=state, now=now, slot=mslot,
                   job="manage the slot: rota, crew, checkpoints, failures, the map", eta_s=int(slot_end - now), by=None,
                   **picked, **({"git_identity": identity} if identity else {}))
        if a.session:
            rec["session"] = a.session
        roster["manager"] = rec["id"]
        write_roster(d, roster)
    plate(d, rec)
    cmd = tool()
    print(f"appointed {rec['id']} ({a.name}) as the one manager" + (f"; {old['id']} relieved" if old and old["on"] else ""))
    if mslot != here[0] and not a.slot:
        print(f"note: appointed for the {mslot} slot (within {APPOINT_LEAD_S // 60} min of its start); "
              f"use --this-slot to keep the {here[0]} slot")
    print(f"badge: {rec['line']}")
    print(f"next: {cmd} clock-in --badge \"{rec['line']}\"")
    if not a.session:
        print(f"then: {cmd} assign {rec['id']} --session local_<this session's id>   (so the crew can find its manager)")
    elif cli_session_warning(a.session):
        print(cli_session_warning(a.session))
    carry = [b for b in c["badges"] if b["role"] not in TOP and b["on"]]
    if carry:
        # a brief's "message your manager" goes stale at every change of manager: tell each one
        print(f"tell the crew still on the clock that {rec['id']} is the manager now (one message each):")
        for b in carry:
            print(f"    {b['id']} {b['name']}: {b.get('session') or 'no session recorded'}")
    sweeps = c["vm"]["sweeps"]
    if sweeps:
        print(f"a counted sweep or run is in the queue of {res_name()} ({', '.join(sweeps)}): it is a background job of "
              "the session that started it. Do not stop or archive that session, and change nothing in the main "
              "checkout until it ends.")
    if c["freeze"]["on"]:
        print(f"the main checkout is frozen {freeze_text(c['freeze'], now)}. Change nothing there until the run it "
              f"covers has ended and its records are committed; then lift it: {cmd} freeze off --by \"<your line>\"")
    return 0


def cmd_clock_in(a, d, now):
    key = load_key(d)
    with locked(d):
        roster = read_roster(d)
        rec = verify_line(key, roster, a.badge)
        me = next(b for b in crew(d, now)["badges"] if b["id"] == rec["id"])
        if me["on"]:
            raise Refused(f"{rec['id']} is already on the clock (in at {hhmm(me['in_at'], now)})")
        if me["result"] in CLOSED:  # a finished job's badge stays closed; partial or failed can come back
            raise Refused(f"{rec['id']} clocked out as {me['result']}: that badge is closed and cannot clock in again. "
                          + CLOSED_REMEDY.get(rec["role"], CLOSED_REMEDY[None]))
        append_event(d, {"at": now, "id": rec["id"], "ev": "in"})
    print(f"{rec['id']} {rec['name']} clocked in at {hhmm(now, now)}"
          + ("" if rec["role"] in SOLO else f"; approximate finish {hhmm(sane_time(now + (rec.get('eta_s') or 0)), now)}"))
    return 0


def punch(a, d, now, ev, **fields):
    key = load_key(d)
    with locked(d):
        roster = read_roster(d)
        rec = verify_line(key, roster, a.badge)
        e = append_event(d, {"at": now, "id": rec["id"], "ev": ev, **{k: v for k, v in fields.items() if v not in (None, "", [])}})
    return rec, e


def cmd_progress(a, d, now):
    if not 0 <= a.pct <= 100:
        raise Refused("--pct is 0 to 100")
    eta = parse_eta(a.eta, now) if a.eta else None
    wait_on = (a.waiting_on or "").strip() or None
    if wait_on and not re.fullmatch(r"[A-Za-z0-9._-]+", wait_on):
        raise Refused("--waiting-on is one badge id or queue id (EMP-07, MGR-3-counted)")
    run = None
    if a.run:  # a run folder lies in its builder's worktree; the roster carries its absolute path
        p = Path(a.run).expanduser()
        p = p if p.is_absolute() else Path.cwd() / p
        if not p.is_dir():
            raise Refused(f"--run {a.run!r}: no such folder ({p.as_posix()}); give the run folder itself, from your worktree")
        run = p.resolve().as_posix()
    rec, _ = punch(a, d, now, "progress", pct=a.pct, eta=eta, note=a.note, waiting_on=wait_on, run=run)
    print(f"{rec['id']} at {a.pct}%" + (f", approximate finish {hhmm(eta, now)}" if eta else "") +
          (f"; waits on {wait_on}: not STALE or OVERDUE while its job holds a seat or waits in the queue "
           "(post again without --waiting-on when the wait ends)" if wait_on else "") +
          (f"; run folder on the roster: {run}" if run else ""))
    return 0


def cmd_me(a, d, now):
    """An employee's own record, read-only: after a clear, a compaction or a re-badge the session
    reads its brief here instead of rebuilding it from memory."""
    key = load_key(d)
    roster = read_roster(d)
    rec = verify_line(key, roster, a.badge)
    state, missing = safe_state()
    c = crew(d, now)
    me = next(b for b in c["badges"] if b["id"] == rec["id"])
    mgr = next((b for b in c["badges"] if b["id"] == c["manager"]), None)
    eta = f"finish ~{hhmm(me['eta'], now)}" if me.get("eta") else "no estimate"
    print(f"{rec['id']} {rec['name']} ({title_text(rec)}, {rec['kind'].lower()}): {me['status']} {me['pct']}% {eta}; "
          f"last heard {hhmm(me['heard'], now)}; session {rec.get('session') or 'not recorded'}")
    if missing and state_file().exists():
        print(f"note: {missing}")
    if rec["kind"] == "WORKFLOW":
        print(f"your run: {workflow_text(rec)}; it runs in {host_words(rec)} and ends with that session")
    if rec["kind"] == "TEMP":
        print(f"your host: {host_words(rec)} (the session you work in; `office.py host {rec['id']}` says how it is known)")
    m_id, m_from = model_of(rec)
    if m_id:
        print(f"your model: {m_id} ({m_from})")
    e_level, e_from = effort_of(rec)
    if e_level:
        print(f"your effort: {e_level} ({e_from})")
    if mgr:
        print(f"manager on the clock: {mgr['id']} {mgr['name']} ({mgr['status']}), session {mgr.get('session') or 'not recorded'}"
              + (f"; you were hired by {rec['by']}" if rec.get("by") and rec["by"] != mgr["id"] else ""))
    else:
        print("manager on the clock: none appointed")
    rc, top = git(["rev-parse", "--show-toplevel"])  # the branch this session is on, from its cwd
    _, br = git(["rev-parse", "--abbrev-ref", "HEAD"]) if rc == 0 else (None, "")
    print(f"your branch here: {br.strip()} in {top.strip()} (report this name)" if rc == 0
          else f"your branch here: none ({Path.cwd().as_posix()} is not a git checkout)")
    mb = main_branch()
    # a session in the main checkout is never told to work on the main branch; the manager, the founder and the G.M.
    # work there by their office, so the line is for every other badge
    if rc == 0 and br.strip() == mb and rec.get("role") not in TOP and rec["kind"] != "WORKFLOW":
        print(f"  you are on {mb}: never commit here. Cut {prof().get('git.branch_prefix', 'claude/')}<job> (from {mb}, or "
              "the sha your brief names) in your own worktree, as the brief's branch line says")
    ins = [e["at"] for e in read_events(d) if e["ev"] == "in" and e["id"] == rec["id"]]
    if ins:  # a review that lands mid-job is read before the hand-in
        keys, hits = reviews_since(rec, ins[-1], None if rc == 0 else main_checkout())
        since = f"since your clock-in ({hhmm(ins[-1], now)})"
        if hits:
            print(f"reviews merged to {mb} {since} that name {', '.join(keys)}; read each before you hand in:")
            for p, named in hits:
                print(f"    {p} ({', '.join(named)})")
        elif hits is not None and keys:
            print(f"no review merged to {mb} {since} names {', '.join(keys)}")
    rq, res = c["vm"], res_name()
    fz = c["freeze"]
    if fz["on"]:  # the manager's own freeze, with or without a queue
        print(f"FREEZE: the main checkout is frozen {freeze_text(fz, now)}. Change nothing in the main checkout, "
              "tracked or not; commit only in your worktree")
    elif not has_resource():
        print("no freeze on the main checkout")
    if not has_resource():
        pass  # no shared resource in the profile: no queue, so no queue lines
    elif rq["sweeps"]:
        print(f"FREEZE: a counted sweep or run is in the queue of {res} ({', '.join(rq['sweeps'])}): change nothing in "
              "the main checkout, tracked or not; commit only in your worktree")
    elif rq.get("unmarked"):
        print(f"freeze? {', '.join(rq['unmarked'])} holds or waits for the whole of {res} under a plain id; if it is a "
              "counted run, the main checkout is frozen: ask the manager before any commit there")
    else:
        print(f"no counted run in the queue of {res}")
    if not has_resource():
        pass
    elif me.get("vm"):
        est = rq_start_text(me, now)
        wait = ("wait for it in your turn: your turn's end ends your run" if rec["kind"] == "TEMP" else
                "Its end wakes you: end your turn instead of polling")
        print(f"your queued job: {me['vm']}" + (f"; {est}. {wait[0].upper() + wait[1:]}" if est else ""))
    else:
        print("your queued job: none queued or running")
    if me.get("run"):
        print(f"your last posted run folder: {me['run']}")
    amends = [e for e in read_events(d) if e["ev"] == "amend" and e.get("for") == rec["id"]]
    for e in amends:
        print(f"amended {hhmm(e['at'], now)} by {e['id']}: " + "; ".join(f"{k} was {str(v)[:80]!r}" for k, v in (e.get("was") or {}).items()))
    hi = [e for e in read_events(d) if e["ev"] == "handin" and e.get("for", e["id"]) == rec["id"]]
    if hi:
        print(f"last hand-in check: {'READY' if hi[-1].get('ok') else 'NOT READY'} at {hhmm(hi[-1]['at'], now)} ({hi[-1].get('tip')})")
    if rec["role"] == "FOUNDER":
        print(f"\na founder has no brief: the {prof().skill('founder')} skill is its guide. It hires no one; the manager does")
        return 0
    if rec["role"] == "GM":
        print(f"\nthe G.M. has no brief: the {prof().skill('gm')} skill is its guide, and this line is its --by for "
              f"{tool('gm.py')}. It hires no one and directs no crew; it tells the manager"
              + (f". Made on the user's words: \"{rec['words']}\"" if rec.get("words") else ""))
        return 0
    print("\n--- your brief as the roster has it now ---")
    print(brief(rec, mgr or {"id": rec.get("by") or "the manager"}, state))
    return 0


def cmd_runs(a, d, now):
    rows = [e for e in read_events(d) if e["ev"] == "progress" and e.get("run") and (not a.id or e["id"] == a.id)]
    seen, out = set(), []
    for e in reversed(rows):
        if e["run"] not in seen:
            seen.add(e["run"])
            out.append(e)
    if not out:
        print("no run folder posted" + (f" by {a.id}" if a.id else "") + " (office.py progress --run <folder>)")
        return 0
    for e in out[:25]:
        gone = "" if Path(e["run"]).is_dir() else "  (GONE)"
        print(f"{e['id']} {hhmm(e['at'], now)}  {e['run']}{gone}" + (f"  \"{e['note']}\"" if e.get("note") else ""))
    return 0


def cmd_fail(a, d, now):
    rec, e = punch(a, d, now, "fail", what=a.what, lane=a.lane, run_id=a.run_id, verdict=a.verdict, plan=a.plan)
    print(f"reported R{e['seq']} by {rec['id']}: {a.what}")
    return 0


def cmd_clock_out(a, d, now):
    if a.result not in RESULTS:
        raise Refused(f"--result is one of {', '.join(RESULTS)}")
    commits = [x.strip() for x in (a.commits or "").split(",") if x.strip()]
    key = load_key(d)
    if not a.by:
        # a sha the repo does not hold sends the manager looking for a commit that is not there. Checked before the
        # office lock is taken; git failing to run at all (None) is not the employee's error.
        ghost = [s for s in commits if git(["rev-parse", "--verify", "--quiet", s + "^{commit}"], prof().root)[0] == 1]
        if ghost:
            raise Refused(f"--commits names {', '.join(ghost)}, which this repo does not hold (or a short sha is "
                          "ambiguous: give more digits): read each sha from its commit's own output "
                          "(git log -1 --format=%h), then clock out again")
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        if a.by:
            mgr = manager_of(key, roster, a.by, c)
            if not a.id:
                raise Refused("the manager clocks someone out with --id")
            rec = roster["badges"].get(a.id)
            if not rec:
                raise Refused(f"no badge {a.id}")
            if rec["role"] == "FOUNDER":
                raise Refused(f"{a.id} is the founder's badge: the manager does not clock the founder out "
                              "(the founder clocks out itself, or `found --relieve` replaces the badge)")
            if rec["role"] == "GM":
                raise Refused(f"{a.id} is the G.M.'s badge: the manager does not clock the G.M. out "
                              "(the G.M. clocks out itself, or `gm --relieve` on the user's words replaces the badge)")
            note = f"clocked out by {mgr['id']}" + (f": {a.note}" if a.note else "")
        else:
            rec = verify_line(key, roster, a.badge)
            note = a.note
        if commits and rec["kind"] == "WORKFLOW":
            raise Refused(f"--commits: {rec['id']} is a workflow and commits nothing. Clock it out without; a commit belongs to "
                          "the badge that made it")
        me = next(b for b in c["badges"] if b["id"] == rec["id"])
        # a badge marked lost whose own agent clocks out was alive after all: its result is taken and recorded
        back = not a.by and not me["on"] and me["result"] == "lost"
        if not me["on"] and me["status"] != "HIRED" and not back:
            raise Refused(f"{rec['id']} is not on the clock")
        if back:
            note = f"after lost at {hhmm(me['out_at'], now)}" + (f": {note}" if note else "")
        append_event(d, {"at": now, "id": rec["id"], "ev": "out", "result": a.result,
                         **({"note": note} if note else {}), **({"commits": commits} if commits else {})})
    print(f"{rec['id']} {rec['name']} clocked out at {hhmm(now, now)}: {a.result} ({me['hours']:.1f} h)")
    if (not a.by and rec["role"] == "BUILDER" and a.result in ("done", "partial")
            and not any(e["ev"] == "handin" and e.get("for", e["id"]) == rec["id"] for e in read_events(d))):
        print("  note: no hand-in check on record for this badge (office.py handin, run in your worktree); the manager "
              "will run the same checks before the merge")
    if (rec["kind"] == "WORKFLOW" and a.result in ("done", "partial")
            and not any(e["ev"] == "handin" and e.get("for", e["id"]) == rec["id"] for e in read_events(d))):
        print(f"  note: no hand-in on record for this run, so what it found and did not cover is nowhere: `{tool()} handin "
              "--badge ... --file REPORT.md` still takes it")
    return 0


def cmd_roster(a, d, now):
    state, missing = safe_state()
    c = crew(d, now)
    if a.json:
        print(json.dumps(c, indent=1, ensure_ascii=False))
        return 0
    shift_id, crew_max = shift_facts(state)
    slot, s0, s1 = slot_at(rota_slots(state), now)
    hc = headcount(c)
    print(f"Crew office {d.as_posix()} at {local(now):%Y-%m-%d %H:%M}")
    for n in (missing if state_file().exists() else "", clock_note(d)):
        if n:
            print(f"  note: {n}")
    print(f"  slot {slot} {hhmm(s0, now)}-{hhmm(s1, now)}; shift {shift_id}; crew {len(hc)} of {crew_max if crew_max is not None else '(no crew_max)'}")
    fdr = next((b for b in c["badges"] if b["id"] == c.get("founder")), None)
    if fdr:  # outside the headcount, on its own line above the manager; a project may run with none
        print(f"  founder {fdr['id']} {fdr['name']}: {fdr['status']}" +
              (f", in {hhmm(fdr['in_at'], now)}, heard {hhmm(fdr['heard'], now)}, {fdr['pct']}%" if fdr["on"] else "") +
              f"; session {fdr.get('session') or 'not recorded'}" + (f"; \"{fdr['note']}\"" if fdr["on"] and fdr["note"] else ""))
    gm = next((b for b in c["badges"] if b["id"] == c.get("gm")), None)
    if gm:  # the general manager: outside the headcount, between the founder and the manager; a project may have none
        print(f"  G.M. {gm['id']} {gm['name']}: {gm['status']}" +
              (f", in {hhmm(gm['in_at'], now)}, heard {hhmm(gm['heard'], now)}, {gm['pct']}%" if gm["on"] else "") +
              f"; session {gm.get('session') or 'not recorded (office.py assign ' + gm['id'] + ' --session local_...)'}"
              + (f"; \"{gm['note']}\"" if gm["on"] and gm["note"] else ""))
    mgr =next((b for b in c["badges"] if b["id"] == c["manager"]), None)
    if mgr:
        print(f"  manager {mgr['id']} {mgr['name']}: {mgr['status']}" +
              (f", in {hhmm(mgr['in_at'], now)}, heard {hhmm(mgr['heard'], now)}" if mgr["on"] else "") +
              f"; session {mgr.get('session') or 'not recorded (office.py assign ' + mgr['id'] + ' --session local_...)'}")
        if mgr["on"]:
            print(f"      (UP means a punch inside {ago(limit_s('manager_stale_min')).replace('.0 h', ' h')}, not that the session is running: "
                  "check the session itself)")
    else:
        print("  manager: none appointed")
    rows = [b for b in c["badges"] if b["role"] not in TOP]
    on = [b for b in rows if b["on"]]
    res = res_name()
    print(f"  on the clock ({len(on)}):")
    for b in on:
        eta = f"finish ~{hhmm(b['eta'], now)} ({'in ' + ago(b['eta'] - now) if b['eta'] >= now else ago(now - b['eta']) + ' late'})" if b["eta"] else "no estimate"
        sess = f" {b['session']}" if b.get("session") else ""
        print(f"    {b['id']} {b['name']}{host_text(b)} {title_text(b)} {b['kind'].lower()}{sess}: {b.get('status_text') or b['status']} {b['pct']}% {eta}; "
              f"heard {hhmm(b['heard'], now)}" + (f"; {res}: {b['vm']}" if b.get("vm") else "") +
              (f"; \"{b['note']}\"" if b["note"] else ""))
        print(f"        job: {b.get('job', '')}")
        if workflow_text(b):
            print(f"        workflow: {workflow_text(b)}")
        if rq_start_text(b, now):  # the short form: `me` prints the conditions
            print(f"        queue {rq_start_text(b, now).split(' if every job')[0]}"
                  + ("" if b.get("vm_start_why") else " (an estimate, not a bound)"))
        if b.get("run"):
            print(f"        run: {b['run']}")
    hired = [b for b in rows if b["status"] == "HIRED"]
    if hired:
        print(f"  hired, not clocked in ({len(hired)}): " + ", ".join(f"{b['id']} {b['name']} (issued {hhmm(b['issued'], now)})" for b in hired))
    done = [b for b in rows if b["status"] == "OUT" and b["out_at"] and b["out_at"] >= s0]
    if done:
        print(f"  clocked out this slot ({len(done)}):")
        for b in done:
            print(f"    {b['id']} {b['name']}{host_text(b)} {title_text(b)}: {b['result']} at {hhmm(b['out_at'], now)}, {b['hours']:.1f} h")
    rq = c["vm"]
    fz = c["freeze"]
    if fz["on"]:
        print(f"  FREEZE {freeze_text(fz, now)}. Change nothing in the main checkout, tracked or untracked, until the "
              f"manager lifts it ({tool()} freeze off)")
    if check_running(now=now):
        print(f"  CHECK RUNNING: {check_running(now=now)}")
    if rq["holds"] or rq["queue"]:
        print(f"  {res} (a running job is a hold, not a queue entry: check here before telling anyone to re-queue):")
        for h in rq["holds"]:
            print(f"    seat {h['lane']}: {h['id']} since {hhmm(h['since'], now)} ({int((now - h['since']) // 60)} of "
                  f"{int(h['max'] // 60)} min{', OVERDUE' if h['overdue'] else ''}{', ALL SEATS' if h['all'] else ''}): {h['job']}")
        for i, e in enumerate(rq["queue"], 1):
            print(f"    waiting {i}. {e['id']} prio {e['prio']} since {hhmm(e['at'], now)}{' (every seat)' if e['all'] else ''}: {e['job']}")
    if rq["sweeps"]:
        print(f"  COUNTED SWEEP or run in the queue ({', '.join(rq['sweeps'])}): change nothing in the main checkout, "
              "tracked or untracked, until it ends and its records are committed (no commits, no report drafts, no map rebuild)")
    if rq.get("unmarked"):
        print(f"  COUNTED? {', '.join(rq['unmarked'])} holds or waits at prio 0 or for every seat under a plain id, which the "
              "guard cannot see: if it is a counted run, freeze the main checkout by hand until it ends (queue the next "
              "one as <badge>-counted-<lane>)")
    if rq.get("dev"):
        print(f"  dev, not counted: {', '.join(rq['dev'])}")
    print(f"  failure reports: {len(c['reports'])} in the time clock (R<seq>; the map shows the untriaged ones)")
    return 0


def end_shift_checks(timeout=90):
    """the read-only checks a hand-off forgets, run at end-shift in this checkout: the chart tools' selftests, then the
    project's own (the profile's commands.end_shift, each a command line). One NOTE line for each that has a problem now
    (a non-zero exit, 'N problems' with N > 0, a time-out); a chart tool that is not here is skipped."""
    tools = prof().local("tools")
    notes = []
    checks = [(f"{t} selftest", [sys.executable, str(tools / t), "selftest"], False)
              for t in ("flow.py", "plan_flow.py") if (tools / t).is_file()]
    checks += [(str(line), str(line), True) for line in prof().get("commands.end_shift") or [] if str(line).strip()]
    for label, cmd, shell in checks:
        try:
            r = subprocess.run(cmd, shell=shell, cwd=str(ROOT), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=timeout)
            out = (r.stdout + r.stderr).strip()
            bad = r.returncode != 0 or re.search(r"\b[1-9]\d* problems?\b", out)
            said = next((ln.strip() for ln in out.splitlines() if re.search(r"\b[1-9]\d* problems?\b|behind|FAIL", ln)),
                        out.splitlines()[-1].strip() if out else "no output")
            why = f"exit {r.returncode}: {said[:200]}"
        except (OSError, subprocess.SubprocessError) as e:
            bad, why = True, f"could not run ({type(e).__name__}: {e})"[:200]
        if bad:
            notes.append(f"NOTE: {label} has a problem now ({why}); run it, and say so in the hand-off")
    return notes


def cmd_end_shift(a, d, now):
    key = load_key(d)
    state = read_state()
    slot, s0, s1 = slot_at(rota_slots(state), now)
    if a.out and not Path(a.out).resolve().parent.is_dir():
        # checked before any event is written, so a bad --out never leaves a half-done end-shift to repeat
        raise Refused(f"--out {a.out}: its folder does not exist")
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        mgr = manager_of(key, roster, a.by, c)
        # a temp on the clock carries over to the next manager, a silent one too (an agent deep in a long check
        # posts nothing for an hour and still works); only --lose-temps clocks those out. One never clocked in is lost.
        # A workflow still going is treated the same way.
        temps = [b for b in c["badges"] if b["kind"] in HOSTED and (b["status"] == "HIRED" or a.lose_temps and b["on"])]
        for b in temps:
            append_event(d, {"at": now, "id": b["id"], "ev": "out", "result": "lost", "note": f"still in at {mgr['id']}'s end-shift"})
        append_event(d, {"at": now, "id": mgr["id"], "ev": "shift-end", "note": f"slot {slot}, shift {shift_facts(state)[0]}"})
    c = crew(d, now)
    worked = [b for b in c["badges"] if b["role"] not in TOP and (b["on"] or (b["out_at"] or 0) >= s0 or b["issued"] >= s0)]
    print(f"end of slot {slot} ({hhmm(s0, now)}-{hhmm(s1, now)}) by {mgr['id']}; temps and workflows clocked out: {', '.join(b['id'] for b in temps) or 'none'}")
    carry = [b for b in worked if b["on"]]
    if carry:
        print("  still on the clock (they carry over to the next slot's manager): " + ", ".join(
            f"{b['id']} {b['name']} {b['pct']}%" + (f" {b['status']}, host {host_words(b)}" if b["status"] != "UP" else "")
            for b in carry))
    for b in carry:
        if b["kind"] == "WORKFLOW":
            print(f"  {b['id']} is a workflow still going in {host_words(b)}: it ends with that session, and no other can take it "
                  "up. Keep the session open until it hands in, or clock it out as lost, and say which in the hand-off")
    summary = [f"{b['id']} {b['name']} ({b['role'].lower()}{', ' + b['session'] if b.get('session') else ''}): "
               f"{b['result'] or ('on the clock ' + str(b['pct']) + '%')}, {b['hours']:.1f} h" for b in worked]
    print("  the log entry's crew field:")
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    if a.out:
        # the hand-off script reads the crew list from this file, not from a hand copy
        Path(a.out).write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  wrote the crew list to {a.out}")
    try:  # the shift journal's plan is ready and approved before the hand-off (journal.py)
        import journal
        line = journal.end_shift_line(d, state, now)
    except Exception as e:
        line = f"the shift journal could not be read ({type(e).__name__}: {e})"
    if line:
        print(f"  NOTE: {line}")
    try:  # never fails end-shift: a check that cannot run is itself a NOTE
        notes = end_shift_checks()
    except Exception as e:
        notes = [f"NOTE: the end-shift checks could not run ({type(e).__name__}: {e})"]
    for note in notes:
        print(f"  {note}")
    print(f"then: clock {mgr['id']} out (clock-out --badge ... --result done|handed-off) after the hand-off entry is written")
    return 0


def cmd_verify(a, d, now):
    rec = verify_line(load_key(d), read_roster(d), a.line)
    print(f"genuine: {rec['id']} {rec['name']} {rec['role'].lower()} {rec['kind'].lower()}, shift {rec['shift']}, issued {hhmm(rec['issued'], now)}")
    return 0


def cmd_badge(a, d, now):
    rec = read_roster(d)["badges"].get(a.id)
    if not rec:
        raise Refused(f"no badge {a.id}")
    out = plate(d, rec)
    print(out.as_posix() if out else "no plate drawn: segno is not installed (`pip install segno`); the line below is the badge")
    print(rec["line"])
    return 0


NO_HIRE_SESSION = "the office cannot show the hiring badge's session at the hire"


def host_why(roster, rec, events):
    """(host_badge, host_session, how) an older temp's record (hired before a record kept them) and the time clock can show, or (None, None, why not).
    The session is never the roster's session now (it may have been assigned after the hire): only the last logged
    `assign` of the hiring badge before the hire proves it (assign logs every change from then on); else it is ""."""
    by = rec.get("by")
    hb = roster["badges"].get(by) if by else None
    why = ("its record names no hiring badge" if not by else f"its hiring badge {by} is not on the roster" if not hb
           else f"{by}'s line was revoked: its session is not taken" if hb.get("revoked") else None)
    if why:
        return None, None, why
    seen = [e for e in events if e.get("ev") == "assign" and e.get("for") == by and e["at"] < rec.get("issued", 0)]
    if seen and seen[-1].get("new"):
        return by, seen[-1]["new"], f"from its record's by and {by}'s last assign event before the hire"
    return by, "", f"host badge from its record's by; {NO_HIRE_SESSION}"


def cmd_host(a, d, now):
    """the session a temp worked in (its host), and how the office knows it. --backfill (the manager)
    fills it for temps hired before the hire recorded it, only from the record's `by` and that badge's session."""
    if not a.backfill:
        rec = read_roster(d)["badges"].get(a.id or "")
        if not rec:
            raise Refused(f"no badge {a.id}" if a.id else "host needs a badge id, or --backfill --by <the manager's line>")
        if rec["kind"] not in HOSTED:
            print(f"{rec['id']} is a session badge: no host; its own session is {rec.get('session') or 'not recorded'}")
            return 0
        fill = next((e for e in reversed(read_events(d)) if e.get("ev") == "host" and e.get("for") == rec["id"]), None)
        how = (f"filled by {fill['id']}'s host --backfill at {hhmm(fill['at'], now)}, "
               + (fill.get("how") or "from the record's by and that badge's session in the roster") if fill
               else "recorded at the hire from the hiring badge's session in the roster" if rec.get("host_session")
               else "recorded at the hire: the hiring badge had no session, so no session was recorded"
               if "host_session" in rec else "hired before the office recorded hosts; host --backfill may fill it")
        print(f"{rec['id']} {rec['name']}: host {host_words(rec)}; {how}")
        if not rec.get("host_session") and rec["kind"] == "TEMP":
            print(f"  a build by {rec['id']} cannot be graded as independent: the office does not know its session")
        return 0
    if not a.by:
        raise Refused("host --backfill needs --by <the manager's line>")
    with locked(d):
        roster = read_roster(d)
        mgr = manager_of(load_key(d), roster, a.by, crew(d, now))
        if a.id and a.id not in roster["badges"]:
            raise Refused(f"no badge {a.id}")
        if a.id and roster["badges"][a.id]["kind"] != "TEMP":
            raise Refused(f"{a.id} is not a temp: a session badge has its own session, never a host" if
                          roster["badges"][a.id]["kind"] == "SESSION" else
                          f"{a.id} is a workflow: its host was recorded at the hire, and nothing is left to fill")
        todo = [roster["badges"][a.id]] if a.id else [b for b in roster["badges"].values() if b["kind"] == "TEMP"]
        filled, events = [], read_events(d)
        for rec in todo:
            if "host_session" in rec:
                print(f"  kept {rec['id']}: host {host_words(rec)}, recorded already")
                continue
            hb, hs, how = host_why(roster, rec, events)
            if hb is None:
                print(f"  not filled {rec['id']}: {how}")
                continue
            rec.update(host_badge=hb, host_session=hs)
            filled.append((rec["id"], how))
            print(f"  filled {rec['id']}: host {hb} {hs} ({how})" if hs else
                  f"  filled {rec['id']}: host badge {hb} only, session left empty: {NO_HIRE_SESSION}")
        if filled:
            write_roster(d, roster)
            for bid, how in filled:
                append_event(d, {"at": now, "id": mgr["id"], "ev": "host", "for": bid, "how": how})
    print(f"host --backfill: {len(filled)} filled of {len(todo)}")
    return 0


def cmd_clock(a, d, now):
    """clock archive: move the progress posts nothing reads any more into timeclock-<DATE>.jsonl. A post stays when
    its badge is not on the roster, is on the clock or has not clocked in; when it names a run folder, who it waits
    on, a BENCH-READY line; and when it is the badge's last post, last note, last context note or last word. Every
    other kind of punch stays. So the readers of the clock alone (crew, round, the map, the flow page) say the same
    before and after. The archive is written first: cut off in between, the posts are in both and count once."""
    try:
        day = dt.datetime.strptime(a.before, "%Y-%m-%d")
        before = day_start(a.before)
    except (ValueError, OverflowError, OSError):
        raise Refused(f"--before {a.before!r}: write a date, YYYY-MM-DD") from None
    if before > now:
        raise Refused(f"--before {a.before} is not past yet")
    f = d / CLOCK_FILE
    dest = d / f"timeclock-{day:%Y-%m-%d}.jsonl"
    key = load_key(d)
    with locked(d):
        c = crew(d, now)
        mgr = manager_of(key, read_roster(d), a.by, c)
        go, off = archivable(d, c, before)
        stay, moved = [], []
        for raw in f.read_bytes().split(b"\n") if go else []:
            try:
                e = json.loads(raw.decode("utf-8"))
            except (ValueError, RecursionError):  # a damaged line stays, in its place and byte for byte
                e = None
            seq = e.get("seq") if isinstance(e, dict) else None
            one = isinstance(seq, int) and seq in go and e.get("ev") == "progress" and e.get("id") in off
            (moved if one else stay).append(raw)
        if moved:
            had = [x for x in dest.read_bytes().split(b"\n") if x] if dest.is_file() else []
            known = set(had)
            replace_bytes(dest, b"\n".join(had + [x for x in moved if x not in known]) + b"\n")
            replace_bytes(f, b"\n".join(stay))
            append_event(d, {"at": now, "id": mgr["id"], "ev": "archive", "file": dest.as_posix(), "n": len(moved)})
    if not moved:
        print(f"nothing to move: no post from before {a.before} that nothing reads any more")
        return 0
    print(f"{len(moved)} progress post(s) from before {a.before} moved to {dest.as_posix()}; "
          f"{len(clock(d)[0])} punches stay in the clock, and the roster reads as before")
    return 0


def stress(n):
    d = office_dir()
    for i in range(n):
        with locked(d):
            append_event(d, {"at": now_ts(), "id": "STRESS", "ev": "progress", "pct": i})


if __name__ == "__main__":
    sys.exit(part_main("office_clock.py", __doc__))
