#!/usr/bin/env python3
"""The shift journal: the holes, failures and improvements a shift finds in how the crew works (the skills,
the tools, the briefs, the manager's own slips), each with an action plan, ready for the user's approval an hour
before the slot ends. One file for every crew that works this way: it runs beside that crew's office.py, and a
lesson one crew learned carries to the others (carry, take).

Everyone with a badge (the limited form for crew):
    python tools/journal.py add --badge LINE --kind hole|failure|improvement --what TEXT [--fix TEXT] [--where TEXT]
                                  [--what-file F] [--fix-file F]   log an entry as you notice it; prints its id (J12)
    python tools/journal.py mine --badge LINE                    your own entries and what became of them
    python tools/journal.py show --badge LINE J29,J32 [--json]   read the entries you name (anyone's, open or
                                                                   closed); read-only

The manager on the clock only (--by is the manager's badge line):
    python tools/journal.py add --by LINE --kind K --what TEXT [--fix TEXT] [--where TEXT] [--from EMP-07]
                                                                   --from: logged for a crew member (a hand-in, a message)
    python tools/journal.py show --by LINE [J12,...] [--all] [--json]
                                                                   the live entries (--all: closed ones too; ids: those)
    python tools/journal.py plan --by LINE J12,J14-J16 --fix TEXT [--files TEXT] [--how TEXT] [--owner TEXT] [--reopen]
                                                                   the action for one entry or several; planning an
                                                                   approved entry again takes --reopen, and clears its
                                                                   approval
    python tools/journal.py set --by LINE J12 --status fixed|covered|dropped|left|open [--note TEXT] [--commit SHA]
                                  [--of J3]                        fixed: --commit or --note; covered: --of or --note;
                                                                   dropped, left: --note (why, or to whom)
    python tools/journal.py due [--by LINE --end 16:00]          when the plan is due (an hour before the slot's end)
                                                                   and where it stands; --end: the user's end for this
                                                                   manager, when the rota does not carry it
    python tools/journal.py ready --by LINE                      refuses while an entry has no plan; writes the plan
                                                                   file for the user and marks the plan ready
    python tools/journal.py approve --by LINE --words "the user's own words" [--only J1,J2 | --except J4]
                                                                   record the user's approval of the ready plan
    python tools/journal.py carry --by LINE J12,J14 --to CREW|none [--note TEXT]
                                                                   the lesson also holds for another crew (none: it
                                                                   does not); add and plan take --carry too. A carried
                                                                   entry reaches that crew's outbox once it is fixed
                                                                   or approved (journal/carry-<crew>.jsonl in the office)
    python tools/journal.py take --by LINE [--max 10] [--list] [--from FILE [--crew NAME]]
                                                                   take the lessons other crews carried here into
                                                                   this journal as open entries (each once); plan
                                                                   each in this crew's form, cover it or drop it
    python tools/journal.py selftest

The crews are named in the profile (.foundry/foundry.toml): `crew` is this one, and the [crews] table maps each
other crew to the file (or files) where its lessons for this crew lie (name -> {lessons = "path"}). `carry --to`
takes any crew that table names, or none.

An entry is open (no plan), planned, left (to a named owner or the next slot), or closed: fixed, covered (a
duplicate, or a rule that already says it) or dropped. A failing test or run is not a journal entry: that is
`office.py fail`. No run outcome or verdict goes in an entry (graders read results only after pinning).

The journal lives in the crew office (the profile's paths.office: journal.jsonl, append-only; its journal/ folder
holds journal.md and the plan files), so every worktree reaches the same one and nothing in git changes when it
is written. Standard library only; badges and the office come from office.py.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import foundry_profile as fp  # noqa: E402
P = fp.load(__file__)
import office  # noqa: E402

KINDS = ("hole", "failure", "improvement")
LIVE = ("open", "planned", "left")
CLOSED = ("fixed", "covered", "dropped")
PLAN_LEAD_S = 3600          # the plan is ready for the user this long before the slot ends
END_KEPT_S = 4 * 3600       # a manager's `due --end` still reads this long after it passed
RECENT_S = 24 * 3600        # journal.md and a first plan list entries closed inside this
TAKE_MAX = 10               # lessons one `take` brings in: each becomes an open entry that needs a plan


def me():
    """This crew's name (the profile's `crew`, as office.CREW; FOUNDRY_CREW for the selftest)."""
    return office.crew_name()  # asked at each call: the selftest changes the environment mid-run


def lessons():
    """{other crew: [the files where its lessons for this crew lie]}: the profile's [crews] table
    (name -> {lessons = path or paths}), as office.LESSONS; FOUNDRY_LESSONS, a JSON object, for the selftest.
    A crew the table names with no file is still a crew to carry to: its list is empty."""
    out = {}
    for k, v in office.lessons().items():
        if isinstance(v, dict):
            v = v.get("lessons")
        out[str(k).lower()] = [v] if isinstance(v, str) else [str(p) for p in (v or [])]
    out.pop(me(), None)
    return out


def parse_crews(text):
    """The crews a lesson carries to: [] for `none`."""
    names = [t for t in re.split(r"[,\s]+", (text or "").lower()) if t]
    if names == ["none"]:
        return []
    known = sorted(lessons())
    off = [n for n in names if n not in known]
    if off or not names:
        raise office.Refused(f"carry to {', '.join(off) or 'whom'}? This office knows " + (", ".join(known) or "no other crew")
                         + " (the profile's [crews] table); write one of them, or none")
    return names


def jfile(d):
    return d / "journal.jsonl"


def read_j(d):
    return fp.read_jsonl(jfile(d))[0]  # a damaged line never stops the journal: main() and facts() say it was left out


def append_j(d, ev):
    """Call under office.locked(d)."""
    fp.append_jsonl(jfile(d), ev)
    return ev


NEEDS = {"add": ("by", "kind", "what"), "plan": ("by",), "carry": (), "status": ("set",), "approve": ("by",),
         "ready": (), "end": ("by",)}  # the texts each event cannot be read without; all of them need "at"
TEXTS = ("by", "kind", "what", "set", "role", "fix", "where", "src", "files", "how", "owner", "note", "commit", "of",
         "words", "file")


def sound(e):
    """Whether fold can read this event: the fields it needs are there, and each field is of its kind. An event of a
    kind this tool does not know is sound: fold passes it by."""
    if not isinstance(e, dict):
        return False
    ev = e.get("ev")
    if not isinstance(ev, str) or ev not in NEEDS:
        return isinstance(ev, str)
    stamp = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 4.1e9  # noqa: E731
    texts = lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v)  # noqa: E731
    ids, origin = e.get("ids", []), e.get("origin")
    return (stamp(e.get("at")) and all(k in e for k in NEEDS[ev]) and all(isinstance(e.get(k, ""), str) for k in TEXTS)
            and stamp(e.get("end", None if ev == "end" else 0))
            and isinstance(ids, list) and all(type(n) is int for n in ids) and type(e.get("n", 0)) is int
            and all(e.get(k) is None or texts(e[k]) for k in ("carry", "to"))
            and (origin is None or (isinstance(origin, dict) and texts([origin.get("crew"), origin.get("id")]))))


def fold(events):
    """(entries by number, ready events, end events, skipped event count) from the journal's events, in order."""
    entries, readies, ends, skipped = {}, [], [], 0
    named = lambda e: [entries[n] for n in e.get("ids", []) if n in entries]  # noqa: E731
    for e in events:
        if not sound(e):
            skipped += 1
            continue
        ev = e["ev"]
        if ev == "add":
            at, by, kind, what = e["at"], e["by"], e["kind"], e["what"]
            n = max(e.get("n", 0), max(entries, default=0) + 1)  # a line from before "n" is numbered by its place
            entries[n] = {"n": n, "id": f"J{n}", "at": at, "by": by, "role": e.get("role", ""),
                          "kind": kind, "what": what, "fix": e.get("fix", ""), "where": e.get("where", ""),
                          "src": e.get("src", ""), "status": "open", "plan": None, "approved": None,
                          "note": "", "commit": "", "of": "", "closed_at": None, "touched": e["at"],
                          # carry: None (nobody decided), [] (this crew only) or the other crews it holds for;
                          # origin: {"crew", "id"} when the entry was taken from another crew
                          "carry": e.get("carry"), "carry_note": "", "origin": e.get("origin")}
        elif ev == "plan":
            for x in named(e):
                x["plan"] = {k: e.get(k, "") for k in ("fix", "files", "how", "owner")} | {"at": e["at"], "by": e["by"]}
                x["status"], x["approved"], x["closed_at"], x["touched"] = "planned", None, None, e["at"]
                if "carry" in e:
                    x["carry"] = e["carry"]
        elif ev == "carry":
            for x in named(e):
                x["carry"], x["carry_note"], x["touched"] = e.get("to") or [], e.get("note", ""), e["at"]
        elif ev == "status":
            for x in named(e):
                st = e["set"]
                if st == "open":  # reopened: its plan stays, its approval does not
                    st, x["approved"] = ("planned" if x["plan"] else "open"), None
                x["status"] = st
                x["note"] = e.get("note") or x["note"]
                x["commit"] = e.get("commit") or x["commit"]
                x["of"] = e.get("of") or x["of"]
                x["closed_at"] = e["at"] if st in CLOSED else None
                x["touched"] = e["at"]
        elif ev == "approve":
            for x in named(e):
                if x["status"] == "planned":
                    x["approved"] = {"at": e["at"], "by": e["by"], "words": e.get("words", "")}
        elif ev == "ready":
            readies.append(e)
        elif ev == "end":
            ends.append(e)
    return entries, readies, ends, skipped


