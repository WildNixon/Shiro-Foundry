#!/usr/bin/env python3
"""Hiring: hire, assign, amend and brief, with what is checked and printed at a hire (the next ADR number, gm.py's
size figures and line limits, the usage gate of a workflow).

A part of office.py, not a command.
"""
import json
import os
import re
import sys
from pathlib import Path

import foundry_profile as fp
from office_core import (
    CLOSED, CLOSED_REMEDY, HOSTED, KINDS, PREFIX, ROLES, TOP, USAGE_FRESH_S, WORKFLOW_ROLES, Damaged, Refused,
    _num, append_event, crew, crew_max_of, git, git_identity, headcount, hhmm, hire_slot, holders, host_words, load_key, locked,
    main_branch, main_checkout, manager_of, mint, parse_job_eta, part_main, plate, prof, read_events, read_roster,
    read_state, retired_sessions, rota_slots, safe_state, shift_facts, show_commits, tool, usage_facts, usage_text,
    write_roster)
from office_brief import (
    LIMIT_SLACK, RQ, brief, effort_of, flagged_of, grader_lane_files, gym_rel, harness_warnings, model_of, other_trailer,
    overlap_warnings, owned_patterns, parse_tokens, refuse_bad_files, report_path_warnings, seat_arg, start_here,
    title_cards, title_of, title_text, unchecked_note, vendored_warnings, workflow_text, write_start_here)

ADR_COUNTER = "adr-next.json"  # the last decision-record number reserved at hire, in the crew office


def adr_numbers(repo, ref=None):
    """The numbers of the decision records (NNNN-<topic>.md) under the profile's paths.decisions on `ref` (the main
    branch) and on every local branch: a draft on an unmerged branch holds its number too."""
    folder = prof().rel("decisions").strip("/")
    _, out = git(["ls-tree", "--name-only", ref or main_branch(), folder + "/"], repo)
    _, drafts = git(["log", "--branches", "--diff-filter=A", "--name-only", "--format=", "--", folder], repo)
    return sorted({int(m.group(1)) for n in (out + "\n" + drafts).splitlines()
                   if (m := re.match(r"(\d{4})-", Path(n.strip()).name))})


def reserve_adr(d, repo, now, taken=None):
    """The next decision-record number past every number on the main branch and the local branches and every number
    reserved before, written to the office's one counter. The caller holds the office lock, so two hires never take
    one number. `taken` is adr_numbers(repo) read by the caller before it took the lock: git can be slow, and the
    counter alone keeps two hires apart."""
    f = d / ADR_COUNTER
    try:
        last = int(json.loads(f.read_text(encoding="utf-8")).get("last", 0)) if f.exists() else 0
    except (OSError, ValueError, AttributeError, TypeError, OverflowError) as e:  # read as 0, a reserved number would go twice
        raise Damaged(f"the decision-record counter {f.as_posix()} is damaged ({type(e).__name__}): write "
                      "{\"last\": <the highest number given out>} into it, then hire again; nothing was written") from None
    n = max([last, *(adr_numbers(repo) if taken is None else taken)]) + 1
    fp.atomic_write(f, json.dumps({"last": n, "at": now}) + "\n")
    return f"{n:04d}"


DOC_EXT = (".md", ".markdown", ".txt", ".rst", ".pdf")


def size_rows(root=None):
    """gm.py size's own rows (area, files, lines, expect, max) for the tree at `root` (default the main checkout, the
    tree a hire is made from), counted by gm.py itself, not a copy of its count; None when gm.py cannot run."""
    try:
        import gm
        return gm.size(gm.Desk(Path(root or main_checkout())))
    except Exception:
        return None


def code_hire(files):
    """True when a hire's files can add code or tests: a pattern that is not a document, or no pattern that can be
    checked (the tool cannot tell). A hire that owns only documents (.md, .txt, ...) is False."""
    pats, _ = owned_patterns(files or "")
    return not pats or any(not p.lower().endswith(DOC_EXT) for p in pats)


def size_lines(files, root=None):
    """the size figures and the room left under each `most`, as the lines `hire` prints; [] for a hire that
    owns only documents, or when gm.py's count cannot be read."""
    if not code_hire(files):
        return []
    root = Path(root or main_checkout())
    rows = size_rows(root)
    if not rows:
        return []
    _, sha = git(["rev-parse", "--short=8", "HEAD"], root, timeout=20)
    pats, _ = owned_patterns(files or "")
    lit = lambda s: re.split(r"[*?\[{]", s, maxsplit=1)[0]
    area_globs = gm_cfg_globs(root)

    def mine(r):  # an owned pattern and an area's glob share a folder
        globs = area_globs.get(r["area"]) or []
        return any(lit(p).startswith(lit(g_)) or lit(g_).startswith(lit(p)) for p in pats for g_ in globs if lit(p) and lit(g_))

    out = [f"size room as of commit {sha.strip() or '(unknown)'} in {root.as_posix()}, counted by gm.py size (builders "
           "working at once share this room):"]
    for r in rows:
        room = f"{r['max'] - r['lines']:,} left" if r.get("max") else "no most set"
        out.append(f"    {r['area']}: {r['lines']:,} lines of most {r.get('max') or 0:,} ({room})"
                   + ("  <- your files" if pats and mine(r) else ""))
    return out


