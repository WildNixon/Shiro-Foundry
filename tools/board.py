#!/usr/bin/env python3
"""Shiro Foundry progress map: where the project is, kept by hand and checked against the gym.

    python board.py          build the map (paths.map) from the state (paths.state) and the gym's series
    python board.py init     write a starter state.json when none exists (refuses to overwrite), then build
    python board.py check    build, then print the shift-start summary and every warning
                             (check --no-build writes nothing: the form an employee uses)
    python board.py open     build, then open the map in the browser
    python board.py promote  when every block of the shift is done or skipped: move queue[0] into
                             "shift" and its blockers into "blockers", write state.json, rebuild
    python board.py brief    one compact JSON for the manager skill (Now, the rota slot, the shift,
                             the next block, the crew, what needs attention, the last day's runs, the shared
                             resource's seats, usage, open checkpoints, rounds, flow.py's width lines, failures and decisions, warnings);
                             writes nothing. Long texts are cut; `brief --full` prints everything whole;
                             `brief --keys crew,resource` only those keys. Warnings come first; exit 1 =
                             warnings present
    python board.py note --by MGR-1 "text"     add a note at the top of state.notes, rebuild
    python board.py fail --what "text" [--lane L --run-id R --verdict V --plan P --owner O --from R12,R13]
                             file the next F<nnn> in state.failures, rebuild
    python board.py rr --kind review --by "TMP-1 x" --topic "text" [--report P --commit C
                             --finding "a | b" --action "a | b"]   file the next RR<nnn>, rebuild
    python board.py usage 12 [--stop 80] [--reset 2030-01-07T01:00-06:00] [--badge WFL-01 --when before|after]
                             record the week's usage (percent) for the usage chart, rebuild. --badge and
                             --when mark it as the reading before or after that badge's run: with both, this
                             command and `brief` (usage.runs) print the difference
    python board.py block 3 done [--note "text"]   set block 3 of the current shift, rebuild
    python board.py decide ask --by FDR-1 --question "text" [--options "a | b"] [--recommend "a"]
                             [--needed-before M12] [--brief docs/decisions/D7-x.md] [--asked-by MGR-3]
                             file the next D<n> in state.decisions (a question only the user answers), rebuild.
                             --asked-by is whose question it is, when that is not who files it
    python board.py decide answer D7 --words "the user's own words" [--said-in <session>]
                             record the answer (empty words are refused), and the session the words were typed in
    python board.py decide withdraw D7 --note "text"                   the question no longer needs an answer
    python board.py decide withdraw D7 --words "the user's own words" [--note "text"]
                             an answered decision the user takes back: it reads withdrawn, keeps its answer, and keeps
                             these words beside it. The new question is a new decision
    python board.py decide adopt D2 [--by MGR-1] [--needed-before M3]
                             a register entry for a decision the roadmap's table already names, under the same
                             id: the question from its row, answered where the roadmap says Decided, else open
                             (refused, exit 2, when the register has the id or the roadmap does not). `decide
                             ask` prints what a new question still needs (its row in the roadmap's decisions table,
                             which `check` asks for too, then its node and link in the road graph); it takes the id after the highest of the register and the roadmap together (the
                             ids are the profile's roadmap.decision_id; --id <id> names one where that is not a
                             prefix and a number)
    python board.py decide adopt D2 --refresh
                             read an adopted entry again from the roadmap's row: only one adopted by `roadmap`
                             itself (init, or adopt with no --by) that nobody answered or withdrew here. `decide
                             withdraw` also takes an answered entry adopted from a roadmap that no longer names it
    python board.py decide list [--open]       the register, newest first; writes nothing
    python board.py log add --by MGR-1 --title "text" [--slot day] [--done "a | b"] [--not-done "a | b"]
                             [--verdicts "G1 PASS | G2 FAIL"] [--commits a,b] [--next "text"]
                             [--crew-file crew.json | --crew "a | b"]
                             a log entry at the top of state.log, dated from the clock; --crew-file takes the
                             JSON list office.py end-shift --out wrote
    python board.py now [--headline "text"] [--position "text"] [--tree <sha>|auto]
                             set Now (at least one of the three). --tree auto is the last commit on this
                             branch that is not only records (the map's files, reports, notes, run records)
    python board.py rota set --date 2030-01-02 --slot day [--shift ID] [--manager MGR-2] [--ends 16:00]
                             [--note "text"]      write or update that day's slot entry (an empty --ends or
                             --note takes the key out)
    python board.py rota slots [--rr-min 90]
                             write each slot's research-and-review window from its start (default: the
                             profile's slots.review_window_min), and set rota.rr_since to now when it is
                             missing: the check holds every later slot to its window
    python board.py rota slots --from-profile [--rr-min 90]
                             take the slots' ids and start times from the profile's [slots] into the state, which is
                             the copy in force (the check says when the two differ), each with its window from the
                             new start, as long as it was; rota.rr_since stays as it is
    python board.py checkpoint add --lane G1 --milestone M1 [--builder EMP-3] [--grader EMP-4] [--note "text"]
                             [--block 3]          a gym checkpoint (and "checkpoint": G1 on block 3 of the
                             shift); a grader who is the builder is refused
    python board.py checkpoint set G1 [--builder ID] [--grader ID] [--note "text"]
    python board.py blocker add --what "text" --owner "the user" [--needs D7] [--shift ID]
                             a blocker; standing unless --shift ties it to a shift (promote drops it then)
    python board.py blocker rm 2|"start of its text" --note "text" [--by MGR-1]
                             remove it; what it was and the note go to state.notes
    python board.py checklist add "text" | done 2 | rm 2 | reset
                             the list the next manager walks: add a line, tick one, remove one, clear the ticks
    python board.py shift set [--crew-max 4] [--heavy-ok yes|no] [--milestone M1] [--when "text"] --by MGR-1
                             --words "the user's own words"
                             the current shift. crew_max and heavy_ok are the user's numbers: --words is
                             required with them, and is appended to the shift's `when` with the time
    python board.py shift set --workflow-ok [--off] --by MGR-1 --words "the user's own words"
                             the user allows workflows on this shift (--off: no longer), recorded the same way;
                             office.py hire --kind workflow is refused without it. A queue entry has the key
                             workflow_ok, and promote carries it
    python board.py shift blocks --file blocks.json
                             replace the current shift's blocks with a JSON list, before its work begins
                             (refused once a block is done, skipped, partial or in progress)
    python board.py queue add --file shift.json [--at 1] | rm ID --note "text" | move ID 1 | list
                             the later shifts. A queued shift has id, title, crew_max and blocks (each with a
                             title); ids are unique across the shift and the queue; place 1 is promoted next.
                             list writes nothing
    python board.py rounds open --id R1 --lane <lane or check> --cap 5 --by MGR-1 [--until-dry 2]
                             a loop of fix or review rounds, stated before round one. Each round's value is a number
                             that should fall (failures left, findings open); with --until-dry N it is how many new
                             things the round found. One open loop for a lane: a late open is refused (exit 3)
    python board.py rounds add R1 --value 3 --commit <sha> [--by EMP-3]
                             the round that ran on that commit, then GO ON, DONE or STOP with the reason. A value of 0
                             is DONE. STOP: at the cap; after two rounds in a row with no strict fall (two rises among
                             them); with --until-dry N only at the cap or after N rounds in a row that found nothing
                             new. A STOP files one failure with the series, and add is refused (exit 3) from then on
    python board.py rounds cap R1 --cap 8 --words "the user's own words" [--by MGR-1]
                             raise the cap on the user's words. It lifts a STOP, and the rows of rounds are counted
                             afresh from there
    python board.py rounds close R1 --note "why" [--by MGR-1]      the loop has ended; its lane may have a new one
    python board.py rounds status R1 | list [--open]               where it stands, every round; writes nothing
    python board.py milestone set M1 --status done|partial|in-progress|planned [--note "text"]
                             [--force --words "the user's own words"] [--title "text" --lane G1]
                             a milestone's status. done is refused unless its lane (its own, its
                             checkpoint's, or its state.lanes row) has PASS as its latest counted verdict in
                             the gym's series; --force records the user's override. --title and --lane add a
                             milestone the list does not have yet; for one it has, another --lane is refused
                             (exit 3) unless --force --words records the change (`forced` keeps `lane_was`)
    python board.py milestone sync [--prune]
                             add every milestone the roadmap's tables name and the state lacks (planned, the
                             roadmap's title and lane), and rewrite the title and lane of a planned one nothing
                             has touched (no note, checkpoint, forced record, shift or log entry) from its row.
                             --prune removes the planned, untouched ones the roadmap no longer names. `init` adds
                             the roadmap's milestones and decisions when a roadmap is there, unless it is still
                             the starter founder.py wrote (first line <!-- STARTER); `milestone set` of a new id
                             the roadmap names adds the others too
    python board.py pending  the edits held while the main checkout was frozen; writes nothing
    python board.py stamp    the time now, as state.json writes it (use it instead of calling `date`
                             from a script, so every stamp has the same form and zone)
    python board.py selftest the tool's own cases on made-up inputs, in the Shiro Foundry repository
                             (tests/board_selftest.py); a project's copy has none and exits 3

Exit codes of an edit command: 0 written (or held, see below), 2 the command cannot be read or names something
the state does not have, 3 a rule refuses it (a linked worktree, a milestone done whose lane has not passed, a
grader who is the builder, blocks replaced after work began), 4 held under a hold that looks dead, 5 not held
(the office's lock was busy: run it again).

Damaged input (a key of the wrong kind, a file cut short or not UTF-8) never stops the map: the build reads around it,
names each part as a warning and leaves the file as it is (STATE_SCHEMA, normalize). An edit works on the file's own
content: it keeps what it does not understand, is refused with exit 2 when it needs the damaged part, and never writes
anything a later build cannot read. A state that is not JSON in UTF-8 stops every command with one line and exit 1. An
error nothing foresaw is one line naming a file and exit 2; FOUNDRY_DEBUG=1 shows its traceback.

The map shows the latest board.page_entries (50) log entries, notes and closed failures; older ones are on the page
beside it (progress-map-older.html), which it links. The state itself is never trimmed.

While a counted sweep or a single counted run holds or waits for the shared resource (a queue id <badge>-sweep,
or <badge>-counted[-<lane>]), or while the office's freeze marker is on (office.py freeze on: freeze.json in the
office, how a project with no shared resource marks a counted run), nothing in the main checkout may change: a
counted run samples the tree, and a change under it, tracked or not, voids the run. So in the main checkout,
during either: build and check print but do not rewrite the map, init and promote are refused, and every edit
command (note, usage, block, fail, rr, decide, log, now, rota, checkpoint, blocker, checklist, shift, queue,
rounds, milestone) is checked, then held in the office's pending-state.jsonl and applied with its own time by the next
writing command run in the main checkout after the run (exit 0: held). A held edit keeps the JSON of a --file it
was given, the commit `--tree auto` meant, and the item a number named (`blocker rm 2`, `checklist done 2`, `block 3
done`, `checkpoint add --block 3`, `queue move ID 2`, `queue add --at 2`: the number is read against the state as it
is written, the one the check prints, and kept as the blocker's or line's text, the block's title, the queued
shift's id). A held `decide ask` keeps the id it printed, and an edit that names a decision (`decide answer`,
`decide withdraw`, `blocker add --needs`) the question it was made for. It is checked against the state as it will be after the edits already held, and at the replay it finds
its item again; one whose item is gone, or cannot be told from another, stays in the file with the reason while the
later ones are applied. Every held edit has an id, and the state keeps the id of the last one replayed (`_applied`),
so a replay cut short between the two writes never applies an edit twice. A run in a worktree neither holds nor applies: the held edits are
the main checkout's. A counted run whose hold is past its own limit, or a freeze past its own, is probably dead
(the host restarted): edits are still held, but they exit 4 and say DEAD?, until the manager frees the lock with
rq.py force-release or ends the freeze with office.py freeze off --by "<the manager's line>". A project with no shared resource
(resource.name empty) has no queue; only the freeze marker holds its edits.

The hand-edited part is the state (Now, the shift plan, the queue of later shifts, blockers, the block log,
milestone and phase statuses, the rota, gym checkpoints, failures, notes, the research-and-review results each
rota slot's window produces, and the decisions that wait on the user); the edit commands above write it, and
write_state is its one writer.
Lane facts (verdict, n, run id, date) are read from the gym's series files and never typed in; the crew (who
is on the clock, their job, % and approximate finish) is read from the crew office (office.py); the road to
the goal (each requirement's status, the release stages) is read from the tables of the roadmap, a stage's exit
cell by flow.py's own reader (full IDs, runs, short lists, "every P0", late stages and the goal row). The builder
warns when they disagree, so a stale map announces itself. A project with no gym folder, no roadmap or no
state yet still gets a map and a brief: each missing input is one line under Needs attention.
Every path, name and limit comes from the project profile (foundry_profile.py). The map and the check print
tool commands relative to the checkout (python <paths.tools>/board.py; the profile's commands.python when it is
set); board.absolute_commands = true prints the host's absolute paths. Standard library only (the badge plates
are drawn by office.py); no network; only the state, the map and the map's page of older entries are written.
"""