def next_n(entries):
    """The number the next entry gets. Its line holds it ("n"), so a line damaged later moves no other entry's id: a
    plan or the user's approval would otherwise pass to the entry after it."""
    return max(entries, default=0) + 1


def parse_ids(text, entries):
    out = []
    for tok in [t for t in re.split(r"[,\s]+", text or "") if t]:
        m = re.fullmatch(r"[Jj]?(\d+)(?:-[Jj]?(\d+))?", tok)
        if not m:
            raise office.Refused(f"cannot read the entry id {tok!r}; write J12, J12,J14 or J12-J15")
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if b < a:
            raise office.Refused(f"the range {tok} runs backwards")
        for n in range(a, b + 1):
            if n not in entries:
                raise office.Refused(f"no journal entry J{n} (the newest is J{max(entries, default=0)})")
            if n not in out:
                out.append(n)
    if not out:
        raise office.Refused("name at least one entry (J12)")
    return out


def ids_text(ns):
    return ", ".join(f"J{n}" for n in ns) or "none"


# --- when the plan is due ---

def rota_end(state, sid, s0, s1):
    """The user's `ends` for the slot (sid, s0, s1) from its rota.days entry, as epoch seconds, or None."""
    try:
        import board
        day = f"{office.local(s0):%Y-%m-%d}"
        entry = next((e for e in (state.get("rota") or {}).get("days", [])
                      if isinstance(e, dict) and e.get("date") == day), {}).get(sid) or {}
        text = entry.get("ends") if isinstance(entry, dict) else None
        return board.read_ends(sid, s0, s1, text)[0]
    except Exception:  # the rota's `ends` is a refinement; the slot's own end always stands
        return None