def parse_limit(text):
    """hire --limit "engine=120,tests=200" as {area: net lines}, or a Refused naming the bad part."""
    out = {}
    for part in [x.strip() for x in (text or "").split(",") if x.strip()]:
        m = re.fullmatch(r"([\w.-]+)\s*=\s*(\d+)", part)
        if not m:
            raise Refused(f"--limit {part!r}: write area=lines, with commas between (engine=120,tests=200)")
        out[m[1]] = int(m[2])
    return out


def limit_lines(top, base, limit, own=None):
    """(problems, facts) of the branch's net added lines (base...HEAD) in each area of its brief's limit, the
    areas' globs read from gm.py's own table at `top`. With `own` ({sha: its files}, from handin --commits) the
    sum of those commits; a merge counts only the files it settled by hand, against its first parent."""
    globs, bad, facts = gm_cfg_globs(top), [], {}
    rows = []
    if own is None:
        rc, out = git(["diff", "--numstat", "--no-renames", f"{base}...HEAD"], top)
        parts = {None: out}
    else:
        rc, parts = show_commits(top, ["--numstat"], list(own))
    if rc != 0:
        bad.append("could not check the brief's line limit: git did not count the branch's lines")
    for s, out in parts.items():
        rows += [r for r in (l.split("\t", 2) for l in out.splitlines() if l.count("\t") >= 2)
                 if rc == 0 and (s is None or r[2] in own.get(s, ()))]
    pat = lambda g: re.compile(re.escape(g).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*")
                               .replace(r"\*", "[^/]*").replace(r"\?", "[^/]") + "$")
    for area, most in limit.items():
        res = [pat(g) for g in globs.get(area, [])]
        if not res:
            bad.append(f"the brief's limit names the area {area}, which gm.py's size table does not hold")
            continue
        net = sum(int(a) - int(d) for a, d, f in rows if a.isdigit() and d.isdigit() and any(r.match(f) for r in res))
        facts[area] = f"{net:+d} of {most}"
        if net > most + LIMIT_SLACK:
            bad.append(f"{area}: {net:+d} net lines past {base}, over the brief's limit of {most} by more than "
                       f"{LIMIT_SLACK}: stop, and report to the manager before you go on")
    return bad, facts


def gm_cfg_globs(root):
    """{area: its globs} from .foundry/gm.toml at `root`, read only (gm.py's own file; never written here)."""
    try:
        import gm
        return {k: list(v.get("globs") or []) for k, v in (gm.Desk(Path(root)).cfg.get("size") or {}).items()}
    except Exception:
        return {}


def gm_unread(root=None):
    """Why no size limit can be read from the main checkout's .foundry/gm.toml when the file is there, else None: a
    limit the user set must not go away without a word because the file is damaged."""
    f = Path(root or main_checkout()) / ".foundry" / "gm.toml"
    if not f.is_file():
        return None
    try:
        import tomllib
        tomllib.loads(f.read_text(encoding="utf-8"))
    except (ImportError, OSError, ValueError) as e:  # a decode error of either kind is a ValueError
        return f"{f.as_posix()} does not read ({e})"
    return None if size_rows(root) is not None else f"gm.py cannot count the sizes in {f.as_posix()} (`{tool('gm.py')} size` says why)"


def gym_room_warning(lane, root=None):
    """for a grader hired on a lane with no file yet under the gym's lanes folder, why the gym's size budget has no
    room for it: the room left under the gym's `most` is less than the median size of the lanes already there (none
    there: no room at all); None otherwise. `hire` refuses on it, unless --size-ok gives the user's words."""
    root = Path(root or main_checkout())
    gym = gym_rel()
    lanes_dir = root / gym / "lanes"
    if (not lane or not re.fullmatch(r"[A-Za-z0-9]+", lane)
            or (lanes_dir.is_dir() and any(f.stem.split("_")[0].lower() == lane.lower() for f in lanes_dir.glob("*.py")))):
        return None
    globs = gm_cfg_globs(root)
    area = next((k for k, gl in globs.items() if any(x.startswith(gym + "/") for x in gl)), "gym" if "gym" in globs else None)
    row = next((r for r in size_rows(root) or [] if r["area"] == area), None)
    if not row or not row.get("max"):
        return None
    sizes = {}
    for f in sorted(lanes_dir.glob("*.py")) if lanes_dir.is_dir() else []:
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                sizes[f.stem.split("_")[0].lower()] = sizes.get(f.stem.split("_")[0].lower(), 0) + sum(1 for _ in fh)
        except OSError:
            continue
    if not sizes:
        return None if row["max"] > row["lines"] else (
            f"lane {lane} is new (no file under {gym}/lanes/), and the gym has {row['lines']:,} lines of its most of "
            f"{row['max']:,}: take the limit to the user before this hire")
    v = sorted(sizes.values())
    median = v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) // 2
    room = row["max"] - row["lines"]
    if room >= median:
        return None
    return (f"lane {lane} is new (no file under {gym}/lanes/), and the gym's room is {room:,} lines under its most of "
            f"{row['max']:,} while the {len(v)} lanes there have a median size of {median:,} lines: take the limit to "
            "the user before this hire")