import contextlib
import datetime as dt
import json
import os
import re
import sys
import types
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import foundry_profile as fp  # noqa: E402
import office  # noqa: E402  the crew office (badges, the time clock), next to this script
# the parts: each has only the parts named before it. Any name of theirs is one of this module's too (Board, below)
import board_state  # noqa: E402
import board_facts  # noqa: E402
import board_edits  # noqa: E402
import board_render  # noqa: E402
from board_state import (  # noqa: E402
    BOARD, counted_holds, dev_hold, EDITS, freeze_facts, GOAL, has_resource, hold_why, lane_key, local_dt,
    NOT_PASSING, OFFICE, OUT, out_name, P, parse_or_none, pending_file, PROJECT, read_state, reading_once, refuse,
    REQ_MET, ROADMAP, ROADMAP_REL, ROOT, running_warning, STATE, state_lock, sweep_hold, TOP, TOP_ROLES,
    unmarked_hold, usage_of, usage_runs, worktree_write_refusal, write_targets)
from board_facts import (  # noqa: E402
    attention, check_item, failure_for, loop_line, loop_open, loop_series, loop_values, loop_verdict, loops_of,
    open_decisions, pass_lanes, read_resource, read_roadmap, recent_runs, rr_window, untriaged, usage_stop)
from board_edits import (  # noqa: E402
    apply_pending, edit_state, gm_desk, held_settled, hold_edit, init_state, promote, read_inbox, read_pending, ref_slot,
    REF_WORDS, two_ways)
