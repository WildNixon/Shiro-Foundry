#!/usr/bin/env python3
"""Foundry crew office: badges, the time clock and the roster for the founder, the one manager and its employees.

    office.py found --name NAME [--relieve] [--session local_...]
                                                    mint the one FOUNDER badge (id FDR-n; refused while another founder
                                                    badge is on the clock, unless --relieve). The founder is outside
                                                    the headcount and never hires: it clocks in, posts progress and
                                                    clocks out, and the roster shows it on its own line above the manager
    office.py gm --name NAME --words "the user's own words, with when" [--relieve] [--session local_...]
                                                    mint the one G.M. badge (id GM-n), only on the user's own words
                                                    (refused with none; refused while another G.M. badge is on the
                                                    clock, unless --relieve; a new one revokes the old). The general
                                                    manager is outside the headcount, hires no one and directs no
                                                    crew: its line is refused wherever the manager's is asked for, and
                                                    is its --by for gm.py, plan_flow.py, flow.py graph and board.py.
                                                    The roster shows it on its own line, between founder and manager
    office.py appoint --name NAME [--relieve] [--session local_...] [--this-slot | --slot day|swing|night]
                                                    mint the one MANAGER badge (refused while another is fresh)
    office.py hire --by MGR_LINE --name N (--role R | --title T) --kind session|temp --job TEXT --eta 90m
                   [--lane G1] [--rq | --seat NAME] [--files TEXT] [--done-when TEXT] [--force-files] [--adr]
                   [--model ID [--force-model]] [--base-check SHA,SHA...] [--size-ok "the user's words"]
                                                    --base-check: the brief says which of these commits the main
                                                    branch lacks and which branches hold them, to merge first;
                                                    --role: builder, grader, reviewer or scout;
                                                    --title: the card the badge is hired on, which sets the role
                                                    (see Titles below); refused when the title is unknown, its
                                                    profile card is broken, or the kind is not one the card allows;
                                                    --rq: the badge reaches the shared resource through rq.py run
                                                    --id <its id> (any seat); --seat: one seat of its own;
                                                    --adr: reserve the next decision-record number for it;
                                                    --lane on a grader adds the lane's files to --files: its
                                                    contract, prereg, series file, lane file, LANES line, lane-inputs row and
                                                    collectors (a builder on the lane gets none of them);
                                                    --model: the model the brief names, kept on the roster (for a
                                                    flagged title a model other than its own needs --force-model).
                                                    It prints the size room under each `most` (gm.py size's count,
                                                    for a hire that can add code or tests), "assign first" for a
                                                    session, and a warning when no checkpoint of a grader's lane
                                                    names a current builder, or when another badge on the clock owns
                                                    some of the same files. A grader's new lane that does not fit under
                                                    the gym's `most` is refused; --size-ok: hired all the same, on the
                                                    user's own words. A session's brief is also written to
                                                    <office>/briefs/<id>-start-here.md
    office.py hire --by MGR_LINE --name N --title reviewer|scout|triager --kind workflow --agents N [--total N]
                   --budget 200k --job TEXT --eta 40m [--files TEXT] [--done-when TEXT] [--model ID]
                                                    a badge for a run of many agents: --agents is how many work at
                                                    once, --total how many in the whole run (default: --agents), --budget
                                                    the tokens it may spend (200k, 1.5M or a number)
    office.py assign ID --session local_... [--by MGR_LINE] [--dry-run]
                                                    record the session that start_session returned (a manager's or a
                                                    founder's too); --by, when given, is the manager's line
    office.py amend ID --by MGR_LINE [--job TEXT] [--add-files TEXT | --set-files TEXT] [--done-when TEXT]
                   [--eta 2h] [--rq | --seat NAME] [--limit AREA=N,...]  widen, narrow or reword a badge's job; logged in the time clock
                   [--other-model SHA,SHA --why TEXT]
                                                    let handin pass these commits of a flagged title, whose trailer names
                                                    another model that did build them; the reason is kept on the roster and
                                                    in the hand-in. A commit with no trailer stays a PROBLEM
    office.py brief ID --by MGR_LINE                reprint a badge's line and its brief as the roster has it now
    office.py clock-in --badge LINE
    office.py progress --badge LINE --pct N [--eta 40m|17:50] [--note TEXT] [--waiting-on EMP-07|MGR-3-counted]
                   [--run DIR]                      --waiting-on: not STALE or OVERDUE while that badge's (or queue
                                                    id's) job holds a seat or waits in the queue;
                                                    --run: a run folder of yours, recorded by its absolute
                                                    path so a grader finds it without a relay
    office.py me --badge LINE                       your own record: the brief again, what the manager amended,
                                                    the manager on the clock, a freeze (the manager's, or a counted
                                                    run in the queue), your place in
                                                    the queue and an estimate of its start; writes nothing
    office.py status [--badge LINE]                 `me` with a badge, the roster without one
    office.py runs [--id EMP-07]                    the run folders the crew posted (newest first)
    office.py handin --badge LINE [--base main] [--commits a,b] [--file REPORT.md | --text "..."] [--findings FILE]
                   [--repo DIR --by MGR_LINE]
                                                    run in your own worktree before clock-out: checks the
                                                    branch against your badge (owned files, a clean tree,
                                                    main's place, git config, the gym's pins, the project's
                                                    own hand-in check) and writes <office>/handins/<ID>.md
                                                    with the report file's text (--text: the report as text);
                                                    --findings: the findings as records (findings.py), checked,
                                                    counted and kept beside it as <ID>.findings.json;
                                                    --repo and --by: the manager runs it for an employee
    office.py fail --badge LINE --what TEXT [--lane L] [--run-id R] [--verdict V] [--plan TEXT]
    office.py clock-out --badge LINE --result done|partial|failed|handed-off [--note TEXT] [--commits a,b]
    office.py clock-out --by MGR_LINE --id EMP-07 --result lost [--note TEXT]
    office.py roster [--json]                       who is on the clock, their job, % and approximate finish,
                                                    and the shared resource's seats: who holds each, who waits
    office.py end-shift --by MGR_LINE [--lose-temps] [--out crew.json]
                                                    the slot's crew summary; a temp still working stays on
                                                    the clock (--lose-temps clocks every temp out as lost)
    office.py freeze on --by MGR_LINE --why TEXT [--lane G1] [--max 3h]   (--max takes a unit: 30m, 3h)
    office.py freeze off --by MGR_LINE [--note TEXT] [--force]   (--force: lift a counted sweep's own freeze)
    office.py freeze show [--json]                  hold the main checkout still for a counted run, with or without
                                                    a shared resource: the roster and every `me` say FREEZE while it
                                                    is on, and past --max it reads STALE. on and off are punches in
                                                    the time clock; a second `on` is refused until `off`
    office.py round [--by MGR_LINE] [--json]        the manager's wake-up: what needs the manager, most pressing
                                                    first (usage, what waits on the user, a counted run or freeze,
                                                    reports not filed, new hand-ins, STALE or OVERDUE crew, the
                                                    journal's plan), then the crew, the seats and `first: ...`.
                                                    With --by it also posts the manager's heartbeat and marks the
                                                    listed hand-ins seen; without it, it writes nothing
    office.py rotate --by MGR_LINE [--json]         the rotation list, read only: one line per session the roster
                                                    knows (its newest badge): SPENT (clocked out, hand-in READY with its
                                                    report, worktree clean, branch merged, as copies too, or named in the
                                                    newest hand-off),
                                                    HOLD and why, or NEVER (founder, G.M., the manager on the clock);
                                                    then the idle benches (the manager's progress note holds its
                                                    BENCH-READY line, cleared after its last badge), an estimate of
                                                    the next block's session hires, and the sentence for the user
    office.py retire ID --by MGR_LINE --archived --words "the user's word"
                                                    record that the manager archived ID's SPENT session (refused for
                                                    any other); assign then refuses that session for a new badge
    office.py worktrees [--json]                    the finished worktrees: branch merged into the main branch (its
                                                    commits there as copies count: a cherry-pick), clean, and
                                                    named by no badge on the clock, each with its `git worktree remove`
                                                    line; then the others and why each is held. It removes nothing
    office.py handoff --by MGR_LINE [--out FILE]    write the next manager's hand-off brief as Markdown (default
                                                    <office>/briefs/handoff-<slot>-<YYYYMMDD>.md) and print its
                                                    path; three sections are left for the manager to fill by hand.
                                                    Never overwrites: a second call writes <name>-2
    office.py timers init --by MGR_LINE             write <office>/manager-timers.json when it is missing: the round,
                                                    and each slot's hand-off (40 min before its end) and start
    office.py timers show                           print the list and check its shape (exit 1: a bad entry, or no
                                                    file). The tool creates no timer: the manager creates them in
                                                    its session, and this file is the list
    office.py clock archive --before DATE --by MGR_LINE
                                                    move the progress posts nothing reads any more (of badges off the
                                                    clock, from before DATE, YYYY-MM-DD) out of timeclock.jsonl into
                                                    timeclock-<DATE>.jsonl. Every other punch stays, so the roster,
                                                    the map and the flow page read the same after it
    office.py verify LINE | badge ID                check a line; redraw a plate
    journal.py ...                                  the shift journal (holes, failures, improvements and their
                                                    action plan), its own script on this office's badges
    office.py selftest [PART ...]                   the tool's own cases (tests/office_selftest.py of the Shiro Foundry
                                                    repository; a project's copy comes without them and exits 3)

Exit codes: 0 done; 1 a check that found something (handin NOT READY, timers show with a bad entry or no file);
2 a command line that cannot be read, a --files path whose folder is missing, or a failure nothing foresaw (one
line; FOUNDRY_DEBUG=1 prints the traceback); 3 refused (the message says why; a damaged roster or key is refused).

Titles. A badge is hired on a card. The built-in cards: builder and fixer (role BUILDER, session or temp), grader
(GRADER, session only, independent), reviewer (REVIEWER, session or temp, independent), scout, triager and cleaner
(SCOUT, temp or session); reviewer, scout and triager also as a workflow. A card says what the title does, what it may write and what it hands in, and the brief
prints it as "Your card (title)". --role alone hires on the role's own card. A project adds or changes a card in
the profile:

    [titles.auditor]
    like = "reviewer"                 # a built-in card to start from
    kinds = ["session"]               # and any of: role, kinds, does, may_write, hands_in, independent

Workflows. A script that starts many agents is hired as one badge (WFL-n) and counts as one toward crew_max. The session
that starts the script holds the badge: it clocks in, posts, hands in and clocks out, and the script's agents punch
nothing. It runs in the hiring manager's own session (its host) and ends with it. The hire is refused for a builder or
a grader, with no --budget, past limits.workflow_agents (every run on the clock counted together) or
limits.workflow_total, on a shift with no workflow_ok (board.py shift set --workflow-ok --words "..."), and when the
newest usage point is older than 4 hours or within limits.workflow_usage_margin points of the stop. It has no worktree
and no commits: handin takes its report (--file or --text) and looks at no branch.

Models. The brief prints `Model: <id>` when the profile's [models] names the title or the role (the title first),
or when the hire gave --model. A title with a [flagged.<title>] table (model, trailer) is built on that model, the
brief says every commit ends with the trailer, and handin makes a commit without the trailer line a PROBLEM; one whose
trailer truthfully names another model passes only when the manager says so for that commit (amend --other-model). The
brief's push rule follows git.push: false (the default) is "no push"; true is "push only your own branch, never the
main branch".

Effort. hire prints `effort: <level>` and the brief `Effort: <level>` when the profile's [effort] names the title or
the role (the title first). The tool sets no session's effort: the manager passes it when it starts a temp, or asks
the user to open the session at it.

The brief's order. The lines that are the same for every hire of a title come first and the badge's own last, from
"Your badge:" on (the clock-in command, the job, the files, the lane, the limits, the time, the manager), so two briefs
of one title share their opening.

Office files this adds: freeze.json ({"by", "why", "lane", "at", "max_s"}; absent means no freeze; other tools read
it through freeze_facts()), handins-seen.json ({"seen": {file name: its time stamp}, "at", "by"}),
manager-timers.json ({"timers": [{"name", "recurring", "every" or "at", "prompt"}]}) and briefs/handoff-*.md.

A badge is one signed line that starts with the profile's badge prefix, drawn as a QR plate (HMAC-SHA256, base32,
QR alphanumeric). Clocking in is presenting the line; every punch is appended to timeclock.jsonl and the roster is
worked out from it. Everything lives in the office folder of the main checkout (paths.office in
.foundry/foundry.toml, git-ignored), so a session in any worktree reaches the same office; FOUNDRY_PATHS_OFFICE
overrides it. The key sits next to the roster: a badge stops mix-ups and keeps an honest record, it is not
security against a session that sets out to cheat (a claim, never a credential).

Every project fact comes from the profile (foundry_profile.py): the crew's name and the other crews' lesson
files, the badge prefix, the limits, the rota's default slots, the shared resource and its seats, the gym's
folders, the hand-in check. With no [resource] name the office prints no queue lines and refuses --rq and --seat.
Standard library plus segno (for the plates only).
"""