def lane_builder_warning(state, roster, lane):
    """A warning when no checkpoint of a grader's new lane names a current builder (a BUILDER's badge on the roster,
    not revoked; one that has clocked out still counts), or None: the counted run's record can say `independence: met`
    only against that badge's line."""
    cps = state.get("checkpoints")
    named = [str(cp.get("builder") or "").strip() for cp in (cps if isinstance(cps, list) else [])
             if isinstance(cp, dict) and cp.get("lane") == lane]
    badges = [roster["badges"].get(b) for b in named if b]
    if any(b and b.get("role") == "BUILDER" and not b.get("revoked") for b in badges):
        return None
    why = (f"has no checkpoint (board.py checkpoint add --lane {lane} ... --builder <badge id>)" if not named
           else f"has a checkpoint that names no builder (board.py checkpoint set {lane} --builder <badge id>)" if not any(named)
           else f"has a checkpoint whose builder, {', '.join(b for b in named if b)}, is no current builder's badge "
                f"(board.py checkpoint set {lane} --builder <badge id>)")
    return (f"lane {lane} {why}: until it names one, this grader cannot be shown independent of anyone, and the counted "
            "run's record cannot say `independence: met`")


def workflow_args(a, kind, role, title):
    """{agents, total, budget} of a workflow hire, {} for the other kinds. Everything a workflow hire is refused for
    that its own command line shows; workflow_refusal has the rest."""
    given = [f"--{k}" for k in ("agents", "total", "budget") if getattr(a, k, None) is not None]
    if kind != "WORKFLOW":
        if given:
            raise Refused(f"{', '.join(given)} belong{'s' if len(given) == 1 else ''} to --kind workflow: add it, or leave "
                          f"{'it' if len(given) == 1 else 'them'} out for a {kind.lower()}")
        return {}
    if role not in WORKFLOW_ROLES:
        raise Refused(f"a workflow is never hired as a {role}: " + (
            "agents of one model that agree are one opinion, not a grade. Hire the grader as its own session "
            "(--title grader --kind session --lane <lane>)" if role == "GRADER" else
            "it has no worktree and no commits. Hire each builder on a badge and files of its own (--kind session or temp); "
            "a workflow reads, as a reviewer, a scout or a triager"))
    if a.budget is None:
        raise Refused("a workflow needs --budget: the tokens the run may spend, said before it starts (--budget 200k)")
    if a.agents is None:
        raise Refused("a workflow needs --agents: how many of its agents work at once (and --total for how many in the "
                      "whole run, when that is more)")
    other = [f"--{k.replace('_', '-')}" for k in ("adr", "limit", "base_check") if getattr(a, k, None)]
    if other:
        raise Refused(f"{', '.join(other)}: for a badge that commits, and a workflow commits nothing. Leave it out, or hire "
                      "a session or a temp for the change")
    agents, total = a.agents, a.agents if a.total is None else a.total
    if agents < 1 or total < agents:
        raise Refused(f"--agents {agents} at once and --total {total} in the run: at least 1, and the total no smaller than "
                      "what runs at once")
    return {"agents": agents, "total": total, "budget": parse_tokens(a.budget)}


def workflow_refusal(run, state, c, now):
    """Why this shift takes no workflow of this size now, as one line that names the way out, or None."""
    lim, board = (lambda k: _num(prof().get("limits." + k)) or 0), tool("board.py")
    most, whole = lim("workflow_agents"), lim("workflow_total")
    going = [b for b in headcount(c) if b["kind"] == "WORKFLOW"]
    busy = sum(_num(b.get("agents")) or 0 for b in going)
    if busy + run["agents"] > most:
        return (f"{run['agents']} agent(s) at once" + (f" beside the {busy:g} of {', '.join(b['id'] for b in going)}" if busy else "")
                + f" is past the profile's limits.workflow_agents ({most:g}): ask for fewer at once with more in --total"
                + (", wait for that run to clock out" if busy else "") + ", or the user raises the limit in the profile")
    if run["total"] > whole:
        return (f"{run['total']} agents in the run is past the profile's limits.workflow_total ({whole:g}): split the job "
                "into two runs, one after the other, or the user raises the limit in the profile")
    sh = state.get("shift") if isinstance(state.get("shift"), dict) else {}
    if sh.get("workflow_ok") is not True:
        return (f"the shift {shift_facts(state)[0]} has no workflow_ok: only the user allows a workflow. Ask, then record "
                f"the answer: `{board} shift set --workflow-ok --by <your badge id> --words \"<the user's own words>\"`")
    u = usage_facts(state, now)
    if u["old"] or u["at"] > now + 3600:  # a reading dated ahead of the clock would stay fresh until its date came
        return (f"a workflow is started on a fresh reading of the week's usage, and {usage_text(u, now)}: read it in the "
                f"app and record it, `{board} usage <percent>` (no older than {USAGE_FRESH_S // 3600} hours)")
    margin = max(lim("workflow_usage_margin"), 0)  # below zero it would let a run start past the stop
    if u["stop"] is None or u["last"] >= u["stop"] - margin:
        return (f"the week's usage is too near its stop for a workflow: {usage_text(u, now)}, and the profile's "
                f"limits.workflow_usage_margin keeps {margin:g} points free. Read the job with one temp instead, or ask "
                "the user")
    return None