from board_render import build, drawn_name, MapNotDrawn  # noqa: E402

PARTS = (board_state, board_facts, board_edits, board_render)


class Board(types.ModuleType):
    """This module as another tool or a test sees it: every name of the parts is one of board's, wherever it is
    kept. A part has its own copy of each name it takes from another, so a name set here (board.STATE = a scratch file) is
    set in every part that has it, and whatever reads it reads the new one."""

    def __getattr__(self, name):  # only for a name this module does not have itself
        for part in PARTS:
            if name in vars(part) and not name.startswith("__"):
                return vars(part)[name]
        raise AttributeError(f"module {self.__name__!r} has no attribute {name!r}")

    def __setattr__(self, name, value):
        has = [part for part in PARTS if name in vars(part)]
        for part in has:
            setattr(part, name, value)
        if name in vars(self) or not has:
            super().__setattr__(name, value)


sys.modules[__name__].__class__ = Board


def check(state, lanes, facts, warns, now, crew, rebuilt=True):
    S = state
    blocks = S.get("shift", {}).get("blocks", [])
    up = next((b for b in blocks if (b.get("status") or "pending") in ("pending", "in-progress", "partial")), None)
    age_h = (now - (parse_or_none(S.get("updated")) or now)).total_seconds() / 3600
    print(f"{PROJECT} progress map, shift-start check at {now:%Y-%m-%d %H:%M}")
    print(f"  state updated {S['updated']} ({age_h:.0f} h ago)")
    # a counted run is refused on an untracked file too, so "clean" alone would promise too much
    loose = f", {len(facts['untracked'])} untracked" if facts.get("untracked") else ""
    print(f"  tree {facts['branch']} {facts['head']} {'dirty' if facts['dirty'] else 'clean'}{loose}; last commit {facts['last_date']} \"{facts['last_subject']}\"")
    print(f"  now: {S['now']['headline']}")
    print(f"       {S['now']['position']}")
    print(f"  shift: {S.get('shift', {}).get('title', '')}")
    if up:
        print(f"  next block: {up.get('time')} {up.get('title')}\n       done when: {up.get('done_when')}")
    elif S.get("queue"):
        print(f"  next block: none pending; promote the next queued shift ({BOARD} promote)")
    else:
        print("  next block: none pending; write the next shift plan")
    if S.get("shift", {}).get("before_start"):
        print("  before the first block:")
        for x in S["shift"]["before_start"]:
            print(f"    - {x}")
    queue = S.get("queue", [])
    print(f"  queue: {len(queue)} shift(s) after this one")
    for i, q in enumerate(queue, 2):
        print(f"    {i}. {q.get('id')}: {q.get('title', '')[:90]} ({q.get('when', '')})")
    print(f"  blockers: {len(S.get('blockers', []))}")
    for b in S.get("blockers", []):
        print(f"    - {b.get('what', '')}")
    decs = open_decisions(S)
    print(f"  decisions open: {len(decs)}")
    for d in decs:
        print(f"    {d.get('id')} {str(d.get('question', ''))[:100]}"
              + (f" (needed before {d['needed_before']})" if d.get("needed_before") else ""))
    shift = S.get("shift", {})
    slot, s0, s1 = crew["slot"]
    entry = next((e for e in (S.get("rota") or {}).get("days", [])
                  if isinstance(e, dict) and e.get("date") == f"{local_dt(s0):%Y-%m-%d}"), {}).get(slot) or {}
    print(f"  rota: {slot} slot {local_dt(s0):%H:%M}-{local_dt(s1):%H:%M}; on the rota: {entry.get('shift') or 'nothing'}"
          f"; crew_max {shift.get('crew_max', 'not set')}; heavy work {'pre-approved' if shift.get('heavy_ok') else 'asks first'}"
          f"; workflows {'allowed' if shift.get('workflow_ok') else 'ask first'}")
    on = [b for b in crew["badges"] if b["on"] or b["status"] == "HIRED"]
    print(f"  crew ({len(on)}; {OFFICE} roster for the full list):")
    for b in sorted(on, key=lambda b: (b["role"] not in TOP_ROLES, b["id"])):
        eta = f", finish ~{local_dt(b['eta']):%H:%M}" if b["eta"] and b["role"] not in TOP_ROLES else ""
        print(f"    {b['id']} {b['name']} {b['role'].lower()}: {b.get('status_text') or b['status']} {b['pct']}%{eta}; {b.get('job', '')[:80]}")
    print(f"  checkpoints: {len(S.get('checkpoints', []))}")
    for cp in S.get("checkpoints", []):
        l = lanes.get(cp.get("lane", ""))
        print(f"    {cp.get('lane')} for {cp.get('milestone')}: latest {(l or {}).get('verdict') or 'no run'}; "
              f"prereg {'yes' if l and l['prereg'] else 'no'}; builder {cp.get('builder', '?')}; grader {cp.get('grader') or 'none'}")
    loops = [x for x in loops_of(S) if loop_open(x)]
    if loops:
        print(f"  rounds open: {len(loops)}")
        for x in loops:
            print(f"    {loop_line(x)}")
    fails = [f for f in S.get("failures", []) if f.get("status", "open") in ("open", "planned")]
    print(f"  failures open or planned: {len(fails)}; reported, not triaged: {len(untriaged(S, crew))}")
    for f in fails:
        print(f"    {f.get('id')} [{f.get('status', 'open')}] {f.get('what', '')[:90]}")
    reqs, stages = read_roadmap()
    p0 = Counter(s for q, s in reqs.values() if q == TOP)
    if ROADMAP.is_file():
        print(f"  road to {GOAL} ({ROADMAP_REL}): {TOP} met {sum(p0[s] for s in REQ_MET)} of {sum(p0.values())}, "
              f"{p0['Part']} part-way, {p0['Planned']} planned, {p0['Open']} open; "
              + ", ".join(f"{st['id']} {st['met']}/{len(st['ids'])}" for st in stages))
        stale, unnamed = pass_lanes(lanes)
        print(f"    PASS rows on a lane not passing now: {len(stale)} ({sum(1 for r in stale if r['p'] == TOP)} {TOP}); "
              f"PASS with no lane named: {len(unnamed)}")
    else:
        print(f"  road to {GOAL}: no roadmap yet ({ROADMAP_REL})")
    print("  checklist:")
    for i, c in enumerate(S.get("checklist", []), 1):
        line, ticked = check_item(c)
        print(f"    {i}. {'[x] ' if ticked else ''}{line}" + (f" (ticked {ticked[:16].replace('T', ' ')})" if ticked else ""))
    attn = attention(S, lanes, crew, read_resource(crew, now), now)
    print(f"  needs attention: {len(attn)}")
    dev = dev_hold()
    if dev:
        print(f"  dev, not counted: {', '.join(dev)}")
    for _, group, text, _ in attn:
        print(f"    [{group}] {text[:200]}")
    if warns:
        print(f"  WARNINGS ({len(warns)}):")
        for w in warns:
            print(f"    ! {w}")
    else:
        print("  warnings: none; the state agrees with the gym series and the git tree")
    print(f"  map: {drawn_name()} ({'rebuilt' if rebuilt else 'not rebuilt'})")
    return 1 if warns else 0