import argparse
import contextlib
import os
import sys
import types
from pathlib import Path

if len(sys.argv) > 1 and sys.argv[1] in ("selftest", "_stress"):
    sys.dont_write_bytecode = True  # the selftest (tests/office_selftest.py) writes nothing outside its temp folder
sys.path.insert(0, str(Path(__file__).resolve().parent))
import foundry_profile as fp  # noqa: E402
import office_brief  # noqa: E402
import office_clock  # noqa: E402
import office_core  # noqa: E402
import office_handin  # noqa: E402
import office_hire  # noqa: E402
import office_round  # noqa: E402
from office_core import Refused, now_ts, office_dir  # noqa: E402
from office_hire import cmd_amend, cmd_assign, cmd_brief, cmd_hire  # noqa: E402
from office_handin import cmd_handin  # noqa: E402
from office_round import (  # noqa: E402
    cmd_freeze, cmd_handoff, cmd_retire, cmd_rotate, cmd_round, cmd_timers, cmd_worktrees)
from office_clock import (  # noqa: E402
    cmd_appoint, cmd_badge, cmd_clock, cmd_clock_in, cmd_clock_out, cmd_end_shift, cmd_fail, cmd_found, cmd_gm,
    cmd_host, cmd_me, cmd_progress, cmd_roster, cmd_runs, cmd_verify, stress)