def cmd_hire(a, d, now):
    key = load_key(d)
    state = read_state()
    kind = a.kind.upper()
    cards = title_cards()
    title = (getattr(a, "title", None) or "").strip().lower()
    if title:
        # --title sets the role: the card names it
        card = cards.get(title)
        if card is None:
            raise Refused(f"title {a.title!r}: the known titles are {', '.join(sorted(cards))} (a project adds one "
                          "as [titles.<name>] with like = \"<built-in>\" in .foundry/foundry.toml)")
        if card.get("problem"):
            raise Refused(f"title {title}: its card in the profile is broken: {card['problem']}")
        role = card["role"]
        if a.role and a.role.upper() != role:
            raise Refused(f"--title {title} is a {role} card and --role says {a.role.upper()}: give --title alone, or "
                          "the title whose card has that role")
    elif a.role:
        role = a.role.upper()
        if role not in ROLES or role in TOP:
            raise Refused(f"role {a.role!r}: hire one of {', '.join(r for r in ROLES if r not in TOP)}")
        title = role.lower()  # the role's own card
        card = cards.get(title) or {}
        if card.get("problem"):
            raise Refused(f"role {a.role}: its card in the profile is broken: {card['problem']}")
    else:
        raise Refused("hire needs --role or --title")
    if kind not in KINDS:
        raise Refused(f"kind {a.kind!r}: session, temp or workflow")
    run = workflow_args(a, kind, role, title)
    if role == "GRADER" and kind != "SESSION":
        raise Refused("a GRADER is its own session: a subagent of the manager is not independent of the build")
    if card.get("kinds") and kind.lower() not in card["kinds"]:
        raise Refused(f"title {title} is hired as {' or '.join(card['kinds'])}, not as a {kind.lower()}" + (
            " (its card's `kinds` in the profile says which; the built-in reviewer, scout and triager take one)" if run else
            ": its card says independent, and a subagent of the manager is not" if card.get("independent") else ""))
    if role == "GRADER" and not a.lane:
        raise Refused("a GRADER is hired for a lane (--lane G1)")
    model = (getattr(a, "model", None) or "").strip()
    flagged = flagged_of(title)
    if flagged is not None and not (flagged["model"] or flagged["trailer"]):
        raise Refused(f"[flagged.{title}] in the profile names neither a model nor a trailer: give it `model`, "
                      "`trailer` or both, or take the table out")
    if (flagged and flagged["model"] and model and model != flagged["model"]
            and not getattr(a, "force_model", False)):
        raise Refused(f"title {title} is flagged: its work is built on {flagged['model']} ([flagged.{title}] model), "
                      f"not {model}. Drop --model, or pass --force-model if the user said so")
    shas = list(dict.fromkeys(re.findall(r"[^\s,]+", a.base_check or "")))
    if a.base_check is not None and not shas:
        raise Refused("--base-check names no commit: give one sha or more, with commas between")
    forced = refuse_bad_files(a.files, a.force_files)
    eta_s = parse_job_eta(a.eta)  # refused here, before anything is reserved
    adr_taken = adr_numbers(main_checkout()) if a.adr else None  # git, asked before the lock: it can be slow
    identity = None if run else git_identity(main_checkout())  # what the repository's config holds before the job
    files = a.files or ""
    limit = parse_limit(a.limit)
    lane_filled = []
    if role == "GRADER" and a.lane:
        # a grader's files come from its lane: the contract, prereg and lane file, its LANES line, its
        # lane-inputs row and its collectors, added to what --files named. A builder on the lane gets none of them.
        have, _ = owned_patterns(files)
        lane_filled = [x for x in grader_lane_files(a.lane) if owned_patterns(x)[0][0] not in have]
        files = ", ".join(x for x in [files.strip().rstrip(",")] + lane_filled if x)
    size_ok = (a.size_ok or "").strip()
    if a.size_ok is not None and not size_ok:
        raise Refused("--size-ok is empty: give the user's own words that allow this hire, with when")
    gw = gym_room_warning(a.lane) if role == "GRADER" and a.lane else None
    if gw and not size_ok:
        raise Refused(gw + ". When the user has said to go on all the same, pass their own words with --size-ok \"...\"")
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        mgr = manager_of(key, roster, a.by, c)
        shift_id, crew_max = shift_facts(state)[0], crew_max_of(state)
        if crew_max is None:
            raise Refused(f"the shift {shift_id} has no crew_max in state.json; the manager sets the headcount per shift first")
        hc = headcount(c)
        if len(hc) >= crew_max:
            raise Refused(f"the shift {shift_id} is at its crew_max of {crew_max} "
                          f"({', '.join(b['id'] + ' ' + b['name'] for b in hc)}); clock someone out or raise crew_max with a note")
        no = workflow_refusal(run, state, c, now) if run else None
        if no:
            raise Refused(no)
        if role == "GRADER" and any(b.get("lane") == a.lane and b["role"] == "GRADER" for b in hc):
            raise Refused(f"lane {a.lane} already has a GRADER on this shift")
        seat = seat_arg(a)
        if seat and seat != RQ and any(b.get("vmdir") == seat for b in hc):
            raise Refused(f"the seat {seat} is held by another employee; one seat per employee "
                          "(a badge that queues through rq.py takes --rq, which many may share)")
        # the crew badge reads its hiring manager's own slot: the night manager appointed at 21:5x hires night crew,
        # a manager re-appointed with --this-slot keeps hiring for its slot near the boundary, and one appointed
        # with --slot hires for the slot it named from the appointment on; never a slot that has ended. A manager
        # badge with no slot recorded falls back to the clock look-ahead (hire_slot).
        hslot = hire_slot(rota_slots(state), mgr, now)
        # last of all under the lock, so a hire refused above uses no number up
        adr = {"adr": reserve_adr(d, main_checkout(), now, adr_taken)} if a.adr else {}
        # a temp (and a workflow) works in the session of the badge whose signed line hired it, as the roster holds it
        # now; never typed in. No session there: both stay empty, and the hire still goes through.
        hs = (mgr.get("session") or "") if kind in HOSTED else ""
        host = {"host_badge": mgr["id"] if hs else "", "host_session": hs} if kind in HOSTED else {}
        rec = mint(key, roster, prefix=PREFIX[kind], name=a.name, role=role, kind=kind,
                   state=state, now=now, slot=hslot, job=a.job, done_when=a.done_when or "", lane=a.lane or "", vmdir=seat,
                   files=files, eta_s=eta_s, by=mgr["id"], title=title,
                   **({"model": model} if model else {}), **({"base_check": shas} if shas else {}), **adr, **host,
                   **({"limit": limit} if limit else {}), **({"size_ok": size_ok} if gw else {}),
                   **({"git_identity": identity} if identity else {}), **run)
        write_roster(d, roster)
    plate(d, rec)
    print(f"hired {rec['id']} {rec['name']} ({title_text(rec)}, {kind.lower()}); crew {len(hc) + 1} of {crew_max} on {shift_id}")
    m_id, m_from = model_of(rec)
    if m_id:
        print(f"  model: {m_id} ({m_from}): set the session to it before it starts"
              + ("; a temp runs on the model its Agent call names" if kind == "TEMP" else
                 "; the script's agents run on the model the script names" if run else ""))
    e_level, e_from = effort_of(rec)
    if e_level:
        print(f"  effort: {e_level} ({e_from}): " + ("ask the user to open the session at it; the tool sets none"
              if kind == "SESSION" else "pass it when you start the agent; the tool sets none"))
    if flagged and flagged["trailer"]:
        print(f"  flagged title: every commit ends with `{flagged['trailer']}` (handin checks it); its commits get an "
              "in-depth review")
    if kind == "TEMP":
        print(f"  host: {rec['id']} works in {mgr['id']}'s session {hs} (from the roster at the hire)" if hs else
              f"  ! no host: {mgr['id']} has no session in the roster, so a build by this temp cannot be graded as "
              "independent")
    if run:
        print(f"  workflow: {workflow_text(rec)}; one badge, one of crew_max. It runs in "
              + (f"{mgr['id']}'s session {hs} and ends with it" if hs else
                 f"{mgr['id']}'s session, which the roster does not know, and ends with it"))
        print(f"  its cost: `{tool('board.py')} usage <percent> --badge {rec['id']} --when before` now, and `--when after` once it "
              "has handed in")
    if rec.get("adr"):
        print(f"  ADR {rec['adr']} reserved for {rec['id']} ({(d / ADR_COUNTER).as_posix()})")
    if lane_filled:
        print(f"  lane {a.lane}: the grader's files were filled from its lane: {', '.join(lane_filled)}")
    mb = main_branch()
    rc_b, tip = git(["rev-parse", "--short=10", mb], main_checkout())
    if rc_b == 0 and tip.strip() and not run:
        print(f"  base: {mb} is at {tip.strip()} now. A worktree cut there hands in as it is; one cut from another commit "
              f"(a branch of a branch, a reviewed commit) hands in with `handin --base <that commit>`, and its brief "
              "says so")
    for w in forced:
        print(f"  ! --force-files: {w}")
    if unchecked_note(a.files) and not run:  # its hand-in checks no file
        print(f"  ! files: {unchecked_note(a.files)}")
    for w in vendored_warnings(a.files):
        print(f"  ! vendored: {w}")
    for w in report_path_warnings(a.files, a.job, a.done_when):
        print(f"  ! report path: {w}")
    for w in harness_warnings(a.files, kind):
        print(f"  ! harness config: {w}")
    for x in size_lines(files) if not run else []:
        print(f"  {x}")
    if gw:
        print(f"  ! gym room: {gw.split(': take the limit')[0]}; hired on the user's words: \"{size_ok}\"")
    elif role == "GRADER" and a.lane and (unread := gm_unread()):
        print(f"  ! gym room: not checked for lane {a.lane}: {unread}")
    elif size_ok:
        print("  --size-ok was not needed (it is for a grader's new lane that does not fit the gym's size); not kept")
    for w in overlap_warnings(rec, files, c):
        print(f"  ! overlap: {w}")
    bw = lane_builder_warning(state, roster, a.lane) if role == "GRADER" and a.lane else None
    if bw:
        print(f"  ! no builder: {bw}")
    text = brief(rec, mgr, state)
    if kind == "SESSION":
        print(f"  {write_start_here(d, rec, text)}")
        # the line just above the badge line
        print(f"  assign first: record the session (`{tool()} assign {rec['id']} --session local_...`) before you send "
              "this badge to a session that is already open; one you start with this brief is assigned as soon as its id is "
              "known. Paste the badge line whole; a session that still holds a badge gets its next job only "
              "after it clocks out (`assign --dry-run` says first whether it may take one)")
    print(f"badge: {rec['line']}")
    print("\n--- brief (" + ("for the session that starts the script" if rec.get("kind") == "WORKFLOW" else
                            "paste into start_session's prompt or the Agent prompt") + ") ---")
    print(text)
    return 0