def shift_end(state, now, ends, mgr_id):
    """(end, why): the end of the shift the manager on the clock is working at `now`. In order: the manager's own
    `due --end` (while it is ahead, or passed less than END_KEPT_S ago); the rota's `ends` for the slot now; the
    `ends` of the slot before, while that is still ahead (the user's hours crossing a boundary); the slot's end."""
    mine = [e for e in ends if e.get("by") == mgr_id and e["at"] <= now]
    if mine and mine[-1]["end"] > now - END_KEPT_S:
        return mine[-1]["end"], f"set by {mgr_id} (due --end)"
    slots = (state.get("rota") or {}).get("slots")
    sid, s0, s1 = office.slot_at(slots, now)
    t = rota_end(state, sid, s0, s1)
    if t and t > now - END_KEPT_S:
        return t, f"the rota's `ends` for the {sid} slot"
    psid, p0, p1 = office.slot_at(slots, s0 - 1)
    t = rota_end(state, psid, p0, p1)
    if t and t > now:
        return t, f"the rota's `ends` for the {psid} slot"
    return s1, f"the {sid} slot's end"


def facts(d, state, now, events=None):
    """Where the journal stands at `now`: the shift's end and the plan's due time, the entries with no plan, the
    planned ones the user has not approved, and one word: OPEN (not due yet), DUE (past due and not ready), READY
    (the plan file is written and waits for the user) or APPROVED (ready, and nothing waits for the user)."""
    damaged = []
    if events is None:
        events, damaged = fp.read_jsonl(jfile(d))
    entries, readies, ends, skipped = fold(events)
    skipped += len(damaged)
    # drop entries stamped in the future (a clock step back) but keep their numbers stable
    future = [n for n, x in entries.items() if x["at"] > now]
    for n in future:
        del entries[n]
    readies = [r for r in readies if r["at"] <= now]
    ends = [e for e in ends if e["at"] <= now]
    mgr_id = office.read_roster(d).get("manager")
    end, why = shift_end(state, now, ends, mgr_id)
    due = end - PLAN_LEAD_S
    slots = (state.get("rota") or {}).get("slots")
    _, w0, w1 = office.slot_at(slots, end - 1)
    window = max(w1 - w0, 2 * PLAN_LEAD_S)  # a ready counts for this shift when made within one slot's length of its end
    ready = next((r for r in reversed(readies) if end - window <= r["at"] and r.get("end") == end), None)
    unplanned = [n for n, x in entries.items() if x["status"] == "open"]
    pending = [n for n, x in entries.items() if x["status"] == "planned" and not x["approved"]]
    # planned, or planned again, after the plan file was written: the user has not been shown it
    late = [n for n in pending if not ready or n not in ready.get("ids", []) or entries[n]["plan"]["at"] > ready["at"]]
    if not ready or unplanned or late:
        word = "DUE" if now >= due else "OPEN"
    else:
        word = "READY" if pending else "APPROVED"
    try:
        inbox = len(waiting(events)[0])
    except Exception:  # another crew's file never breaks this journal
        inbox = 0
    undecided = [n for n, x in entries.items() if x["status"] == "planned" and x["carry"] is None and not x["origin"]] \
        if lessons() else []
    return {"now": now, "end": end, "end_why": why, "due": due, "state": word, "manager": mgr_id,
            "inbox": inbox, "undecided": undecided,
            "unplanned": unplanned, "pending": pending, "late": late, "ready_at": ready["at"] if ready else None,
            "file": ready.get("file") if ready else None, "skipped": skipped, "entries": entries, "readies": readies}


def warnings(d, state, now, manager_on=True):
    """board.py check's sentences: nothing before the due time, or with no manager on the clock."""
    if not manager_on:
        return []
    try:
        f = facts(d, state, now)
    except Exception as e:  # the journal never breaks the check
        return [f"The shift journal cannot be read ({type(e).__name__}: {e}); run `{P.tool('journal.py')} due`."]
    skipped_warn = ([f"The shift journal has {f['skipped']} malformed line(s), left out; run `{P.tool('journal.py')} due`."]
                     if f.get("skipped") else [])
    if now < f["due"] or f["state"] == "APPROVED":
        return skipped_warn
    at = f"due at {office.hhmm(f['due'], now)}, an hour before the end at {office.hhmm(f['end'], now)} ({f['end_why']})"
    if f["state"] == "READY":
        return skipped_warn + [f"The shift journal's action plan ({at}) is ready and waits for the user's approval of "
                               f"{ids_text(f['pending'])}: ask the user ({f['file']}), then `journal.py approve --words`."]
    todo = []
    if f["unplanned"]:
        todo.append(f"{ids_text(f['unplanned'])} with no plan (`journal.py plan` or `set`)")
    if f["late"] and f["ready_at"]:
        todo.append(f"{ids_text(f['late'])} planned after the plan file was written")
    return skipped_warn + [f"The shift journal's action plan ({at}) is not ready" + (": " + "; ".join(todo) if todo else "")
                           + ". Run `journal.py ready`, then ask the user to approve it."]


def end_shift_line(d, state, now):
    """One line for office.py end-shift, or '' when the plan is approved."""
    f = facts(d, state, now)
    if f["state"] == "APPROVED":
        return ""
    return (f"the shift journal is {f['state']}: {len(f['unplanned'])} with no plan, {len(f['pending'])} awaiting the "
            "user's approval (journal.py due); name it in the hand-off")


# --- lessons between crews ---

def carried(x):
    """A lesson leaves for another crew once its fix is known to hold here: fixed, or planned and approved."""
    return bool(x["carry"]) and (x["status"] == "fixed" or (x["status"] == "planned" and bool(x["approved"])))


def atomic_write(path, text):
    """Write text to path via a temp file and os.replace, as board.write_state does."""
    fp.atomic_write(path, text)