def rounds_read(args):
    """`rounds status R1` and `rounds list [--open]`; reads only."""
    if not (args[0] == "status" and len(args) == 2 or args[0] == "list" and args[1:] in ([], ["--open"])):
        return refuse(usage_of("rounds"))
    loops = loops_of(read_state()[0])
    if any(h.get("argv", [])[:1] == ["rounds"] for h in read_pending()):
        print("  ! an edit of the rounds is held and not counted here (board.py pending)")
    if args[0] == "list":
        shown = [x for x in loops if loop_open(x)] if args[1:] else loops
        print(f"{len(shown)} loop(s) of rounds" + (" open" if args[1:] else f", {sum(map(loop_open, loops))} open"))
        for x in shown:
            print("  " + loop_line(x))
        return 0
    loop = next((x for x in loops if x.get("id") == args[1]), None)
    if loop is None:
        return refuse(f"no loop {args[1]} in state.rounds (board.py rounds list)")
    print(f"{loop_verdict(loop)[0]}  {loop_line(loop)}")
    for i, x in enumerate(loop_series(loop), 1):
        print(f"  round {i}: {x.get('value')} on {x.get('commit') or '?'}, {str(x.get('at') or '')[:16].replace('T', ' ')} {x.get('by') or ''}".rstrip())
    for c in loop.get("caps") or []:
        print(f"  cap {c.get('was')} raised to {c.get('cap')} {str(c.get('at') or '')[:16].replace('T', ' ')}, on the user's words: \"{c.get('words')}\"")
    return 0