def cli_session_warning(session):
    """A warning when `session` is local_ plus this process's CLAUDE_CODE_SESSION_ID: that is the CLI's
    own id, not the desktop app's session id, so a message sent to it reaches no one. None otherwise."""
    cli = os.environ.get("CLAUDE_CODE_SESSION_ID", "").strip()
    if session and cli and session.strip() in (cli, "local_" + cli):
        return (f"warning: --session {session} is this process's CLAUDE_CODE_SESSION_ID, the CLI's id, not the app's "
                "session id; messages to it reach no one. Take the id from get_session \"self\" (its local_… id) and "
                "run office.py assign <id> --session local_… again.")
    return None


def cmd_assign(a, d, now):
    warn = cli_session_warning(a.session)
    if warn:
        print(warn)
    with locked(d):
        roster = read_roster(d)
        rec = roster["badges"].get(a.id)
        if not rec:
            raise Refused(f"no badge {a.id}")
        if rec["kind"] == "WORKFLOW":
            raise Refused(f"{a.id} is a workflow: it has no session of its own and runs in its host's ({host_words(rec)}). For a "
                          "run in another session, hire that session (--kind session) for the job")
        c = crew(d, now)
        by = None
        if getattr(a, "by", None):  # optional: when given, it is the manager's line, never a founder's
            by = manager_of(load_key(d), roster, a.by, c)["id"]
        live = {b["id"]: b for b in holders(c, a.session, (a.id,))}
        held = [b for b in roster["badges"].values() if b["id"] != a.id and b.get("session") == a.session]
        why = None
        for b in held:
            if b["id"] in live:
                why = f"session {a.session} already holds {b['id']} ({b['name']}); one badge per session"
            elif rec["role"] == "GRADER" and b["role"] in ("BUILDER", "MANAGER") and ((b.get("lane") or "") in ("", rec.get("lane"))):
                why = f"session {a.session} built as {b['id']}; it cannot grade lane {rec.get('lane')}"
            if why:
                break
        gone = retired_sessions(read_events(d)).get(a.session)  # an archived session takes no new badge
        if gone and not why:
            why = (f"session {a.session} was archived when {gone.get('for')} retired (recorded by {gone['id']} at "
                   f"{hhmm(gone['at'], now)}): an archived session takes no new badge; give {a.id} a fresh session")
        if a.dry_run:
            # what the session has held, so a grader's bench is picked before the hire, not after
            print(f"session {a.session} has held {len(held)} badge(s)" + (":" if held else ""))
            for b in held:
                print(f"    {b['id']} {b['name']} {b['role'].lower()}" + (f" lane {b['lane']}" if b.get("lane") else "")
                      + (" (on the clock)" if b["id"] in live else ""))
            built = sorted({b.get("lane") or "(no lane: counts for every lane)" for b in held
                            if b["role"] in ("BUILDER", "MANAGER")})
            print("built: " + (", ".join(built) if built else "nothing"))
            print(f"dry run: assign {a.id} would be " + (f"refused: {why}" if why else "taken") + "; nothing written")
            return 3 if why else 0
        if why:
            raise Refused(why)
        old, rec["session"] = rec.get("session"), a.session
        write_roster(d, roster)
        # the time clock keeps each change of a badge's session, so host --backfill can show a session at a hire
        # (logged under the manager's id when --by is given, else "office": never as the badge being heard)
        append_event(d, {"at": now, "id": by or "office", "ev": "assign", "for": a.id, "old": old, "new": a.session})
    print(f"{a.id} is session {a.session}")
    return 0