def write_outboxes(d, entries):
    """journal/carry-<crew>.jsonl in the office for each other crew: this crew's lessons for it, rewritten whole."""
    es = list(entries.values())
    for crew in sorted(set(lessons()) | {c for x in es for c in (x["carry"] or [])}):
        rows = [{"crew": me(), "id": x["id"], "kind": x["kind"], "what": x["what"],
                 "fix": (x["plan"] or {}).get("fix") or x["fix"], "where": x["where"],
                 "files": (x["plan"] or {}).get("files", ""),
                 "result": result_text(x) if x["status"] == "fixed" else "approved, not done yet",
                 "note": x["carry_note"], "at": x["touched"]}
                for x in es if carried(x) and crew in x["carry"]]
        f = d / "journal" / f"carry-{crew}.jsonl"
        if rows or f.exists():
            atomic_write(f, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def read_pack(path, crew=""):
    """(the lessons in a pack file, what of it could not be read or ''). A folder stands for its carry-<this crew>.jsonl."""
    p = Path(path)
    if not p.is_absolute():  # a path in the profile is written relative to the main checkout
        p = P.main / p
    if p.is_dir():
        p = next((q for q in (p / f"carry-{me()}.jsonl", p / "journal" / f"carry-{me()}.jsonl") if q.is_file()), p)
    if not p.is_file():
        return [], f"{path}: no such file yet"
    rows = []
    found, damaged = fp.read_jsonl(p)
    for r in found:
        if isinstance(r.get("id"), (str, int)) and r["id"] and r.get("what"):
            r["id"] = str(r["id"])  # as `take` writes it in the origin, so a lesson taken is known again
            r["crew"] = str(r.get("crew") or crew)
            if r["crew"] and r["crew"] != me():
                rows.append(r)
    return rows, f"{path}: {len(damaged)} damaged line(s) left out: {'; '.join(damaged[:5])}" if damaged else ""


def waiting(events, sources=None):
    """(the lessons other crews carried here that this journal has not taken, notes on sources not read)."""
    taken = {(e["origin"].get("crew"), e["origin"].get("id")) for e in events
             if sound(e) and e["ev"] == "add" and e.get("origin")}
    out, notes = [], []
    for crew, path in (sources if sources is not None else [(c, p) for c, ps in lessons().items() for p in ps]):
        rows, why = read_pack(path, crew)
        if why:
            notes.append(why)
        for r in rows:
            if (r["crew"], r["id"]) not in taken:
                taken.add((r["crew"], r["id"]))
                out.append(r)
    return out, notes


# --- text ---

def cell(s):
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "\\|").strip() or "—"


def who(x):
    return (x["by"] + (f" for {x['src']}" if x["src"] else "")
            + (f" from {x['origin']['crew']} {x['origin']['id']}" if x["origin"] else ""))


def carry_text(x):
    if x["origin"]:
        return f"from {x['origin']['crew']}"
    return "?" if x["carry"] is None else (", ".join(x["carry"]) or "none")


def result_text(x):
    bits = [x["status"].upper()]
    if x["commit"]:
        bits.append(x["commit"])
    if x["of"]:
        bits.append(f"see {x['of']}")
    if x["note"]:
        bits.append(x["note"])
    return ": ".join([bits[0], ", ".join(bits[1:])]) if len(bits) > 1 else bits[0]


def line_of(x, now):
    tag = x["status"].upper() + (" (approved)" if x["approved"] else "")
    if x["carry"]:
        tag += f" (carries to {', '.join(x['carry'])}" + ("" if carried(x) else ", once fixed or approved") + ")"
    out = [f"{x['id']} {x['kind']} {tag} {office.hhmm(x['at'], now)} {who(x)}"
           + (f" [{x['where']}]" if x["where"] else "") + f": {x['what']}"]
    if x["plan"]:
        p = x["plan"]
        out.append("      plan: " + p["fix"] + (f" | files: {p['files']}" if p["files"] else "")
                   + (f" | how: {p['how']}" if p["how"] else "") + (f" | owner: {p['owner']}" if p["owner"] else ""))
    elif x["fix"]:
        out.append(f"      draft fix: {x['fix']}")
    if x["status"] in CLOSED + ("left",):
        out.append(f"      {result_text(x)}")
    return "\n".join(out)


def plan_rows(xs):
    others = bool(lessons())  # the last column: the other crews the lesson carries to (? = nobody decided)
    out = ["| Id | Kind | From | What | Fix | Files | How |" + (" Also for |" if others else ""),
           "|---|---|---|---|---|---|---|" + ("---|" if others else "")]
    for x in xs:
        p = x["plan"] or {}
        how = " / ".join(t for t in (p.get("how"), p.get("owner")) if t)
        out.append(f"| {x['id']} | {x['kind']} | {cell(who(x))} | {cell(x['what'])} | {cell(p.get('fix') or x['fix'])} "
                   f"| {cell(p.get('files'))} | {cell(how)} |" + (f" {carry_text(x)} |" if others else ""))
    return out


def result_rows(xs):
    out = ["| Id | Kind | From | What | Result |", "|---|---|---|---|---|"]
    for x in xs:
        out.append(f"| {x['id']} | {x['kind']} | {cell(who(x))} | {cell(x['what'])} | {cell(result_text(x))} |")
    return out


def plan_doc(f, mgr, now, since):
    """The plan file's text and the ids that wait for the user."""
    es = list(f["entries"].values())
    pending = [x for x in es if x["status"] == "planned" and not x["approved"]]
    approved = [x for x in es if x["status"] == "planned" and x["approved"]]
    left = [x for x in es if x["status"] == "left"]
    closed = [x for x in es if x["status"] in CLOSED and (x["closed_at"] or 0) > since]
    out = [f"# Shift journal action plan, {office.local(now):%Y-%m-%d %H:%M}",
           "",
           f"Written by {mgr['id']} {mgr['name']}. The shift ends at {office.hhmm(f['end'], now)} ({f['end_why']}); "
           f"the plan is due an hour before, at {office.hhmm(f['due'], now)}.",
           "",
           f"## For your approval ({len(pending)})",
           ""]
    out += plan_rows(pending) if pending else ["Nothing waits for approval."]
    if pending:
        out += ["", "To approve, tell the manager in your own words: all of it, or all but the ids you name. "
                    "The manager records your words with `journal.py approve`."]
    if approved:
        out += ["", f"## Approved earlier, not done yet ({len(approved)})", ""] + plan_rows(approved)
    if left:
        out += ["", f"## Left to an owner ({len(left)})", ""] + result_rows(left)
    out += ["", f"## Closed since the last plan ({len(closed)})", ""]
    out += result_rows(closed) if closed else ["None."]
    return "\n".join(out) + "\n", [x["n"] for x in pending]