def flow_width():
    """The two lines flow.py's last build wrote about how many can start at once (brief.json's "width"), and when it
    built them: {"lines": [...], "built": ...}. No lines when it never ran here or the file cannot be read."""
    try:
        got = json.loads((P.local("flow_out") / "brief.json").read_text(encoding="utf-8"))
        lines = got["width"]["lines"]
        if isinstance(lines, list) and all(isinstance(x, str) for x in lines):
            return {"lines": lines, "built": got.get("built") if isinstance(got.get("built"), str) else None}
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return {"lines": [], "built": None}


def queue_list(args):
    """`queue list`: the queued shifts in order, 1 the next to be promoted; reads only."""
    if args:
        return refuse("usage: board.py queue list")
    state, _ = read_state()
    queue = [q for q in state.get("queue") or [] if isinstance(q, dict)]
    print(f"{len(queue)} shift(s) queued after {(state.get('shift') or {}).get('id') or 'the current one'}")
    for i, q in enumerate(queue, 1):
        print(f"  {i}. {q.get('id')}: {str(q.get('title', ''))[:90]} (crew_max {q.get('crew_max', 'not set')}, "
              f"{len(q.get('blocks') or [])} block(s)" + (f", {q['milestone']}" if q.get("milestone") else "") + ")")
    return 0


def brief_warnings(warns, root=None, shift=None):
    """The brief's warnings with T3's first: the main checkout (`root`, default the profile's) on a branch that is not
    the shift's (`shift`, default the main_branch the profile names), naming both. It reads git only; with the
    branches equal, or no main_branch named in the profile (no guess at "main"), the list is as it was."""
    try:
        bw = office.branch_warning(root or P.main, shift)
    except Exception:
        bw = None
    return ([bw] if bw else []) + list(warns)