def other_model_commits(a):
    """{full sha: the commit's message} for amend --other-model: commits whose trailer names the model that built them,
    which the manager lets pass one by one, with a reason. {} when it is not given."""
    why, names = " ".join((a.why or "").split()), re.findall(r"[^\s,]+", a.other_model or "")
    if a.other_model is None:
        if a.why is not None:
            raise Refused("--why goes with --other-model: the reason a commit built on another model is let pass")
        return {}
    if not names or not why:
        raise Refused("--other-model names the commits (SHA,SHA), and --why says how you know that the model their trailer "
                      "names did build them")
    top, shas = main_checkout(), []
    for s in names:
        rc, full = git(["rev-parse", "--verify", "--quiet", s + "^{commit}"], top)
        if rc != 0 or not full.strip().startswith(s.lower()):  # a branch's name would move on to commits nobody read
            raise Refused(f"--other-model {s}: no one commit here has this sha; quote it from the hand-in's PROBLEM")
        shas.append(full.strip())
    rc, said = show_commits(top, ["-s"], shas)
    if rc != 0 or any(s not in said for s in shas):
        raise Refused("--other-model: git could not read the commits' messages")
    return said


def allow_other_model(rec, said, why, by, now):
    """Keep on the badge that the manager lets these commits pass with another model's trailer. Refused for a badge whose
    title asks for none, and for a commit that names no model."""
    fl = flagged_of(title_of(rec))
    if not (fl and fl["trailer"]):
        raise Refused(f"--other-model: the title {title_of(rec)} asks for no trailer ([flagged] in the profile), so {rec['id']}'s "
                      "commits need no allowance")
    kept = dict(rec.get("other_model") or {})
    for s, text in said.items():
        line = other_trailer(text, fl["trailer"])
        if not line:
            raise Refused(f"--other-model {s[:8]}: its message names no other model. It ends with a line of the same key as "
                          f"`{fl['trailer']}`, with the model that built it, before it can be let pass")
        kept[s] = {"trailer": line, "why": why, "by": by, "at": now}
    return kept