def render_md(d, now):
    """journal/journal.md in the office: the live entries and the ones closed in the last day, for a person to open."""
    try:
        entries, _, _, _ = fold(read_j(d))
        es = list(entries.values())
        live = [x for x in es if x["status"] in LIVE]
        closed = [x for x in es if x["status"] in CLOSED and (x["closed_at"] or 0) > now - RECENT_S]
        out = [f"# Shift journal, as of {office.local(now):%Y-%m-%d %H:%M}", "",
               "Written by journal.py from journal.jsonl; edit neither by hand.", "",
               f"## Live ({len(live)})", "", "```"] + [line_of(x, now) for x in live] + ["```", "",
               f"## Closed in the last day ({len(closed)})", "", "```"] + [line_of(x, now) for x in closed] + ["```"]
        atomic_write(d / "journal" / "journal.md", "\n".join(out) + "\n")
        write_outboxes(d, entries)
    except OSError:
        pass  # the page is a convenience; the jsonl is the record


def text_arg(text, file, name):
    if text and file:
        raise office.Refused(f"--{name} and --{name}-file: give one")
    if file:
        p = Path(file)
        if not p.is_file():
            raise office.Refused(f"--{name}-file {file}: no such file")
        text = p.read_text(encoding="utf-8")
    return re.sub(r"\s+", " ", text or "").strip()


# --- the commands ---

def manager(d, line, now):
    """The manager's roster record when `line` is the manager on the clock; Refused otherwise. Call under the lock."""
    if not line:
        raise office.Refused("this is the manager's command: --by \"<the manager's badge line>\"")
    return office.manager_of(d, office.load_key(d), office.read_roster(d), line, office.crew(d, now))


def cmd_add(a, d, now):
    if a.kind not in KINDS:
        raise office.Refused(f"--kind is one of {', '.join(KINDS)}")
    if bool(a.badge) == bool(a.by):
        raise office.Refused("give --badge (your own line) or --by (the manager's line), one of them")
    what = text_arg(a.what, a.what_file, "what")
    fix = text_arg(a.fix, a.fix_file, "fix")
    if not what:
        raise office.Refused("--what says what happened (one or two sentences)")
    carry = parse_crews(a.carry) if a.carry else None
    with office.locked(d):
        if a.by:
            rec = manager(d, a.by, now)
        else:
            rec = office.verify_line(office.load_key(d), office.read_roster(d), a.badge)
            if a.src:
                raise office.Refused("--from is the manager's (it logs an entry for a crew member); log your own with --badge")
        if a.src and a.src not in office.read_roster(d)["badges"]:
            raise office.Refused(f"--from {a.src}: no such badge")
        n = next_n(fold(read_j(d))[0])
        append_j(d, {"at": now, "ev": "add", "n": n, "by": rec["id"], "role": rec["role"], "kind": a.kind, "what": what,
                     **({"fix": fix} if fix else {}), **({"where": a.where} if a.where else {}),
                     **({"src": a.src} if a.src else {}), **({"carry": carry} if carry is not None else {})})
        render_md(d, now)
    print(f"J{n} logged by {rec['id']} ({a.kind}): {what}")
    if not fix:
        print("  no draft fix given: the manager plans it from the entry alone")
    return 0


def cmd_mine(a, d, now):
    rec = office.verify_line(office.load_key(d), office.read_roster(d), a.badge)
    entries, _, _, _ = fold(read_j(d))
    mine = [x for x in entries.values() if rec["id"] in (x["by"], x["src"])]
    if not mine:
        print(f"{rec['id']} has no journal entry (journal.py add --badge ... --kind hole --what ... --fix ...)")
        return 0
    for x in mine:
        print(line_of(x, now))
    return 0


def show_named(a, d, now):
    """the read-only form for anyone with a genuine badge (on the roster, not revoked): the named entries only,
    open or closed. It writes nothing and needs no lock."""
    if a.by:
        raise office.Refused("give --badge (your own line) or --by (the manager's line), one of them")
    if a.all:
        raise office.Refused("--all is the manager's full listing; with --badge, name the entries (J29,J32)")
    if not a.ids:
        raise office.Refused("with --badge, name the entries to read: show --badge \"<your line>\" J29,J32")
    office.verify_line(office.load_key(d), office.read_roster(d), a.badge)
    entries, _, _, _ = fold(read_j(d))
    es = [entries[n] for n in parse_ids(a.ids, entries)]
    if a.json:
        print(json.dumps({"entries": es}, indent=1, ensure_ascii=False))
        return 0
    for x in es:
        print(line_of(x, now))
    return 0


def cmd_show(a, d, now):
    if a.badge:
        return show_named(a, d, now)
    if not a.by:
        raise office.Refused("show --by \"<the manager's line>\" lists every live entry; anyone else reads named "
                         "entries with show --badge \"<your line>\" J29,J32")
    with office.locked(d):
        manager(d, a.by, now)
    f = facts(d, office.read_state(), now)
    es = ([f["entries"][n] for n in parse_ids(a.ids, f["entries"])] if a.ids
          else [x for x in f["entries"].values() if a.all or x["status"] in LIVE])
    if a.json:
        print(json.dumps({**{k: f[k] for k in ("state", "end", "due", "unplanned", "pending", "file")}, "entries": es},
                         indent=1, ensure_ascii=False))
        return 0
    print(due_text(f, now))
    for x in es:
        print(line_of(x, now))
    if not es:
        print("no live entry" + ("" if a.all else " (--all lists the closed ones)"))
    return 0