# The code lies in the parts. This file is the command line, and the one module the other tools import: every name of
# a part, a private one too, is read here as office.<name>, and a test that puts another function in a name's place
# (office.git = fake) puts it in every part that looks the name up. `del office.<name>` takes it from them all.
PARTS = (office_core, office_brief, office_hire, office_handin, office_round, office_clock)


def __getattr__(name):
    for part in PARTS:
        if name in vars(part) and not name.startswith("__"):
            return vars(part)[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


_TAKEN = {}  # {a name taken away with `del office.<name>`: the parts it goes back to when it is set again}


class _Office(types.ModuleType):
    def __setattr__(self, name, value):
        held = [] if name.startswith("__") else _TAKEN.pop(name, None) or [m for m in (self, *PARTS) if name in vars(m)]
        for m in held or [self]:
            vars(m)[name] = value

    def __delattr__(self, name):
        held = [m for m in (self, *PARTS) if name in vars(m)]
        if name.startswith("__") or not held:
            return super().__delattr__(name)
        for m in held:
            del vars(m)[name]
        _TAKEN[name] = held


if __name__ in sys.modules:
    sys.modules[__name__].__class__ = _Office


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # some consoles default to a code page
    if fp.handle_version("office.py", argv[1:]):
        return 0
    if len(argv) > 1 and argv[1] == "selftest":
        return fp.run_selftest("office.py", *argv[2:])
    if len(argv) > 2 and argv[1] == "_stress":
        stress(int(argv[2]))
        return 0
    p = argparse.ArgumentParser(prog="office.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("found", help="mint the one founder badge")
    s.add_argument("--name", required=True)
    s.add_argument("--relieve", action="store_true", help="replace a founder badge that is on the clock")
    s.add_argument("--session")
    s = sub.add_parser("gm", help="mint the one G.M. badge, on the user's own words")
    s.add_argument("--name", required=True)
    s.add_argument("--words", required=True, help="the user's own words that make this session the G.M., with when")
    s.add_argument("--relieve", action="store_true", help="replace a G.M. badge that is on the clock")
    s.add_argument("--session")
    s = sub.add_parser("appoint")
    s.add_argument("--name", required=True)
    s.add_argument("--relieve", action="store_true")
    s.add_argument("--session")
    which = s.add_mutually_exclusive_group()  # --slot with --this-slot is an error, not a silent pick
    which.add_argument("--this-slot", action="store_true",
                       help="keep the current slot even within APPOINT_LEAD_S of the next one")
    which.add_argument("--slot", help="the slot this manager is for (day, swing, night): the slot now, or the next one "
                                      "in the last hour before it starts")
    s = sub.add_parser("hire")
    for k in ("--by", "--name", "--kind", "--job"):
        s.add_argument(k, required=True)
    s.add_argument("--eta", required=True, help="how long the job should take (90m, 2h, 1h30m); --eta alone still "
                                                "reads a bare number as minutes (freeze --max refuses one)")
    s.add_argument("--agents", type=int, help="--kind workflow: how many of its agents work at once")
    s.add_argument("--total", type=int, help="--kind workflow: how many agents in the whole run (default: --agents)")
    s.add_argument("--budget", help="--kind workflow: the tokens the run may spend (200k, 1.5M or a number)")
    s.add_argument("--role", help="builder, grader, reviewer or scout (or give --title, which sets the role)")
    s.add_argument("--title", help="the card the badge is hired on: builder, fixer, grader, reviewer, scout, triager, "
                                   "cleaner, or one the profile adds under [titles]")
    s.add_argument("--model", help="the model id the brief names, in place of the profile's [models] or [flagged]")
    s.add_argument("--force-model", action="store_true",
                   help="take --model for a flagged title whose [flagged] table names another model")
    for k in ("--lane", "--seat", "--files", "--done-when"):
        s.add_argument(k)
    s.add_argument("--rq", action="store_true")
    s.add_argument("--force-files", action="store_true", help="keep a --files pattern whose folder does not exist yet")
    s.add_argument("--adr", action="store_true",
                   help="reserve the next ADR number from the office's one counter and print it in the brief")
    s.add_argument("--base-check", metavar="SHA,SHA", help="commits the job builds on: the brief says which the main "
                                                           "branch lacks and which branches hold them, to merge first")
    s.add_argument("--limit", metavar="AREA=N,...", help="net lines the job may add per gm.py size area "
                                                         "(engine=120,tests=200); handin checks it")
    s.add_argument("--size-ok", metavar="WORDS", help="the user's own words that allow a grader's new lane the gym's size "
                                                      "budget has no room for")
    s = sub.add_parser("assign")
    s.add_argument("id")
    s.add_argument("--session", required=True)
    s.add_argument("--by", help="the manager's line (optional; a founder's line is refused)")
    s.add_argument("--dry-run", action="store_true",
                   help="list the badges and lanes the session has held, and say if assign would be refused; write nothing")
    s = sub.add_parser("amend")
    s.add_argument("id")
    s.add_argument("--by", required=True)
    for k in ("--job", "--add-files", "--set-files", "--done-when", "--eta", "--seat", "--limit"):
        s.add_argument(k)
    s.add_argument("--rq", action="store_true")
    s.add_argument("--other-model", metavar="SHA,SHA", help="commits of a flagged title whose trailer names another model that did "
                                                            "build them: handin lets them pass with a warning (needs --why)")
    s.add_argument("--why", help="with --other-model: how you know, kept on the roster and in the hand-in")
    s.add_argument("--force-files", action="store_true", help="keep a --files pattern whose folder does not exist yet")
    s = sub.add_parser("brief", help="reprint a badge's line and brief (the manager)")
    s.add_argument("id")
    s.add_argument("--by", required=True)
    s = sub.add_parser("clock-in")
    s.add_argument("--badge", required=True)
    s = sub.add_parser("progress")
    s.add_argument("--badge", required=True)
    s.add_argument("--pct", type=int, required=True)
    s.add_argument("--eta", help="the approximate finish: a clock time (17:50) or a length from now (40m, 2h); --eta "
                                 "alone still reads a bare number as minutes (freeze --max refuses one)")
    s.add_argument("--note")
    s.add_argument("--waiting-on")
    s.add_argument("--run")
    for name in ("me", "status"):  # `status` is what sessions guess; without a badge it is the roster
        s = sub.add_parser(name)
        s.add_argument("--badge", required=name == "me")
        if name == "status":
            s.add_argument("--json", action="store_true", help="the roster as JSON (without --badge)")
    s = sub.add_parser("runs")
    s.add_argument("--id")
    s = sub.add_parser("handin")
    s.add_argument("--badge", required=True)
    s.add_argument("--base", help="the branch you were cut from (default: the profile's main_branch)")
    s.add_argument("--commits")
    s.add_argument("--file", action="append", help="your report, a file (give it once)")
    s.add_argument("--text", help="your report as text, for a hire that cannot write a report file (a temp in an "
                                  "isolated worktree); held to every check a --file hand-in is")
    s.add_argument("--findings", metavar="FILE", help="your findings as records (findings.py), beside or without a report; "
                                                      "one that does not read is a PROBLEM")
    s.add_argument("--repo", help="the checkout to check (default: the current directory)")
    s.add_argument("--by", help="the manager's line, when the manager runs the check for an employee")
    s = sub.add_parser("fail")
    s.add_argument("--badge", required=True)
    s.add_argument("--what", required=True)
    for k in ("--lane", "--run-id", "--verdict", "--plan"):
        s.add_argument(k)
    s = sub.add_parser("clock-out")
    s.add_argument("--badge")
    s.add_argument("--by")
    s.add_argument("--id")
    s.add_argument("--result", required=True)
    s.add_argument("--note")
    s.add_argument("--commits")
    s = sub.add_parser("roster")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("end-shift")
    s.add_argument("--by", required=True)
    s.add_argument("--lose-temps", action="store_true")
    s.add_argument("--out", help="also write the log entry's crew list as JSON to this file")
    s = sub.add_parser("freeze", help="hold the main checkout still for a counted run (on, off: the manager; show: anyone)")
    s.add_argument("action", choices=("on", "off", "show"))
    s.add_argument("--by", help="the manager's line (on and off)")
    s.add_argument("--why", help="on: the run the freeze covers")
    s.add_argument("--lane", help="on: the lane being counted")
    s.add_argument("--max", help="on: how long the freeze should last at most, with its unit (3h, 90m; a bare "
                                 "number is refused); past it the freeze reads STALE")
    s.add_argument("--force", action="store_true", help="off: lift a freeze a counted sweep set while it may still run")
    s.add_argument("--note", help="off: a word for the time clock")
    s.add_argument("--json", action="store_true", help="show: freeze_facts as JSON")
    s = sub.add_parser("round", help="the manager's wake-up: what needs the manager first, the crew, the seats")
    s.add_argument("--by", help="the manager's line: also posts the heartbeat and marks the listed hand-ins seen")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("rotate", help="the rotation list: each session SPENT, HOLD (why) or NEVER, and the seats the "
                                      "next block needs; reads only")
    s.add_argument("--by", required=True, help="the manager's line")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("worktrees", help="the worktrees that are merged, clean and in nobody's use, with the line that removes "
                                         "each, and why the others are held; removes nothing")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("retire", help="record that the manager archived a SPENT session")
    s.add_argument("id")
    s.add_argument("--by", required=True, help="the manager's line")
    s.add_argument("--archived", action="store_true", help="the session is archived in the app (required)")
    s.add_argument("--words", help="the user's word that allowed archiving it, quoted (required)")
    s = sub.add_parser("handoff", help="write the next manager's hand-off brief (Markdown)")
    s.add_argument("--by", required=True)
    s.add_argument("--out", help="the file to write (default: <office>/briefs/handoff-<slot>-<YYYYMMDD>.md)")
    s = sub.add_parser("timers", help="the manager's timer list: init writes it, show prints and checks it")
    s.add_argument("action", choices=("init", "show"))
    s.add_argument("--by", help="the manager's line (init)")
    s = sub.add_parser("clock", help="archive: move the old progress posts nothing reads out of the time clock (the manager)")
    s.add_argument("action", choices=("archive",))
    s.add_argument("--before", required=True, metavar="DATE", help="only posts from before this day, YYYY-MM-DD")
    s.add_argument("--by", required=True, help="the manager's line")
    s = sub.add_parser("verify")
    s.add_argument("line")
    s = sub.add_parser("badge")
    s.add_argument("id")
    s = sub.add_parser("host", help="the session a temp worked in and how the office knows it; --backfill: the manager")
    s.add_argument("id", nargs="?")
    s.add_argument("--backfill", action="store_true", help="fill temps hired before a record kept its host session from their record's by (and a session "
                   "only where the time clock proves it at the hire)")
    s.add_argument("--by", help="the manager's line (--backfill)")
    a = p.parse_args(argv[1:])
    if a.cmd == "clock-out" and not (a.badge or a.by):
        p.error("clock-out needs --badge (your own) or --by and --id (the manager)")
    if a.cmd == "hire" and not (a.role or a.title):
        p.error("hire needs --role or --title")
    fn = {"found": cmd_found, "gm": cmd_gm, "appoint": cmd_appoint, "hire": cmd_hire, "assign": cmd_assign, "amend": cmd_amend, "brief": cmd_brief,
          "clock-in": cmd_clock_in, "progress": cmd_progress,
          "fail": cmd_fail, "clock-out": cmd_clock_out, "roster": cmd_roster, "end-shift": cmd_end_shift,
          "verify": cmd_verify, "badge": cmd_badge, "me": cmd_me, "runs": cmd_runs, "handin": cmd_handin,
          "freeze": cmd_freeze, "round": cmd_round, "handoff": cmd_handoff, "timers": cmd_timers,
          "rotate": cmd_rotate, "worktrees": cmd_worktrees, "retire": cmd_retire, "host": cmd_host, "clock": cmd_clock,
          "status": cmd_me if getattr(a, "badge", None) else cmd_roster}[a.cmd]
    try:
        return fn(a, office_dir(), now_ts())
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return getattr(e, "code", 3)
    except BrokenPipeError:  # what read the output (`| head`) has gone, after or before the work was done: no fault to name,
        with contextlib.suppress(Exception):  # and never exit 0, so a hand-in check cut off is not taken for a clean one
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())  # so the flush at exit does not fail again
        return 1
    except Exception as e:  # noqa: BLE001 - the last resort: a fault nobody foresaw is one line, not a traceback
        if os.environ.get("FOUNDRY_DEBUG") == "1":
            raise
        print(f"office.py: {a.cmd} failed: {type(e).__name__}: {' '.join(str(e).split())[:300]} (office "
              f"{office_dir().as_posix()}; FOUNDRY_DEBUG=1 prints the traceback)", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