def cmd_amend(a, d, now):
    """The manager widens or rewords a badge's job mid-shift: the roster record changes and the time clock
    keeps what it was. The event is logged under the manager's id, so it does not count as the employee being heard."""
    limit = parse_limit(a.limit)
    eta_s = parse_job_eta(a.eta) if a.eta else None  # every argument is read before the lock is taken
    if not (a.job or a.add_files or a.set_files or a.done_when or a.eta or a.seat or a.rq or limit
            or a.other_model is not None or a.why is not None):
        raise Refused("amend needs at least one of --job, --add-files, --set-files, --done-when, --eta, --seat, --rq, --limit, "
                      "--other-model")
    other = other_model_commits(a)
    # it changes what the hand-in check lets pass, not the job: it holds for a badge that has clocked out too
    allow_only = bool(other) and not (a.job or a.add_files or a.set_files or a.done_when or a.eta or a.seat or a.rq or limit)
    if a.add_files and a.set_files:
        raise Refused("--add-files widens, --set-files replaces: give one")
    forced = refuse_bad_files(a.add_files or a.set_files, a.force_files)
    key = load_key(d)
    with locked(d):
        roster = read_roster(d)
        c = crew(d, now)
        mgr = manager_of(key, roster, a.by, c)
        rec = roster["badges"].get(a.id)
        if not rec or rec["role"] in TOP:
            raise Refused(f"no employee badge {a.id}")
        me = next(b for b in c["badges"] if b["id"] == a.id)
        if me["result"] in CLOSED and not me["on"] and not allow_only:  # a closed badge never clocks in again to read the amend
            raise Refused(f"{a.id} clocked out as {me['result']}: that badge is closed and cannot clock in again, so an "
                          f"amend would reach no one. {CLOSED_REMEDY[None]}, with a new brief for the new work")
        if rec.get("revoked") or me["status"] in ("OUT", "REVOKED") and not allow_only:
            raise Refused(f"{a.id} is clocked out; hire again instead of amending")
        if limit and rec["kind"] == "WORKFLOW":
            raise Refused(f"--limit: {a.id} is a workflow and commits nothing, so there are no lines to count. Leave it out")
        handed = [e for e in read_events(d) if e["id"] == a.id and e["ev"] == "handin" and e.get("ok")
                  and e["at"] >= (me["in_at"] or 0) and e["at"] <= now]
        was = {}
        if a.job:
            was["job"], rec["job"] = rec.get("job", ""), a.job
        if limit:  # the areas named change; the others keep their limit
            was["limit"], rec["limit"] = rec.get("limit") or {}, {**(rec.get("limit") or {}), **limit}
        if a.done_when:
            was["done_when"], rec["done_when"] = rec.get("done_when", ""), a.done_when
        if a.add_files:
            was["files"] = rec.get("files", "")
            rec["files"] = ", ".join(x for x in (rec.get("files", ""), a.add_files) if x)
        if a.set_files:  # a wrong pattern is dropped, not only joined by the right one
            was["files"], rec["files"] = rec.get("files", ""), a.set_files
        if a.eta:
            was["eta_s"], rec["eta_s"] = rec.get("eta_s", 0), eta_s
        seat = seat_arg(a)
        if seat:
            if seat != RQ and any(b.get("vmdir") == seat and b["id"] != a.id for b in headcount(c)):
                raise Refused(f"the seat {seat} is held by another employee; one seat per employee")
            was["vmdir"], rec["vmdir"] = rec.get("vmdir", ""), seat
        if other:
            was["other_model"], rec["other_model"] = (rec.get("other_model") or {},
                                                      allow_other_model(rec, other, " ".join(a.why.split()), mgr["id"], now))
        append_event(d, {"at": now, "id": mgr["id"], "ev": "amend", "for": a.id, "was": was,
                         "now": {k: rec[k] for k in was}})
        write_roster(d, roster)
    print(f"{a.id} amended by {mgr['id']}: {', '.join(was)}")
    for k in was:
        for x in [rec[k]] if k != "other_model" else [f"{s[:8]} `{v['trailer']}`: {v['why']}" for s, v in rec[k].items()]:
            print(f"    {k}: {x}")
    if allow_only:
        print(f"the hand-in check lets these commits pass now, with a warning that gives your reason. {a.id} runs `handin` again, or "
              f"you do: `{tool()} handin --badge \"<its line>\" --by \"<your line>\" --repo <its worktree>`. A commit that is "
              "reworded or rebased has another sha and needs this again")
        return 0
    if handed:
        print(f"  ! {a.id} handed in at {hhmm(handed[-1]['at'], now)}: if it clocks out as done before it reads this, "
              "the badge closes and the new work needs a new hire")
    for w in vendored_warnings(a.add_files or a.set_files):
        print(f"  ! vendored: {w}")
    for w in forced:
        print(f"  ! --force-files: {w}")
    if (a.add_files or a.set_files) and rec["kind"] != "WORKFLOW" and unchecked_note(rec.get("files", "")):
        print(f"  ! files: {unchecked_note(rec.get('files', ''))}")
    if a.job or a.done_when or a.add_files or a.set_files:  # the amended brief against the amended files
        for w in report_path_warnings(rec.get("files", ""), rec.get("job", ""), rec.get("done_when", "")):
            print(f"  ! report path: {w}")
    if a.add_files or a.set_files:  # the amended files on a temp badge
        for w in harness_warnings(rec.get("files", ""), rec.get("kind", "")):
            print(f"  ! harness config: {w}")
        for w in overlap_warnings(rec, a.add_files or a.set_files, c):
            print(f"  ! overlap: {w}")
    if start_here(d, rec).is_file():
        print(f"  {start_here(d, rec).as_posix()} still holds the brief as it was at the hire: change it by hand if no session "
              "has read it yet")
    if rec["kind"] == "WORKFLOW":
        print(f"  ! agents already running have the old text: this reaches {a.id} only if its script has not started. Its "
              f"agents and budget stay as hired ({workflow_text(rec)}); for others, clock it out and hire again")
    else:
        print(f"tell {a.id} ({rec.get('session') or 'no session recorded'}) by message: the badge line is unchanged")
    print_brief(rec, mgr)
    return 0


def print_brief(rec, mgr):
    """The badge line and the brief as `hire` printed it, from the roster record as it is now."""
    print(f"badge: {rec['line']}")
    print("\n--- brief (" + ("for the session that starts the script" if rec.get("kind") == "WORKFLOW" else
                            "paste into start_session's prompt or the Agent prompt") + ") ---")
    print(brief(rec, {"id": rec.get("by") or mgr["id"]}, safe_state()[0]))


def cmd_brief(a, d, now):
    """The manager reprints a badge's line and full brief, for a bench re-badge or a refused
    start_session, instead of rebuilding it by hand. Read-only."""
    key = load_key(d)
    roster = read_roster(d)
    mgr = manager_of(key, roster, a.by, crew(d, now))
    rec = roster["badges"].get(a.id)
    if not rec or rec["role"] in TOP:
        raise Refused(f"no employee badge {a.id}")
    if rec.get("revoked"):
        print(f"note: {a.id} is revoked; hire again for new work")
    print_brief(rec, mgr)
    return 0


if __name__ == "__main__":
    sys.exit(part_main("office_hire.py", __doc__))