def cmd_plan(a, d, now):
    fix = text_arg(a.fix, None, "fix")
    if not fix:
        raise office.Refused("--fix says what will be done")
    carry = parse_crews(a.carry) if a.carry else None
    with office.locked(d):
        rec = manager(d, a.by, now)
        entries, _, _, _ = fold(read_j(d))
        ids = parse_ids(a.ids, entries)
        check_carry(entries, ids, carry)
        shut = [n for n in ids if entries[n]["status"] in CLOSED]
        if shut:
            raise office.Refused(f"{ids_text(shut)} closed already ({', '.join(entries[n]['status'] for n in shut)}); "
                             "reopen it first (set --status open) or log a new entry")
        was = [n for n in ids if entries[n]["approved"]]
        if was and not a.reopen:
            raise office.Refused(f"{ids_text(was)} has the user's approval, and a new plan would clear it: leave it out, or "
                                 "give --reopen to clear the approval and ask the user again")
        append_j(d, {"at": now, "ev": "plan", "by": rec["id"], "ids": ids, "fix": fix, "files": a.files or "",
                     "how": a.how or "", "owner": a.owner or "", **({"carry": carry} if carry is not None else {})})
        render_md(d, now)
    print(f"planned {ids_text(ids)}: {fix}")
    if was:
        print(f"  {ids_text(was)} had the user's approval of the earlier plan; it is cleared: run `ready` and ask again")
    return 0


def cmd_set(a, d, now):
    st = a.status
    if st not in CLOSED + ("left", "open"):
        raise office.Refused(f"--status is one of {', '.join(CLOSED + ('left', 'open'))}")
    note = text_arg(a.note, None, "note")
    if st == "fixed" and not (a.commit or note):
        raise office.Refused("fixed: name what fixed it (--commit SHA, or --note for a fix outside git)")
    if st == "covered" and not (a.of or note):
        raise office.Refused("covered: name the entry it repeats (--of J3) or the rule that already says it (--note)")
    if st in ("dropped", "left") and not note:
        raise office.Refused(f"{st}: --note says " + ("why" if st == "dropped" else "to whom (an owner, or the next slot) and why"))
    if a.commit and not hasattr(office, "git"):
        raise office.Refused("this crew keeps no git: fixed takes --note (the stage folder or file that holds the fix)")
    if a.commit and office.git(["rev-parse", "--verify", "--quiet", a.commit + "^{commit}"], office.ROOT)[0] != 0:
        raise office.Refused(f"--commit {a.commit}: this repo does not hold it; read the sha from the commit's own output")
    with office.locked(d):
        rec = manager(d, a.by, now)
        entries, _, _, _ = fold(read_j(d))
        ids = parse_ids(a.ids, entries)
        of = ""
        if a.of:
            of = ids_text(parse_ids(a.of, entries))
            if set(parse_ids(a.of, entries)) & set(ids):
                raise office.Refused("--of names the entry itself")
        append_j(d, {"at": now, "ev": "status", "by": rec["id"], "ids": ids, "set": st,
                     **({"note": note} if note else {}), **({"commit": a.commit} if a.commit else {}),
                     **({"of": of} if of else {})})
        render_md(d, now)
    print(f"{ids_text(ids)}: {st}" + (f" ({a.commit})" if a.commit else "") + (f"; {note}" if note else ""))
    return 0


def due_text(f, now):
    head = (f"shift journal {f['state']}: the plan is due at {office.hhmm(f['due'], now)}, an hour before the end at "
            f"{office.hhmm(f['end'], now)} ({f['end_why']})")
    if f["state"] in ("OPEN", "DUE"):
        left = f["due"] - now
        head += f"; {'in ' + office.ago(left) if left > 0 else office.ago(-left) + ' ago'}"
    lines = [head]
    if f.get("skipped"):
        lines.append(f"  {f['skipped']} journal line(s) skipped (malformed)")
    if f["unplanned"]:
        lines.append(f"  no plan yet: {ids_text(f['unplanned'])}")
    if f["pending"]:
        lines.append(f"  planned, awaiting the user's approval: {ids_text(f['pending'])}"
                     + (f" ({ids_text(f['late'])} not in the plan file yet: run ready again)" if f["late"] and f["ready_at"] else ""))
    if f["file"]:
        lines.append(f"  plan file ({office.hhmm(f['ready_at'], now)}): {f['file']}")
    if f["undecided"]:
        lines.append(f"  no word yet on whether it also holds for {', '.join(sorted(lessons()))}: {ids_text(f['undecided'])} "
                     "(journal.py carry J.. --to <crew>|none)")
    if f["inbox"]:
        lines.append(f"  {f['inbox']} lesson{'s' if f['inbox'] != 1 else ''} from {', '.join(sorted(lessons()))} "
                     "wait to be taken (journal.py take --list, then take)")
    return "\n".join(lines)


def check_carry(entries, ids, to):
    back = [n for n in ids if to and entries[n]["origin"] and entries[n]["origin"]["crew"] in to]
    if back:
        raise office.Refused(f"{ids_text(back)} came from {entries[back[0]]['origin']['crew']}; it does not carry back there")


def cmd_carry(a, d, now):
    to = parse_crews(a.to)
    note = text_arg(a.note, None, "note")
    with office.locked(d):
        rec = manager(d, a.by, now)
        entries, _, _, _ = fold(read_j(d))
        ids = parse_ids(a.ids, entries)
        check_carry(entries, ids, to)
        append_j(d, {"at": now, "ev": "carry", "by": rec["id"], "ids": ids, "to": to, **({"note": note} if note else {})})
        entries, _, _, _ = fold(read_j(d))
        render_md(d, now)
    print(f"{ids_text(ids)}: " + (f"also holds for {', '.join(to)}" if to else "this crew only"))
    if to:
        gone = [n for n in ids if carried(entries[n])]
        held = [n for n in ids if n not in gone]
        if gone:
            print(f"  in the outbox now ({ids_text(gone)}): " + ", ".join((d / 'journal' / f'carry-{c}.jsonl').as_posix() for c in to))
        if held:
            print(f"  {ids_text(held)} reaches the outbox once it is fixed, or planned and approved by the user")
    return 0