def brief(state, lanes, facts, warns, now, crew, full=False, keys=None):
    """One compact JSON for the manager skill: what a shift-start or block-end decision needs, and nothing else.
    Long texts are cut and passed checkpoints are counted, not listed; `brief --full` prints them whole.
    The warnings come first, so a reader that cuts long output still sees them; `--keys a,b` prints
    only those keys (warnings always). Exit 1 means only "warnings present", not a failure. A project with no shared
    resource has no `resource` key and none of the queue's counted-run keys."""
    S = state
    res = read_resource(crew, now)

    def cut(s, n):
        s = str(s or "")
        return s if full or len(s) <= n else s[:n] + "…"
    shift = S.get("shift", {})
    blocks = shift.get("blocks", [])
    up = next((b for b in blocks if (b.get("status") or "pending") in ("pending", "in-progress", "partial")), None)
    slot, s0, s1 = crew["slot"]
    day = f"{local_dt(s0):%Y-%m-%d}"
    entry = next((e for e in (S.get("rota") or {}).get("days", [])
                  if isinstance(e, dict) and e.get("date") == day), {}).get(slot)

    def t(ts):
        return local_dt(ts).isoformat(timespec="minutes") if ts else None

    rrw = rr_window(S.get("rota") or {}, slot, s0)
    reqs, stages = read_roadmap()
    qs, desk = read_inbox()
    warns = brief_warnings(warns)
    out = {
        "warnings": warns,
        "at": now.isoformat(timespec="minutes"),
        "tree": {"branch": facts["branch"], "head": facts["head"], "dirty": len(facts["dirty"]),
                 "untracked": len(facts.get("untracked") or [])},
        "now": S["now"],
        "slot": {"id": slot, "start": t(s0), "end": t(s1), "rota": entry},
        "shift": {k: shift.get(k) for k in ("id", "title", "milestone", "crew_max", "heavy_ok", "workflow_ok", "when")},
        "blocks": [{"time": b.get("time"), "status": b.get("status") or "pending", "checkpoint": b.get("checkpoint"),
                    "title": b.get("title", "")[:160]} for b in blocks],
        "next_block": up and {k: up.get(k) for k in ("time", "title", "done_when", "checkpoint")},
        "queue": [{"id": q.get("id"), "title": q.get("title", "")[:120], "crew_max": q.get("crew_max")} for q in S.get("queue", [])],
        "crew": [{"id": b["id"], "name": b["name"], "role": b["role"], "kind": b["kind"], "status": b["status"],
                  "pct": b["pct"], "eta": t(b["eta"]), "heard": t(b["heard"]), "session": b.get("session"),
                  "lane": b.get("lane"), "job": b.get("job", ""),
                  **({k: b.get(k) for k in ("agents", "total", "budget", "host_session")} if b["kind"] == "WORKFLOW" else {}),
                  # what its job is doing in the resource queue (the office reports it under `vm`)
                  **({"resource": b.get("vm")} if has_resource() else {})}
                 for b in crew["badges"] if b["on"] or b["status"] == "HIRED"],
        "attention": [f"[{group}] {text}" for _, group, text, _ in attention(S, lanes, crew, res, now)],
        "recent_runs": [{"lane": l["lane"], "verdict": l["verdict"], "n": l["n"], "prev": l["prev"], "run_id": l["run_id"],
                         "at": l["when"].isoformat(timespec="minutes"),
                         "failure": (failure_for(S, l) or {}).get("id") if l["verdict"] in NOT_PASSING else None}
                        for l in recent_runs(lanes, now)],
        # the shared resource's seats, then who waits (only in a project that has one)
        "resource": [{"seat": r["seat"], "held_by": r["hold"] and r["hold"]["id"], "since": r["hold"] and t(r["hold"]["since"]),
                      "max_min": r["hold"] and r["hold"]["max"] // 60, "overdue": bool(r["hold"] and r["hold"]["overdue"])}
                     for r in res["seats"]] + ([{"queue": [e.get("id") for e in res["queue"]]}] if res["queue"] else []),
        "usage": {"stop": usage_stop(S.get("usage")),
                  **{k: v for k, v in (S.get("usage") or {}).items() if k != "points"},
                  "last": ((S.get("usage") or {}).get("points") or [None])[-1],
                  # what the week's usage moved by while a badge's run was going, for each with both readings
                  **({"runs": runs} if (runs := usage_runs(S.get("usage"))) else {})},
        # a passed checkpoint of an earlier shift is history: counted here, listed by --full
        "checkpoints": [{**cp, **({"note": cut(cp["note"], 240)} if "note" in cp else {}),
                         "verdict": (lanes.get(cp.get("lane", "")) or {}).get("verdict"),
                         "prereg": bool((lanes.get(cp.get("lane", "")) or {}).get("prereg"))}
                        for cp in S.get("checkpoints", [])
                        if full or cp.get("shift") == shift.get("id")
                        or (lanes.get(cp.get("lane", "")) or {}).get("verdict") != "PASS"],
        "checkpoints_passed_earlier": sum(1 for cp in S.get("checkpoints", []) if cp.get("shift") != shift.get("id")
                                          and (lanes.get(cp.get("lane", "")) or {}).get("verdict") == "PASS"),
        # the loops of rounds still open: one at STOP waits on the manager, and on the user's words to go on
        "rounds": [{"id": x.get("id"), "lane": x.get("lane"), "verdict": word, "why": why, "round": len(loop_series(x)),
                    "cap": x.get("cap"), "values": loop_values(x, 0 if full else 12), "failure": x.get("failure")}
                   for x in loops_of(S) if loop_open(x) for word, why in [loop_verdict(x)]],
        # flow.py's word on how many hires have something to start on, from its last build
        "width": flow_width(),
        # one line each: "F211 planned G21 (owner) what"; the plan and the full text are in --full and on the map
        "failures_open": [f if full else
                          f"{f.get('id')} {f.get('status', 'open')} {f.get('lane') or '-'} ({cut(f.get('owner'), 40)}) {cut(f.get('what'), 100)}"
                          for f in S.get("failures", []) if f.get("status", "open") in ("open", "planned")],
        "untriaged": [{k: r.get(k) for k in ("seq", "id", "what", "lane", "run_id", "verdict", "plan")} for r in untriaged(S, crew)],
        # the six highest ids, as the map sorts them: state.research_review is kept in either order
        "research_review": {"window": rrw and [t(rrw[0]), t(rrw[1])],
                            "recent": [{k: r.get(k) for k in ("id", "date", "slot", "kind", "topic")}
                                       for r in sorted(S.get("research_review", []), key=lambda r: lane_key(str(r.get("id", ""))),
                                                       reverse=True)[:6]]},
        "blockers": [b.get("what", "")[:200] for b in S.get("blockers", [])],
        # the questions that wait on the user, newest first; the options and the brief are in --full and on the map
        "decisions_open": [d if full else
                           {"id": d.get("id"), "asked": d.get("asked"), "by": d.get("by"), "question": cut(d.get("question"), 200),
                            "recommend": cut(d.get("recommend"), 120), "needed_before": d.get("needed_before") or None,
                            # whose question it is, and the session it was relayed from, when the entry says
                            **{k: d[k] for k in ("asked_by", "relayed_from") if d.get(k)}}
                           for d in open_decisions(S)],
        # the G.M.'s inbox: questions at the desk (open) or taken to the user (escalated), but one a decision names
        "inbox": dict(zip(("open", "escalated"), office.inbox_waiting(qs, office.inbox_named(S))), gm_at_desk=desk,
                      **({} if desk else {"desk": "empty: " + gm_desk(crew)[1]})),
        # `p0` counts the goal's own tier (roadmap.tiers[0], named in `tier`)
        "release": {"goal": GOAL, "tier": TOP, "roadmap": ROADMAP.is_file(),
                    "p0": dict(Counter(s for q, s in reqs.values() if q == TOP)),
                    "stages": [{"id": st["id"], "title": st["title"], "met": st["met"], "of": len(st["ids"]),
                                "status": st["status"]} for st in stages],
                    # PASS rows whose named lane's newest counted run is not PASS (they still count in p0 as typed)
                    "stale_pass": [{"id": r["id"], "p": r["p"], "lanes": r["lanes"],
                                    "not_passing": [f"{s['lane']} {s['verdict']} {s['run_id'] or ''}".strip() for s in r["stale"]]}
                                   for r in pass_lanes(lanes)[0]]},
        # a counted sweep in the resource queue: change nothing in the main checkout until it ends
        "counted_sweep": [r["text"] for r in sweep_hold()],
        # a prio-0 or whole-resource job under a plain id: maybe a counted run the guard cannot see
        "counted_unmarked": unmarked_hold(),
        # whole-resource jobs whose text says dev: not counted, so no freeze
        "dev_not_counted": dev_hold(),
        "held_edits": len(read_pending()),
    }
    if not has_resource():
        for k in ("resource", "counted_sweep", "counted_unmarked", "dev_not_counted"):
            out.pop(k, None)
    # the office's freeze marker, only while it is on: who froze the main checkout, why, since when (epoch seconds)
    fz = freeze_facts(now.timestamp())
    if fz["on"]:
        out["freeze"] = fz
    if keys is not None:
        unknown = [k for k in keys if k not in out and k != "freeze"]  # `freeze` is a key only while one is on
        out = {k: v for k, v in out.items() if k == "warnings" or k in keys}
        if unknown:
            out["unknown_keys"] = unknown
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 1 if warns else 0


def decide_list(args):
    """`decide list [--open]`: the register as lines, newest first; reads only."""
    if any(a != "--open" for a in args):
        return refuse("usage: board.py decide list [--open]")
    state, _ = read_state()
    decs = [d for d in state.get("decisions") or [] if isinstance(d, dict)]
    shown = open_decisions(state) if "--open" in args else decs
    print(f"{len(shown)} decision(s)" + (" open" if "--open" in args else f", {len(open_decisions(state))} open"))
    held = held_settled(state)
    for d in shown:
        tail = (f" -> {d.get('answer')}" if d.get("status") == "answered" else
                f" (taken back by the user: \"{d['taken_back']}\"; the answer was: {d.get('answer')})" if d.get("taken_back") else
                f" (withdrawn: {d.get('note', '')})" if d.get("status") == "withdrawn" else
                (f" [recommended: {d['recommend']}]" if d.get("recommend") else "")
                + (f" [needed before {d['needed_before']}]" if d.get("needed_before") else "")
                + (f" [{held[d.get('id')]}, held until the freeze ends (board.py pending): do not ask again]"
                   if d.get("id") in held else ""))
        if d.get("status") == "answered" and d.get("relayed_from"):
            tail += f" [typed in {d['relayed_from']}]"
        whose = f" for {d['asked_by']}" if d.get("asked_by") and d["asked_by"] != d.get("by") else ""
        print(f"  {d.get('id')} {d.get('status', 'open')} {str(d.get('asked', ''))[:16]} {d.get('by', '')}{whose}: "
              f"{d.get('question', '')}{tail}")
    return 0


def main(argv):
    """The command line. What no command foresaw ends in one line that names the file to look at, and exit 2; with
    FOUNDRY_DEBUG=1 the traceback is shown instead."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    if fp.handle_version("board.py", argv[1:]):
        return 0
    if argv[1:2] == ["selftest"]:
        return fp.run_selftest("board.py")
    try:
        with reading_once():
            return command(argv)
    except BrokenPipeError:  # what read the output (`| head`) has gone: no file is at fault
        with contextlib.suppress(Exception):
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())  # so the flush at exit does not fail again
        return 1
    except Exception as e:
        if os.environ.get("FOUNDRY_DEBUG") == "1":
            raise
        print(f"board.py {' '.join(map(str, argv[1:2])) or 'build'} stopped: {type(e).__name__}: "
              f"{' '.join(str(e).split())[:300]}. Look at {blamed_file(e)} first. What it said it did above this line is "
              "done. FOUNDRY_DEBUG=1 shows the traceback.", file=sys.stderr)
        return 2


def blamed_file(e):
    """The file an unforeseen error most likely comes from: the one the system names, else the crew office's folder when
    the error passed through a tool that reads it, else the state."""
    if isinstance(e, OSError) and e.filename:
        return str(e.filename)
    tb = e.__traceback__
    while tb:
        if re.fullmatch(r"(office(_\w+)?|journal)\.py", Path(tb.tb_frame.f_code.co_filename).name):
            with contextlib.suppress(Exception):
                return office.office_dir().as_posix()
        tb = tb.tb_next
    return STATE.as_posix()


def command(argv):
    """One command, as main runs it."""
    cmd = argv[1] if len(argv) > 1 else "build"
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if cmd not in ("build", "init", "check", "open", "promote", "brief", "pending", "stamp") + EDITS:
        return refuse(__doc__)
    rest = argv[2:argv.index("--", 2)] if "--" in argv[2:] else argv[2:]
    if "--help" in rest or "-h" in rest:
        # asking how a command is used never runs it: an edit command prints its own usage, the others the tool's
        if cmd in EDITS:
            return edit_state(argv[1:], write=False, state={})
        print(__doc__)
        return 0
    if cmd == "brief":
        keys = next((x.split("=", 1)[1] for x in argv[2:] if x.startswith("--keys=")), None)
        if "--keys" in argv[2:]:
            i = argv.index("--keys", 2)
            keys = argv[i + 1] if i + 1 < len(argv) else ""
        return brief(*build(write=False), full="--full" in argv[2:],
                     keys=[k.strip() for k in keys.split(",") if k.strip()] if keys is not None else None)
    if cmd == "stamp":
        print(dt.datetime.now().astimezone().isoformat(timespec="minutes"))
        return 0
    if cmd == "decide" and argv[2:3] == ["list"]:
        return decide_list(argv[3:])  # reads only
    if cmd == "check" and "--no-build" in argv[2:]:
        # an employee comparing warnings must not rebuild the map (in the main checkout that dirties the tree a
        # counted run samples). Read-only: no held edit is applied, nothing is written.
        print("the map was NOT rebuilt: check --no-build reads only")
        return check(*build(write=False), rebuilt=False)
    if cmd == "queue" and argv[2:3] == ["list"]:
        return queue_list(argv[3:])  # reads only
    if cmd == "rounds" and argv[2:3] in (["status"], ["list"]):
        return rounds_read(argv[2:])  # reads only
    sweeps = counted_holds()
    if cmd == "pending":
        held = read_pending()
        runs = [r["text"] for r in sweeps if not r.get("freeze")]
        frz = [r["text"] for r in sweeps if r.get("freeze")]
        print(f"{len(held)} edit(s) held"
              + (f"; counted sweep in the resource queue: {', '.join(runs)}" if runs else "")
              + (f"; frozen: {frz[0]}" if frz else "")
              + ("" if sweeps else "; no counted sweep and no freeze: the next build, check or edit command run in "
                 "the main checkout applies them"))
        for h in held:
            if "_raw" in h:
                print(f"  UNREADABLE line, kept and skipped: {h['_raw'][:120]}")
                continue
            ref = h.get("ref") if isinstance(h.get("ref"), dict) else {}
            print(f"  {h.get('at')}  {' '.join(map(str, h.get('argv', [])))}"
                  + (f"   (the {REF_WORDS.get(ref.get('kind'), 'item')}: {str(ref['key'])[:60]})" if ref.get("key") else "")
                  + (f"   FAILED: {h['failed']}" if h.get("failed") else ""))
        failed = sum(1 for h in held if h.get("failed") and "_raw" not in h)
        if failed:
            print(f"  {failed} of these did not apply (FAILED) and are not tried again: make them by hand, then take "
                  f"their lines out of {pending_file().as_posix()}")
        return 0
    why_wt = worktree_write_refusal(cmd, ROOT, P.main, write_targets(cmd, STATE, OUT))
    if why_wt:
        return refuse(f"refused: {why_wt}", 3)
    if running_warning():  # it warns, never holds: the map is the manager's, but its commit waits for the check
        print(f"  ! {running_warning()}")
    if sweeps:
        return held_command(cmd, argv, sweeps)
    return write_command(cmd, argv)


def held_command(cmd, argv, sweeps):
    """A command that would write while a counted run or a freeze holds the main checkout: an edit is held, a
    build or check reads only, promote and init are refused."""
    why, dead = hold_why(sweeps)
    if cmd in ("promote", "init"):
        return refuse(f"refused: {why}", 3)
    if cmd in EDITS:
        try:
            rc = hold_edit(argv[1:], dt.datetime.now().astimezone())
        except office.Refused as e:
            return refuse(f"NOT held and not written: {e}. {why}. Run the command again.", 5)
        if rc:
            return rc
        print(f"held, not written: {why}. It is applied with this time by the next writing command run in the main "
              "checkout after it ends (board.py pending lists what is held).")
        return 4 if dead else 0
    result = build(write=False)
    print(f"the map was NOT rebuilt: {why}")
    if cmd == "check":
        return check(*result, rebuilt=False)
    for w in result[3]:
        print(f"  ! {w}")
    return 0


def write_command(cmd, argv):
    """A command that writes (the state, the map or both), with no freeze in the way: under the state's lock it
    looks for a freeze once more, applies what is held, makes its edit and builds the page."""
    drawn = True
    try:
        with state_lock():
            sweeps = counted_holds()  # again, now that no freeze can begin: one set since main() looked wins
            if not sweeps:
                apply_pending()
                names_decision = cmd in EDITS and (ref_slot(argv[1:]) or ("",))[0] == "decision"
                why = names_decision and two_ways(argv[1:], read_state(required=True, fill=False)[0], read_pending())
                if why:  # the number this edit names became another question in the replay just made
                    return refuse(why)
                rc = (init_state() if cmd == "init" else promote() if cmd == "promote" else
                      edit_state(argv[1:]) if cmd in EDITS else 0)
                if rc and cmd in EDITS + ("init",):
                    return rc
                try:
                    result = build()
                except MapNotDrawn as e:  # the edit itself is done: only a command that asked for the map fails
                    result, drawn = e.result, False
                    print(f"{out_name()} could not be drawn ({e}), but the state is saved, and the next build, check or "
                          "edit command draws the map.")
    except fp.LockTimeout as e:
        print(f"NOT written: another command is writing the state ({e}). Run the command again.")
        return 5
    if sweeps:
        return held_command(cmd, argv, sweeps)
    if cmd in ("build", "init", "promote") + EDITS:
        print((f"wrote {drawn_name()}; " if drawn else "") + f"{len(result[3])} warning(s)")
        for w in result[3]:
            print(f"  ! {w}")
        return 1 if cmd == "build" and not drawn else rc
    if cmd == "check":
        return check(*result, rebuilt=drawn)
    if not drawn:
        return 1
    import webbrowser
    webbrowser.open(OUT.as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