def cmd_take(a, d, now):
    if a.max < 1:
        raise office.Refused("--max is at least 1")
    with office.locked(d):
        rec = manager(d, a.by, now)
        events = read_j(d)
        rows, notes = waiting(events, [(a.crew or "", a.src)] if a.src else None)
        if a.src and notes and not rows:
            raise office.Refused(notes[0])
        if not a.src and not lessons():
            raise office.Refused("this office names no other crew (the profile's [crews] table); give --from FILE --crew NAME")
        for why in notes:
            print(f"  not read: {why}")
        if not rows:
            print("no lesson from another crew waits")
            return 0
        if a.list:
            for r in rows:
                print(f"{r['crew']} {r['id']} {r.get('kind', '')}: {r['what']}")
            print(f"{len(rows)} wait; `take` brings in the first {min(a.max, len(rows))} as open entries")
            return 0
        n = next_n(fold(events)[0]) - 1
        got = []
        for r in rows[:a.max]:
            form = r.get("form") or r.get(f"{me()}_form") or ""
            fix = " ".join(t for t in (f"{r['crew']}'s fix: {r['fix']}" if r.get("fix") else "",
                                       f"({r['result']})" if r.get("result") else "",
                                       f"Here: {form}" if form else "", f"Note: {r['note']}" if r.get("note") else "") if t)
            where = r.get("target") or r.get("where") or ""
            where = ", ".join(str(w) for w in where) if isinstance(where, list) else str(where)
            kind = r.get("kind") if r.get("kind") in KINDS else "improvement"
            n += 1
            append_j(d, {"at": now, "ev": "add", "n": n, "by": rec["id"], "role": rec["role"], "kind": kind,
                         "what": re.sub(r"\s+", " ", str(r["what"])).strip(), **({"fix": fix} if fix else {}),
                         **({"where": where} if where else {}), "origin": {"crew": r["crew"], "id": str(r["id"])}})
            got.append(f"J{n} taken from {r['crew']} {r['id']} ({kind}): {r['what']}")
        render_md(d, now)
    print("\n".join(got))
    print("  each is open: plan it in this crew's form (plan), or close it: covered (--note names the rule that already "
          "says it) or dropped (--note says why it cannot happen here)")
    if len(rows) > len(got):
        print(f"  {len(rows) - len(got)} more wait (journal.py take)")
    return 0


def cmd_due(a, d, now):
    if a.end:
        with office.locked(d):
            rec = manager(d, a.by, now)
            end = office.parse_eta(a.end, now)
            if end <= now:
                raise office.Refused(f"--end {a.end} is not ahead of now")
            append_j(d, {"at": now, "ev": "end", "by": rec["id"], "end": end})
    f = facts(d, office.read_state(), now)
    print(due_text(f, now))
    if a.end:
        print(f"  make a one-shot timer for {office.hhmm(f['due'], now)} (journal.py ready, then ask the user)")
    return 0


def cmd_ready(a, d, now):
    state = office.read_state()
    with office.locked(d):
        rec = manager(d, a.by, now)
        f = facts(d, state, now)
        if f["unplanned"]:
            raise office.Refused(f"{ids_text(f['unplanned'])} has no plan: plan each (journal.py plan J.. --fix ...) or "
                             "close it (set --status covered|dropped|left|fixed), then run ready again")
        since = f["readies"][-1]["at"] if f["readies"] else now - RECENT_S
        text, ids = plan_doc(f, rec, now, since)
        (d / "journal").mkdir(parents=True, exist_ok=True)
        out = first = d / "journal" / f"plan-{office.local(now):%Y%m%d-%H%M}-{rec['id']}.md"
        while out.exists():  # a file the user may have been shown is never written over
            out = out.with_name(f"{first.stem}-{int(out.stem[len(first.stem) + 1:] or 1) + 1}.md")
        out.write_text(text, encoding="utf-8", newline="\n")
        append_j(d, {"at": now, "ev": "ready", "by": rec["id"], "ids": ids, "file": out.as_posix(),
                     "end": f["end"], "due": f["due"]})
        render_md(d, now)
    late = now - f["due"]
    print(f"plan ready at {office.hhmm(now, now)} ({office.ago(late) + ' past its due time' if late > 60 else 'on time'}): {out.as_posix()}")
    if ids:
        print(f"  {len(ids)} for the user's approval: {ids_text(ids)}")
        print("  ask the user now, with the file; then: journal.py approve --by \"<your line>\" --words \"<their own words>\"")
    else:
        print("  nothing waits for approval; name the file in the hand-off")
    # approved work that is still not done is said, so it is not forgotten under the new plan
    owed = sorted(n for n, x in f["entries"].items() if x["approved"] and x["status"] not in CLOSED)
    print(f"  approved and not closed: {len(owed)}" + (f"; the {min(len(owed), 10)} oldest: {ids_text(owed[:10])}" if owed else ""))
    if f["undecided"]:
        print(f"  no word yet on whether it also holds for {', '.join(sorted(lessons()))}: {ids_text(f['undecided'])} "
              "(journal.py carry J.. --to <crew>|none); the plan file shows these as ?")
    return 0


APPROVAL_HEAD = re.compile(r"^## (?:For your approval \(\d+\)|Approved \(.*)$", re.M)


def mark_approved(path, words, ids, left):
    """the plan file's heading says what the user approved, in their words; a later approval of the rest is added
    to it. False when the file is gone or holds no such heading (the journal's own record stands either way)."""
    said = f"Approved ({words})" + (f": {ids_text(ids)}; not approved: {ids_text(left)}" if left else "")
    try:
        text = Path(path).read_text(encoding="utf-8")
        m = APPROVAL_HEAD.search(text)
        if not m:
            return False
        head = f"{m[0]}; then {said}" if m[0].startswith("## Approved") else f"## {said}"
        atomic_write(Path(path), text[:m.start()] + head + text[m.end():])
        return True
    except (OSError, ValueError):
        return False


def cmd_approve(a, d, now):
    words = text_arg(a.words, None, "words")
    if len(words) < 2:
        raise office.Refused("--words quotes the user's own words of approval (a timer's or a session's text is not the user's)")
    with office.locked(d):
        rec = manager(d, a.by, now)
        f = facts(d, office.read_state(), now)
        entries = f["entries"]
        if not f["readies"]:
            raise office.Refused("no ready plan: run journal.py ready first, so the user approves a file they can read")
        # the plan file the user was shown, whichever slot wrote it; never an entry planned after it. Only one file
        # with entries still waiting needs no --file: with two, the tool cannot know which one the words were about
        name = lambda r: Path(r.get("file", "")).name
        waits = [(r, [n for n in f["pending"] if n in r.get("ids", []) and entries[n]["plan"]["at"] <= r["at"]])
                 for r in reversed(f["readies"]) if not a.file or name(r) == Path(a.file).name]
        if a.file and not waits:
            raise office.Refused(f"--file {a.file}: no ready plan file has that name")
        waits = [w for w in waits if w[1]] or waits[:1]
        if len(waits) > 1:
            raise office.Refused("more than one plan file has entries waiting (" + "; ".join(f"{name(r)}: {ids_text(x)}" for r, x in waits)
                                 + "): give --file with the one the user was shown")
        ready, asked = waits[0]
        if asked and not a.only and any(e.get("ev") == "approve" and e.get("file") == ready.get("file") for e in read_j(d)):
            raise office.Refused(f"the user answered {name(ready)} before and left out {ids_text(asked)}: give --only with "
                                 "the ids their new words approve")
        if a.only and a.exc:
            raise office.Refused("--only and --except: give one")
        ids = asked
        if a.only:
            ids = parse_ids(a.only, entries)
            off = [n for n in ids if n not in asked]
            if off:
                raise office.Refused(f"{ids_text(off)} is not in the ready plan awaiting approval ({ids_text(asked)})")
        elif a.exc:
            skip = parse_ids(a.exc, entries)
            ids = [n for n in asked if n not in skip]
        if not ids:
            raise office.Refused("nothing in the ready plan waits for approval" + (f" ({ids_text(f['late'])} was planned "
                             "after the plan file was written: run ready again)" if f["late"] else ""))
        append_j(d, {"at": now, "ev": "approve", "by": rec["id"], "ids": ids, "words": words, "file": ready.get("file", "")})
        marked = mark_approved(ready.get("file", ""), words, ids, [n for n in asked if n not in ids])
        render_md(d, now)
    rest = [n for n in f["pending"] if n not in ids]
    print(f"approved by the user ({words!r}): {ids_text(ids)}")
    print(f"  the plan file {ready.get('file', '')}, ready at {office.hhmm(ready['at'], now)}, "
          + ("says so in its heading" if marked else "could not be marked as approved: say so in the hand-off"))
    if rest:
        print(f"  not approved: {ids_text(rest)}; plan it again, leave it (set --status left) or drop it, on the user's words")
    return 0


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if fp.handle_version("journal.py", argv[1:]):
        return 0
    if len(argv) > 1 and argv[1] == "selftest":
        return fp.run_selftest("journal.py")
    p = argparse.ArgumentParser(prog="journal.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("add")
    fp.arguments(s, "--badge", "--by", "--kind!", "--what", "--what-file", "--fix", "--fix-file", "--where")
    s.add_argument("--from", dest="src")
    fp.arguments(s, "--carry")
    fp.arguments(sub.add_parser("carry"), "ids", "--by!", "--to!", "--note")
    s = sub.add_parser("take")
    fp.arguments(s, "--by!")
    s.add_argument("--max", type=int, default=TAKE_MAX)
    fp.arguments(s, "--list?")
    s.add_argument("--from", dest="src")
    fp.arguments(s, "--crew")
    fp.arguments(sub.add_parser("mine"), "--badge!")
    s = sub.add_parser("show")
    s.add_argument("ids", nargs="?")
    fp.arguments(s, "--by", "--badge", "--all?", "--json?")
    fp.arguments(sub.add_parser("plan"), "ids", "--by!", "--fix!", "--files", "--how", "--owner", "--carry",
                 "--reopen?")
    fp.arguments(sub.add_parser("set"), "ids", "--by!", "--status!", "--note", "--commit", "--of")
    fp.arguments(sub.add_parser("due"), "--by", "--end")
    fp.arguments(sub.add_parser("ready"), "--by!")
    s = sub.add_parser("approve")
    fp.arguments(s, "--by!", "--words!", "--only", "--file")
    s.add_argument("--except", dest="exc")
    a = p.parse_args(argv[1:])
    fn = {"add": cmd_add, "mine": cmd_mine, "show": cmd_show, "plan": cmd_plan, "set": cmd_set, "due": cmd_due,
          "ready": cmd_ready, "approve": cmd_approve, "carry": cmd_carry, "take": cmd_take}[a.cmd]
    f = jfile(office.office_dir())
    damaged = fp.read_jsonl(f)[1]
    if damaged:  # on stderr, so --json stays JSON
        print(f"journal: {len(damaged)} damaged line(s) of {f} left out: " + "; ".join(damaged[:5])
              + ("; ..." if len(damaged) > 5 else ""), file=sys.stderr)
    try:
        return fn(a, office.office_dir(), office.now_ts())
    except office.Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return getattr(e, "code", 3)


if __name__ == "__main__":
    sys.exit(fp.guarded("journal.py", main, sys.argv))
