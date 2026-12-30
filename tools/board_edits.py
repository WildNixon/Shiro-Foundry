#!/usr/bin/env python3
"""A part of board.py: every edit of the state, made now or held.

read_argv reads an edit's command line; edit_state and edit_more make the edits; hold_edit keeps one made while the main
checkout is frozen in the office's pending-state.jsonl, and apply_pending replays them; init_state and promote are the two
that write a whole state or shift. board.py is the command.
"""
import contextlib
import copy
import datetime as dt
import io
import json
import math
import os
import re
import sys
from collections import namedtuple
from pathlib import Path

import foundry_profile as fp
import office
from board_state import (
    _SHIFT, badge_ids, BadInput, BLOCK_STATUSES, check_shape, counted_checkout, damage_at, damage_marks,
    damage_refused, damage_text, default_slots, EDIT_FLAGS, EDIT_FORMS, EDIT_OPTS, EDITS, FAIL_STATUSES, FILE_OPTS,
    git, GYM_REL, is_record, local_dt, MILESTONE_STATUSES, number, OFFICE, P, parse_or_none, parse_updated,
    pending_file, read_shape, read_state, refuse, ROADMAP_REL, rr_slots, runs_as_workflow, starter_slots,
    starter_state, STATE, STATE_REL, STATE_SCHEMA, usage_of, usage_runs, USAGE_STOP, VERDICT, WORKFLOW_GRADER,
    write_state)
from board_facts import (
    adopted_decision, check_item, dec_id_ok, DEC_PAT, loop_open, loop_series, loop_values, loop_verdict, loops_of,
    milestone_lane, next_decision_id, prune_milestones, read_ends, read_lanes, refresh_milestones, road_is_starter,
    road_plan, roadmap_text, seed_milestones)


UNREADABLE = "not a held edit: the line cannot be read; it is kept as it is and skipped (settle it by hand)"


def read_pending():
    """The held edits, one per line of the pending file. A line that is not a held edit (not JSON, not an object,
    no argv list) never stops the others: it comes back as {"_raw": the line, "failed": why}, so every reader
    skips it as a failed one, and write_pending writes the line back as it was. A line ends at "\\n" and nowhere else:
    a held text may hold U+2028, U+2029 or U+0085, which splitlines() takes for a line's end too."""
    try:
        lines = pending_file().read_text(encoding="utf-8").split("\n")
    except (OSError, ValueError):
        return []
    out = []
    for l in lines:
        if not l.strip():
            continue
        try:
            h = json.loads(l)
        except ValueError:
            h = None
        if not isinstance(h, dict) or not isinstance(h.get("argv"), list) or "_raw" in h:
            h = {"_raw": l, "failed": UNREADABLE}
        out.append(h)
    return out


def write_pending(held):
    f = pending_file()
    if not held:
        f.unlink(missing_ok=True)
        return
    fp.atomic_write(f, "".join((h["_raw"] if "_raw" in h else json.dumps(h, ensure_ascii=False)) + "\n" for h in held))


def held_id(now=None):
    """A new id for a held edit: the time it was held and eight random hex digits, unique across the file."""
    now = now or dt.datetime.now().astimezone()
    return f"{now:%Y%m%dT%H%M%S}-{os.urandom(4).hex()}"


REF_WORDS = {"blocker": "blocker", "checklist": "checklist line", "block": "block of the shift",
             "queue": "queued shift", "queue-at": "queued shift", "decision": "decision"}


Argv = namedtuple("Argv", "opts pos flags opt_at pos_at wrong")


def read_argv(argv, usage=""):
    """An edit's command line, read once for everyone: the edit takes its values, a held edit the place of each. `opts`
    is {option: value}, `pos` the texts that belong to no option, `flags` the options that take no value; `opt_at` and
    `pos_at` are where the same values and texts stand in argv ({"block": 7}, [1, 2]). `wrong` is the first thing in it
    that cannot be taken (an option the command does not have, one with no value), or ""; the rest is read all the
    same. A bare `--` ends the options, and the last of an option given twice counts."""
    cmd, opt_at, pos_at, flags, wrong, i = argv[0], {}, [], set(), "", 1
    while i < len(argv):
        a = argv[i]
        if a == "--":
            pos_at += range(i + 1, len(argv))  # everything after a bare -- is text
            break
        if not a.startswith("--"):
            pos_at.append(i)
            i += 1
            continue
        if a[2:] in EDIT_FLAGS.get(cmd, ()):
            flags.add(a[2:])
            i += 1
            continue
        value = argv[i + 1] if i + 1 < len(argv) else None
        if not wrong and a[2:] not in EDIT_OPTS[cmd]:
            wrong = f"{cmd} takes no option {a}; {usage}"
        elif not wrong and (value is None or (cmd not in ("note", "usage", "block") and value.startswith("--"))):
            # `fail --what --plan x` would file "--plan" as the failure
            wrong = f"{a} needs a value" + (" (a value may not start with --)" if value is not None else "")
        if value is not None:
            opt_at[a[2:]] = i + 1
        i += 2
    return Argv({k: argv[n] for k, n in opt_at.items()}, [argv[n] for n in pos_at], flags, opt_at, pos_at, wrong)


def ref_slot(argv):
    """(kind, index into argv) of the argument of an edit that names an item by its number in a list (`blocker rm
    2`, `checklist done|rm 2`, `block 3 done`, `checkpoint add --block 3`, `queue move ID 2`, `queue add --at 2`) or a
    question by its decision id (`decide answer|withdraw D4`, `blocker add --needs D4`), or None for one that has none."""
    if not argv:
        return None
    got = read_argv(argv)
    pos, opts = got.pos_at, got.opt_at
    cmd, verb = argv[0], (str(argv[pos[0]]) if pos else "")
    if cmd == "decide" and verb in ("answer", "withdraw") and len(pos) == 2:
        return "decision", pos[1]
    if cmd == "blocker" and verb == "add" and "needs" in opts:
        return "decision", opts["needs"]
    if cmd == "blocker" and verb == "rm" and len(pos) == 2:
        return "blocker", pos[1]
    if cmd == "checklist" and verb in ("done", "rm") and len(pos) == 2:
        return "checklist", pos[1]
    if cmd == "block" and len(pos) == 2:
        return "block", pos[0]
    if cmd == "checkpoint" and verb == "add" and "block" in opts:
        return "block", opts["block"]
    if cmd == "queue" and verb == "move" and len(pos) == 3:
        return "queue", pos[2]
    if cmd == "queue" and verb == "add" and "at" in opts:
        return "queue-at", opts["at"]
    return None


def ref_names(kind, state):
    """What each item of the list a number points into is known by, in the list's order: a blocker's text, a
    checklist line's text, a block's title (its time when it has no title), a queued shift's id."""
    if kind == "blocker":
        items, name = state.get("blockers"), lambda b: b.get("what", "") if isinstance(b, dict) else b
    elif kind == "checklist":
        items, name = state.get("checklist"), lambda c: check_item(c)[0]
    elif kind == "block":
        shift = state.get("shift") if isinstance(state.get("shift"), dict) else {}
        items, name = shift.get("blocks"), lambda b: (b.get("title") or b.get("time") or "") if isinstance(b, dict) else ""
    else:
        items, name = state.get("queue"), lambda q: (q.get("id") or "") if isinstance(q, dict) else ""
    return [str(name(x)) for x in items] if isinstance(items, list) else []


def held_ref(argv, disk, sim):
    """(ref, None) for an edit about to be held, or (None, why) when it cannot be held. A number in it (ref_slot)
    is read against the state as it is written (`disk`: the list board.py check prints during the freeze) and kept
    as the item's identity: {"kind", "arg": the argument's index in argv, "key": the text, title or id}. A
    blocker named by the start of its text is found in the state as it will be (`sim`) and kept by its whole
    text. `queue add --at` past the last place keeps key None: the end, wherever that is at replay. A decision's id
    is read in the state as it will be too, and kept with its question. (None, None) for an edit with no such
    argument, and for one edit_state itself will refuse."""
    slot = ref_slot(argv)
    if slot is None:
        return None, None
    kind, i = slot
    arg = str(argv[i])
    if kind == "decision":
        d = decision_at(sim, arg.strip())
        return ({"kind": kind, "arg": i, "key": str(d.get("question") or "")}, None) if d else (None, None)
    if not re.fullmatch(r"[0-9]+", arg):
        if kind != "blocker":
            return None, None
        hits = [n for n in ref_names(kind, sim) if n.casefold().startswith(arg.casefold())]
        return ({"kind": kind, "arg": i, "key": hits[0]}, None) if len(hits) == 1 else (None, None)
    names, n = ref_names(kind, disk), int(arg)
    word = REF_WORDS[kind]
    if kind == "queue-at" and n == len(names) + 1:
        return {"kind": kind, "arg": i, "key": None}, None
    if not 1 <= n <= len(names):
        return None, (f"no {word} {n}: the state as it is written has {len(names)}. An edit held while the main "
                      "checkout is frozen names an item by its number there (board.py check prints it); what an "
                      "edit still held adds has no number until it is applied")
    if not names[n - 1].strip():
        return None, f"the {word} {n} has no text to hold it by; make this edit after the freeze"
    return {"kind": kind, "arg": i, "key": names[n - 1]}, None


def replay_argv(argv, ref, state):
    """A held edit's command line with the item its ref names found again in `state` and its number written back:
    (argv, None), or (None, why) when the item is gone or more than one item reads the same. An edit with no ref
    is returned as it is."""
    out = list(argv)
    if not ref:
        return out, None
    kind, i, key = ref.get("kind"), ref.get("arg"), ref.get("key")
    if kind not in REF_WORDS or not isinstance(i, int) or isinstance(i, bool) or not 0 < i < len(out):
        return None, "its ref does not fit its command line"
    if kind == "decision":
        return replay_decision(out, i, str(key or ""), state)
    names, word = ref_names(kind, state), REF_WORDS[kind]
    if kind == "queue-at" and key is None:
        out[i] = str(len(names) + 1)
        return out, None
    hits = [j for j, n in enumerate(names) if n == key]
    if not hits:
        return None, f"the {word} it names is gone: {str(key)[:80]!r}"
    if len(hits) > 1:
        return None, f"{len(hits)} {word}s read {str(key)[:80]!r}: which one it names cannot be told"
    out[i] = str(hits[0] + 1)
    return out, None


def decision_at(state, did):
    """The register's entry with this id, or None."""
    decs = state.get("decisions")
    return next((d for d in decs if isinstance(d, dict) and d.get("id") == did), None) if isinstance(decs, list) else None


def replay_decision(out, i, question, state):
    """replay_argv for an edit held for a decision: the id it was given for when that is still the same question, else
    the one open decision that asks it (its held `decide ask` was filed under another number), never the same number
    with another question: the user's words answer what the user was asked."""
    did = str(out[i]).strip()
    there = decision_at(state, did)
    if there is not None and same_words(there.get("question"), question):
        return out, None
    decs = state.get("decisions") if isinstance(state.get("decisions"), list) else []
    hits = [d.get("id") for d in decs if question.strip() and isinstance(d, dict) and d.get("status", "open") == "open"
            and isinstance(d.get("id"), str) and same_words(d.get("question"), question)]
    if len(hits) == 1:
        out[i] = hits[0]
        return out, None
    return None, (f"it was held for the decision {did}, {question[:80]!r}, and "
                  + (f"{did} is another question now: {str(there.get('question') or '')[:80]!r}" if there is not None else
                     "the register has no such question"))


def held_asks():
    """The decision ids the held `decide ask` edits keep: no other question is given one of them."""
    return [i for i in (ask_id(h.get("argv")) for h in read_pending()) if i]


def ask_id(argv):
    """The id a held `decide ask` files its question under, "" for one with no --id, None for any other edit."""
    if not isinstance(argv, list) or argv[:1] != ["decide"] or not all(isinstance(a, str) for a in argv):
        return None
    got = read_argv(argv)
    return got.opts.get("id", "").strip() if got.pos[:1] == ["ask"] else None


def held_settled(state):
    """{decision id: "answered" or "withdrawn"} of the held edits that settle one of `state` and have not failed: the user
    has spoken, and the register says so once the edit is applied. An edit held for another question under the same number
    settles nothing here; nor does one of an earlier version, which kept no question, while an ask it held waits too."""
    out, held = {}, read_pending()
    unsure = any(ask_id(h.get("argv")) == "" for h in held)
    for h in held:
        if h.get("failed") or h["argv"][:1] != ["decide"] or not all(isinstance(a, str) for a in h["argv"]):
            continue
        pos, ref = read_argv(h["argv"]).pos, h.get("ref")
        if len(pos) == 2 and pos[0] in ("answer", "withdraw"):
            there = decision_at(state, pos[1].strip())
            if there and (same_words(there.get("question"), ref.get("key")) if isinstance(ref, dict) else not unsure):
                out[there["id"]] = "answered" if pos[0] == "answer" else "withdrawn"
    return out


# {decision id: why} of the numbers that may mean another question than the one they were printed for, as this run's
# replay or its look at an earlier version's asks found them
TWO_WAYS = {}


def two_ways(argv, state, held=()):
    """Why an edit that names a decision by its id is refused once, or None: the number was printed for a held question
    and is another one in the register, so the words of the user in it could land on a question the user was not asked."""
    slot = ref_slot(argv)
    if slot is None or slot[0] != "decision":
        return None
    did = str(argv[slot[1]]).strip()
    for h in held:
        if not h.get("failed") and ask_id(h.get("argv")) == did:
            note_two_ways(h["argv"], state)
    return f"refused: {TWO_WAYS[did]}" if did in TWO_WAYS else None


def note_two_ways(argv, state):
    """Keeps the number of a held `decide ask` in TWO_WAYS when `state`, the replay behind it, has another question there."""
    did, question = ask_id(argv), read_argv(argv).opts.get("question", "")
    there = decision_at(state, did)
    if there is not None and not same_words(there.get("question"), question):
        now = next((d.get("id") for d in state["decisions"] if isinstance(d, dict) and d.get("status", "open") == "open"
                    and same_words(d.get("question"), question)), None)
        TWO_WAYS[did] = (f"{did} was printed for a question held during the freeze, {question[:80]!r}, and is another one in the "
                         f"register: {str(there.get('question') or '')[:80]!r}. "
                         + (f"The held one is {now}: give {now} for it" if now else "The held one did not apply (board.py pending)")
                         + f". When {did} is meant, run this again, after the freeze if there is one")


OLD_HELD = ("an earlier version held it with no word of its question, and the roadmap or the register got new decisions "
            "since: which question {} was cannot be told. Look at board.py decide list, then make this edit by hand")


OLD_NUMBER = ("an earlier version held questions without their numbers, so what {0} was printed for cannot be told. Look at board.py "
              "decide list for the number of the question that is meant, and run this again, after the freeze if there is one")


def road_before(when):
    """The ids of the decisions the roadmap's last commit before `when` names; empty with no such commit."""
    sha = git("log", "-n1", f"--before={when.isoformat(timespec='seconds')}", "--format=%H", "--", ROADMAP_REL)
    text = git("show", f"{sha}:./{ROADMAP_REL}") if sha else ""
    return list(road_plan(text)[1]) if text else []


def name_old_asks(held, state):
    """Gives the edits held by an earlier version, in place, what this one keeps with them: a `decide ask` the id it
    printed when it was held (that version let the replay count again, so a row added to the roadmap since moved it), and
    an edit that names a decision the question it was given for. The ids are counted again as they were then: from the
    register's entries and the roadmap's rows that were there before the first held ask. An edit that names one of them is
    marked failed when the newer ones do not agree with that count, or when a newer row may have stood there already,
    not committed, and the numbers then were others: an answer is given by hand sooner than to a question the user may
    not have been asked. The asks get the counted ids unless a newer row gives one to other words: then they are filed as
    they come. True when anything changed."""
    todo, asks = [], []
    for h in held:
        argv = h.get("argv")
        if h.get("failed") or (h.get("id") and h.get("id") == state.get("_applied")) or not isinstance(argv, list) \
                or argv[:1] not in (["decide"], ["blocker"]) or not all(isinstance(a, str) for a in argv):
            continue
        slot = ref_slot(argv)
        if ask_id(argv) is not None:
            asks.append(h)
        elif not (slot and slot[0] == "decision" and not h.get("ref")):
            continue
        todo.append((h, slot))
    if not any(slot or not ask_id(h["argv"]) for h, slot in todo):
        return False
    times = [t for t in (parse_or_none(h.get("at")) for h in asks) if t]
    since = min(times) if times else None
    names, late = {}, []
    for d in state.get("decisions") if isinstance(state.get("decisions"), list) else []:
        if isinstance(d, dict) and isinstance(d.get("id"), str):
            asked = parse_or_none(d.get("asked"))  # kept to the minute, so one asked in the same minute counts as newer
            new = since and asked and asked >= (since if d.get("from") == "roadmap" else since.replace(second=0, microsecond=0))
            late += [(d["id"], d.get("question"))] if new else []
            names.update({} if new else {d["id"]: str(d.get("question") or "")})
    then, road = road_before(since) if since else [], road_plan()[1]
    for h in held:  # a row adopted in the same freeze
        argv = h.get("argv")
        if not h.get("failed") and isinstance(argv, list) and argv[:2] == ["decide", "adopt"] and argv[2:3] and argv[2] in road:
            names.setdefault(argv[2], road[argv[2]]["what"])
    rows = [(k, r["what"]) for k, r in road.items() if since and k not in names and k not in then]

    def count(there):
        """{id: question} of the held asks, counted on from the ids that were there."""
        got = {}
        for h in asks:
            did = ask_id(h["argv"]) or next_decision_id([*names, *then, *there, *got])
            if did:
                got[did] = read_argv(h["argv"]).opts.get("question", "")
        return got
    given = count([])
    named = {h["argv"][slot[1]].strip() for h, slot in todo if slot} - {*names}
    counted = len(given) == len(asks) and all(same_words(words, given.get(k)) for k, words in rows)
    sure = counted and all(same_words(words, given.get(k)) for k, words in late) and named <= {*given}
    for n in range(1, len(rows) + 1):  # the first n of the newer rows stood there, not committed; the others came after
        other = count([k for k, _ in rows[:n]])
        if named <= {*other} and all(same_words(words, other.get(k)) for k, words in rows[n:]) \
                and any(not same_words(other[k], given.get(k)) for k in named):
            sure = False
    if not sure:
        for did in {*given, *(k for k, _ in rows), *(k for k, _ in late)} - {*names}:
            TWO_WAYS[did] = OLD_NUMBER.format(did)
    ids = iter(given)
    for h, slot in todo:
        if slot is None:
            if counted:
                did = next(ids)
                h["argv"] = h["argv"] if ask_id(h["argv"]) else ask_with_id(h["argv"], did)
            continue
        did = h["argv"][slot[1]].strip()
        if did in names or sure:
            h["ref"] = {"kind": "decision", "arg": slot[1], "key": names.get(did, given.get(did, ""))}
        else:
            h["failed"] = OLD_HELD.format(did)
            print(f"  ! a held edit did not apply ({h['failed']}) and stays in {pending_file().name}: {h}")
    return True


def ask_with_id(argv, did):
    """A `decide ask` command line with the id its question got."""
    at = 2 if argv[1] == "ask" else 1  # ahead of any bare --, which ends the options
    return [*argv[:at], "--id", did, *argv[at:]]


def held_state(state, held):
    """A copy of the state as it will be once the edits already held are applied, in memory only: each held edit
    that is not marked failed is replayed on the copy, and one that does not apply there is left out, as it will
    be at the real replay."""
    sim = copy.deepcopy(state)
    applied = state.get("_applied")
    for h in held:
        if not isinstance(h, dict) or h.get("failed") or (h.get("id") and h.get("id") == applied):
            continue
        trial = copy.deepcopy(sim)
        try:
            argv, why = replay_argv(list(h["argv"]), h.get("ref"), trial)
            if why:
                continue
            with contextlib.redirect_stdout(io.StringIO()):
                # gate=False: the inbox gate was checked when the edit was held, and the replay files it unchecked
                rc = edit_state(argv, at=parse_updated(h["at"]), write=False, state=trial, gate=False)
        except (Exception, SystemExit):
            continue
        if rc == 0:
            sim = trial
    return sim


def hold_edit(argv, now):
    """Checks an edit made while the main checkout is frozen and holds it: 0 held, else the exit code of the
    refusal (the reason printed, nothing held). The number an edit names an item by is read against the written
    state and kept as the item's identity (held_ref); the edit is then checked against the state as it will be
    after the edits already held (held_state), so a second `blocker rm` of the same blocker is refused now and
    not at the replay. Under the office lock (office.Refused when it is busy)."""
    with office.locked(pending_file().parent):
        held = read_pending()
        disk, _ = read_state(required=True, fill=False)
        with contextlib.suppress(BadInput):  # a roadmap that cannot be read just now: the replay looks again
            name_old_asks(held, disk)
        sim = held_state(disk, held)
        kept = held_argv(argv)
        why = two_ways(kept, sim, held)
        if why:
            return refuse(why)
        ref, why = held_ref(kept, disk, sim)
        if why:
            return refuse(why)
        run, why = replay_argv(kept, ref, sim)
        if why:
            return refuse(f"refused: {why}, once the {sum(1 for h in held if not h.get('failed'))} edit(s) already "
                          "held are applied (board.py pending lists them)")
        after = copy.deepcopy(sim)
        rc = edit_state(run, at=now, write=False, state=after)
        if rc:
            return rc
        if ask_id(kept) == "":  # the id it printed is the question's: an answer held next names it, and so does the roadmap
            kept = ask_with_id(kept, after["decisions"][0]["id"])
        write_pending(held + [{"id": held_id(now), "at": now.isoformat(timespec="seconds"), "argv": kept,
                               **({"ref": ref} if ref else {})}])
    return 0


def apply_pending():
    """Replays the held edits in order, each with the time it was made, in the main checkout only (anywhere else
    they would land in the wrong state.json and be lost). Under the office lock, so two writers never replay the
    same lines. Each edit is one step that a kill cannot double: the state is written with the edit's id in
    `_applied`, then the pending file is rewritten without it; a replay that finds the state's `_applied` on a
    held edit drops that edit instead of applying it again. An edit that names an item by a number finds the item
    again by what it was held as (replay_argv). A line that does not apply stays in the file, marked with the
    reason, for the manager to settle by hand; the later ones are still applied."""
    if not counted_checkout() or not pending_file().exists():
        return 0
    done = fresh = 0
    left = []
    try:
        with office.locked(pending_file().parent):
            held = read_pending()
            if not held:
                if pending_file().read_text(encoding="utf-8", errors="replace").strip():
                    print(f"  ! {pending_file().as_posix()} cannot be read as held edits; nothing was applied. Settle "
                          "it by hand, then delete it")
                else:
                    write_pending([])
                return 0
            if any(not h.get("id") and "_raw" not in h for h in held):  # a file from before the ids: name each line first
                for h in held:
                    if not h.get("id") and "_raw" not in h:
                        h["id"] = held_id()
                write_pending(held)
            try:
                state = read_state(required=True, fill=False)[0]
                applied = state.get("_applied")
                if name_old_asks(held, state):
                    write_pending(held)
            except BadInput as e:
                print(f"  ! the held edits were not applied this time: {e}. They stay held, as they were")
                return 0
            except SystemExit as e:
                # The state cannot be read just now (a merge marker in it, a half-saved file). That says nothing
                # about the held edits: they stay as they are, unmarked, and the next writing command tries again.
                print(f"  ! the held edits were not applied this time: the state cannot be read ({e}). They stay held, "
                      "as they were; mend state.json and run a writing command again")
                return 0
            todo = list(held)
            while todo:
                h = todo.pop(0)
                if h.get("failed"):
                    left.append(h)
                    continue
                if h["id"] == applied:
                    # the state has it and the file still listed it: a run was cut between the two writes
                    print(f"  a held edit was already in the state (an earlier run was cut short); not applied twice: "
                          f"{' '.join(map(str, h.get('argv', [])))[:120]}")
                    write_pending(left + todo)
                    continue
                fresh += 1
                try:
                    state, _ = read_state(required=True, fill=False)
                except (SystemExit, OSError) as e:  # the state went unreadable part way: stop, mark nothing
                    print(f"  ! the held edits were not all applied this time: the state cannot be read ({e}). "
                          f"{len(todo) + 1} stay held, as they were")
                    write_pending(left + [h] + todo)
                    return done
                try:
                    argv, why = replay_argv(list(h["argv"]), h.get("ref"), state)
                    rc = why or edit_state(argv, at=parse_updated(h["at"]), state=state, applied=h["id"])
                except (OSError, BadInput) as e:
                    # the write itself failed (a full disk, a file another program holds), or the edit needs a part of
                    # the state or the roadmap that is damaged just now: not the edit's fault.
                    # It stays held, unmarked, with the ones after it.
                    why = str(e) if isinstance(e, BadInput) else f"{type(e).__name__}: {e}"
                    print(f"  ! the held edits were not all applied this time ({why}); "
                          f"{len(todo) + 1} stay held, as they were")
                    write_pending(left + [h] + todo)
                    return done
                except (Exception, SystemExit) as e:  # one bad line must not lose the others
                    rc = f"{type(e).__name__}: {e}"
                if ask_id(h["argv"]):
                    note_two_ways(h["argv"], state)
                elif ask_id(h["argv"]) == "" and rc == 0:  # an earlier version's, filed under a number nobody was told
                    TWO_WAYS[state["decisions"][0]["id"]] = OLD_NUMBER.format(state["decisions"][0]["id"])
                if rc == 0:
                    done += 1
                    ref = h.get("ref") or {}
                    if ref.get("kind") == "decision" and argv[ref["arg"]] != h["argv"][ref["arg"]]:
                        print(f"  (it was held for {h['argv'][ref['arg']]}; that question is {argv[ref['arg']]} now)")
                else:
                    left.append({**h, "failed": str(rc)})
                    print(f"  ! a held edit did not apply ({rc}) and stays in {pending_file().name}: {h}")
                write_pending(left + todo)
    except office.Refused as e:
        print(f"  ! the held edits were not applied this time: {e}")
        return 0
    except OSError as e:
        print(f"  ! the held edits were not all applied this time ({type(e).__name__}: {e}); the next writing command "
              "goes on from here")
        return done
    if fresh:
        print(f"applied {done} of {fresh} edit(s) held while the main checkout was frozen")
    raw = sum(1 for h in left if "_raw" in h)
    if raw:
        print(f"  ! {raw} line(s) of {pending_file().as_posix()} cannot be read as a held edit: kept and skipped "
              "(board.py pending shows them)")
    if len(left) > raw:
        print(f"  ! {len(left) - raw} held edit(s) did not apply: make them by hand, then delete {pending_file().as_posix()}")
    return done


@damage_refused
def init_state():
    """`init`: writes the starter state when the project has none. An existing state is never overwritten (exit 3)."""
    if STATE.exists():
        return refuse(f"refused: {STATE.as_posix()} exists; init never overwrites a state. Edit it with the edit "
                      f"commands ({', '.join(EDITS)}), or by hand.", 3)
    STATE.parent.mkdir(parents=True, exist_ok=True)
    state = starter_state()
    # a roadmap that is already there names milestones and decisions: the state starts with them (what `milestone
    # sync` and `decide adopt` do later), so the road graph and the check agree with it from the first block
    # The starter roadmap founder.py init writes is the exception: its rows are examples, so nothing is taken from it
    starter = road_is_starter()
    road_ms, road_decs = ({}, {}) if starter else road_plan()
    seeded = seed_milestones(state, road_ms)
    now = dt.datetime.now().astimezone()
    state["decisions"] = [adopted_decision(k, d, now) for k, d in reversed(list(road_decs.items()))]
    write_state(state)
    if seeded or road_decs:
        took = ", ".join(d["id"] + " " + d["status"] for d in reversed(state["decisions"]))
        print(f"from {ROADMAP_REL}: " + "; ".join(x for x in (
            f"{len(seeded)} milestone(s), planned ({', '.join(seeded)})" if seeded else "",
            f"{len(road_decs)} decision(s) in the register ({took})" if road_decs else "") if x))
    slots = starter_slots()
    print(f"wrote {STATE.as_posix()}: Now, an empty shift (crew_max {P.get('limits.crew_max', 4)}), the rota's slots "
          f"({', '.join(s['id'] + ' ' + s['start'] for s in slots)})"
          + (f", each with its research-and-review window ({', '.join(s['rr'] for s in slots)}; board.py rota slots "
             "turns the check of them on)" if all(s.get("rr") for s in slots) else "")
          + f", usage stop {USAGE_STOP}%. Next: "
          + (f"the founder writes {ROADMAP_REL} (it is still the starter, so no milestone or decision was taken from "
             "it), then board.py milestone sync and board.py decide adopt <id> for its decisions; " if starter else
             "" if seeded else "milestones (board.py milestone set); ")
          + "the first shift plan (board.py queue add), then board.py promote.")
    return 0


@damage_refused
def promote():
    """Moves the first queued shift into "shift" once every block of the current one is done or skipped."""
    state, _ = read_state(required=True, fill=False)
    queue = state.get("queue", [])
    blocks = state.get("shift", {}).get("blocks", [])
    if not queue:
        return refuse("nothing queued; write the next shift plan into queue")
    if blocks and not all(b.get("status") in ("done", "skipped") for b in blocks):
        return refuse("the current shift still has pending blocks; mark them done or skipped first")
    old_id = state.get("shift", {}).get("id")
    nxt = queue.pop(0)
    lacks = [k for k in ("id", "title", "blocks") if not nxt.get(k)]
    if lacks:
        return refuse(f"refused: the next queued shift ({nxt.get('id') or nxt.get('title') or 'the first'}) has no "
                      f"{' and no '.join(lacks)}; take it out (board.py queue rm) or fix it by hand")
    new_blockers = [dict(b, shift=nxt["id"]) for b in nxt.pop("blockers", [])]
    state["shift"] = {"id": nxt["id"], "title": nxt["title"],
                      "when": nxt.get("when", "not started; it starts on the user's call"),
                      "plan_file": f"{STATE_REL} (these blocks)",
                      **{k: nxt[k] for k in ("milestone", "crew_max", "heavy_ok", "workflow_ok") if k in nxt},
                      "before_start": nxt.get("before_start", []),
                      # a queued block may have no status: it is written here, so every reader has the same word
                      "blocks": [{**b, "status": b.get("status") or "pending"} if isinstance(b, dict) else b for b in nxt["blocks"]]}
    # the finished shift's own blockers go with it; the standing ones (untagged) stay
    state["blockers"] = new_blockers + [b for b in state.get("blockers", []) if not old_id or b.get("shift") != old_id]
    state["queue"] = queue
    state["updated"] = dt.datetime.now().astimezone().isoformat(timespec="minutes")
    write_state(state)
    print(f"promoted {nxt['id']}; {len(queue)} shift(s) still queued. Set Now (board.py now --headline ... --position ...) "
          "and the shift's when (board.py shift set --when ... --by ...), then commit.")
    return 0


def load_json_arg(value, what):
    """A --file value as (data, None), or (None, why): a path to a JSON file, or the JSON itself (how a held edit
    keeps the file it was given)."""
    s = str(value or "").strip()
    try:
        if s[:1] in ("[", "{"):
            return json.loads(s), None
        return json.loads(Path(s).read_text(encoding="utf-8-sig")), None
    except OSError as e:
        return None, f"{what} {s}: the file could not be read ({e.strerror or e})"
    except (ValueError, RecursionError) as e:
        return None, f"{what} {s[:60]}: not JSON ({e})"


def code_tip(limit=500):
    """(short sha, None) of the last commit on this branch that is not only records (the map's own files, reports,
    notes, a counted run's records: is_record), or (None, why). It is what `now --tree auto` writes."""
    out = git("log", f"-n{limit}", "--first-parent", "-m", "--name-only", "--format=%x01%h")
    if not out:
        return None, "git gave no history here"
    for chunk in out.split("\x01"):
        lines = [l.strip() for l in chunk.splitlines() if l.strip()]
        if lines and any(not is_record(f.strip('"')) for f in lines[1:]):
            return lines[0], None
    return None, f"none of the last {limit} commits touches anything but records"


def held_argv(argv):
    """An edit's command line as it is held: a --file or --crew-file path becomes the JSON read now, and `now --tree
    auto` the commit it means now, so the edit applied later is the one that was made."""
    out = list(argv)
    for name, i in read_argv(argv).opt_at.items():
        if name in FILE_OPTS and name in EDIT_OPTS[out[0]]:
            data, why = load_json_arg(out[i], "--" + name)
            if why is None:
                out[i] = json.dumps(data, ensure_ascii=False)
        elif name == "tree" and out[0] == "now" and out[i] == "auto":
            out[i] = code_tip()[0] or "auto"
    return out


def same_badge(a, b):
    """True when two texts open with the same badge id ("EMP-03" and "EMP-03 m1-builder")."""
    a, b = str(a or "").split(), str(b or "").split()
    return bool(a and b) and a[0].upper() == b[0].upper()


def blocks_problem(blocks, where):
    """Why a list of blocks (a shift plan's) cannot be taken, or None: each is an object with a title, its fields
    are of the kind the map reads (STATE_SCHEMA), and none has a status yet but pending."""
    if not isinstance(blocks, list) or not blocks:
        return f"{where} must be a list of blocks, at least one"
    for i, b in enumerate(blocks, 1):
        if not isinstance(b, dict) or not str(b.get("title") or "").strip():
            return f"{where}: block {i} must be an object with a title"
        if b.get("status", "pending") != "pending":
            return f"{where}: block {i} is {b.get('status')!r}; a planned block is pending"
    found = []
    read_shape(blocks, _SHIFT["blocks"], where, found)
    if found:
        return f"{found[0][0]} {found[0][1]}"
    return None


def shift_ids(state):
    """The ids of the current shift and of every queued one."""
    return [x for x in [(state.get("shift") or {}).get("id")] + [q.get("id") for q in state.get("queue") or []
                                                                if isinstance(q, dict)] if x]


def bars(text):
    """An option's "a | b" as its texts, the empty ones left out. Every | parts two of them; in a roadmap's table a cell
    may hold an escaped one, and row_cells reads those."""
    return [x.strip() for x in str(text or "").split("|") if x.strip()]


def next_numbered(items, prefix):
    """The id after the highest <prefix><number> in a list: F001 for an empty one."""
    nums = [int(m.group(1)) for x in items if isinstance(x, dict) for m in [re.fullmatch(prefix + r"(\d+)", str(x.get("id", "")))] if m]
    return f"{prefix}{(max(nums) if nums else 0) + 1:03d}"


def slots_from_profile(state, rota, slots, raw, named, now, no, keep):
    """`rota slots --from-profile`: the profile's slot ids and start times written into rota.slots, for edit_more. A
    window keeps the length it had (`raw` minutes when --rr-min names it; a slot with none takes the others' length when
    they share one, else `raw`), any other key of a slot stays, and rota.rr_since is left alone."""
    bad = P.slots_misread()
    if bad:
        return no(f"refused: the profile's [slots] have a start that is no HH:MM ({', '.join(bad)}); write it as five "
                  'characters, "08:00", or "" to leave the slot out. Nothing changed')
    new = P.slots_over({str(s.get("id")): s.get("start") for s in slots if isinstance(s, dict)})
    if not new:
        return no("refused: the profile's [slots] name no slot with a start HH:MM; nothing changed")
    keep("rota.slots*")
    had = {str(s.get("id")): s for s in slots if isinstance(s, dict)}
    lengths = {}
    if not named:
        for k, s in had.items():
            m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*[–-]\s*(\d{1,2}):(\d{2})\s*", str(s.get("rr") or ""))
            if m:
                lengths[k] = ((int(m[3]) * 60 + int(m[4]) - int(m[1]) * 60 - int(m[2])) % 1440)
        raw = str(next(iter(lengths.values()))) if len(set(lengths.values())) == 1 else raw
    if not re.fullmatch(r"[0-9]+", raw):
        return no(f"--rr-min takes whole minutes; not {raw!r}")
    try:
        rows = [{**had.get(s["id"], {}), **s} for s in new]
        rota["slots"] = [rr_slots(rows, lengths.get(s["id"], int(raw)))[i] for i, s in enumerate(rows)]
    except (ValueError, KeyError, TypeError) as e:
        return no(f"refused: {e}; --rr-min <minutes> names a window that fits")
    was = {k: s.get("start") for k, s in had.items()}
    said = ("rota slots taken from the profile: "
            + ", ".join(f"{s['id']} {s['start']} (window {s['rr']})" for s in rota["slots"])
            + "; they were " + ", ".join(f"{k} {v}" for k, v in was.items()))
    if was == {s["id"]: s["start"] for s in rota["slots"]}:
        return 0, said
    days = rota.get("days") if isinstance(rota.get("days"), list) else []
    lost = sorted({f"{e.get('date')} {k}" for e in days if isinstance(e, dict) and str(e.get("date")) >= f"{now:%Y-%m-%d}"
                   for k in had if k in e and k not in {s["id"] for s in new}})
    return 0, (said + ". The manager's timers still have the old times: remove manager-timers.json from the office and run "
               f"{OFFICE} timers init --by \"<the manager's line>\""
               + (f". The rota still names a slot that is gone: {', '.join(lost)}" if lost else ""))


def edit_more(cmd, opts, flags, pos, state, now):
    """The edits a manager makes every block (log, now, rota, checkpoint, blocker, checklist, shift, queue,
    rounds, milestone), on a loaded state: (0, what was done), or (exit code, None) with the reason printed and the state
    not to be written. Exit 2 is a command that cannot be read or names something unknown; exit 3 is a rule's
    refusal (a milestone done whose lane has not passed, a grader who is the builder, blocks replaced after work
    began, a round after a STOP)."""
    usage = usage_of(cmd)
    verb = None if cmd == "now" else (pos[0] if pos else "")
    form = EDIT_FORMS.get((cmd, verb))
    if form is None or any(k not in form[0] for k in [*opts, *flags]):
        return refuse(usage), None
    args = pos if cmd == "now" else pos[1:]
    stamp = now.isoformat(timespec="minutes")

    def no(msg, rc=2):
        return refuse(msg, rc), None

    def text(k):
        return str(opts.get(k) or "").strip()

    def listed(key):
        """state[key] as a list (made when absent), or None when someone typed something else there."""
        v = state.setdefault(key, [])
        return v if isinstance(v, list) else None

    def index(arg, items, what):
        """A 1-based number into items as a 0-based index, or None."""
        return int(arg) - 1 if re.fullmatch(r"[0-9]+", str(arg)) and 1 <= int(arg) <= len(items) else None

    def add_note(line):
        notes = listed("notes")
        if notes is None:  # the note is all that is left of what was removed: without it the item would be lost
            raise BadInput("state.notes is not a list, and what this command removes is kept there; fix it by hand first")
        notes.insert(0, {"at": stamp, "by": text("by") or "board.py", "text": line})

    rota = state.get("rota") if isinstance(state.get("rota"), dict) else None
    slots = (rota or {}).get("slots") or default_slots()
    shift = state.get("shift") if isinstance(state.get("shift"), dict) else None
    worked_on = {"checkpoint": "checkpoints", "blocker": "blockers", "checklist": "checklist", "queue": "queue",
                 "rounds": "rounds"}.get(cmd)
    if worked_on and listed(worked_on) is None:
        return no(f"state.{worked_on} is not a list; fix it by hand first")

    def keep(*paths):
        """Refuses an edit that would write over something in the file that cannot be read: it is someone's, and
        only a person can say what it meant."""
        found = damage_at(state, *paths)
        if found:
            raise BadInput(f"{damage_text(found)}, and this command would write over it; fix it by hand first")

    if cmd == "log":
        log = listed("log")
        if args or not text("by") or not text("title"):
            return no(usage)
        if log is None:
            return no("state.log is not a list; fix it by hand first")
        slot = text("slot") or office.slot_at((rota or {}).get("slots"), now.timestamp())[0]
        if slot not in [s.get("id") for s in slots]:
            return no(f"--slot {slot}: the rota's slots are {', '.join(str(s.get('id')) for s in slots)}")
        commits = [x for x in re.split(r"[,\s]+", text("commits")) if x]
        odd = [c for c in commits if not re.fullmatch(r"[0-9a-f]{7,40}", c)]
        if odd:
            return no(f"--commits takes commit hashes (7 to 40 hex digits), comma-separated; not {', '.join(odd)}")
        verdicts = bars(opts.get("verdicts"))
        odd = [v for v in verdicts if not re.search(r"\b(?:" + "|".join(VERDICT) + r")\b", v)]
        if odd:
            return no(f"--verdicts: each item names a verdict word ({', '.join(VERDICT)}), as in \"G1 PASS | G2 FAIL\"; "
                      f"not {odd[0]!r}")
        if "crew-file" in opts and "crew" in opts:
            return no("give the crew once: --crew-file (the list office.py end-shift --out wrote) or --crew \"a | b\"")
        crew = bars(opts.get("crew"))
        if "crew-file" in opts:
            crew, why = load_json_arg(opts["crew-file"], "--crew-file")
            if why or not isinstance(crew, list) or any(not isinstance(x, str) for x in crew):
                return no(why or "--crew-file must hold a JSON list of lines, as office.py end-shift --out writes it")
        log.insert(0, {"date": f"{now:%Y-%m-%d}", "time": f"{now:%H:%M}", "slot": slot, "title": text("title"),
                       "by": text("by"), "done": bars(opts.get("done")), "not_done": bars(opts.get("not-done")),
                       "verdicts": verdicts, "commits": commits, "next": text("next"), **({"crew": crew} if crew else {})})
        return 0, f"log entry added ({now:%Y-%m-%d %H:%M}, {slot} slot): {text('title')[:80]}"

    if cmd == "now":
        if args or not opts or any(not text(k) for k in opts):
            return no(usage)
        tree = text("tree")
        if tree == "auto":
            tree, why = code_tip()
            if not tree:
                return no(f"--tree auto: {why}; name the commit")
        elif tree:
            if not re.fullmatch(r"[0-9a-f]{7,40}", tree):
                return no(f"--tree takes a commit hash (7 to 40 hex digits) or auto; not {tree!r}")
            if git("rev-parse", "--git-dir") and git("cat-file", "-t", tree) != "commit":
                return no(f"--tree {tree}: git knows no such commit here")
        keep("now")
        if not isinstance(state.get("now"), dict):
            state["now"] = {}
        for k in ("headline", "position"):
            if k in opts:
                state["now"][k] = text(k)
        if tree:
            state["now"]["tree"] = tree
        return 0, "now updated (" + ", ".join(f"tree {tree}" if k == "tree" else k for k in opts) + ")"

    if cmd == "rota":
        if rota is None:
            if state.get("rota") is not None:
                return no("state.rota is not an object; fix it by hand first")
            rota = state["rota"] = {}
        if verb == "slots":
            if args:
                return no(usage)
            raw = text("rr-min") or str(P.get("slots.review_window_min", 90))
            if "from-profile" in flags:
                return slots_from_profile(state, rota, slots, raw, "rr-min" in opts, now, no, keep)
            if not re.fullmatch(r"[0-9]+", raw):
                return no(f"--rr-min takes whole minutes; not {raw!r}")
            keep("rota.slots*")
            try:
                rota["slots"] = rr_slots(slots, int(raw))
            except (ValueError, KeyError, TypeError) as e:
                return no(f"refused: {e}")
            since = ""
            if not rota.get("rr_since"):
                rota["rr_since"] = stamp
                since = f"; the check holds every slot that starts after {stamp} to its window"
            return 0, ("research-and-review windows written: "
                       + ", ".join(f"{s['id']} {s['rr']}" for s in rota["slots"]) + since)
        try:
            date = dt.date.fromisoformat(text("date"))
        except ValueError:
            return no(usage)
        sid = text("slot")
        sl = next((s for s in slots if s.get("id") == sid), None)
        new = {k: text(k) for k in ("shift", "manager", "ends", "note") if k in opts}
        if args or not new:
            return no(usage)
        if sl is None:
            return no(f"--slot {sid}: the rota's slots are {', '.join(str(s.get('id')) for s in slots)}")
        days = rota.setdefault("days", [])
        if not isinstance(days, list):
            return no("state.rota.days is not a list; fix it by hand first")
        if new.get("shift"):
            known = set(shift_ids(state)) | {str(v.get("shift")) for e in days if isinstance(e, dict)
                                            for v in e.values() if isinstance(v, dict) and v.get("shift")}
            if new["shift"] not in known:
                return no(f"--shift {new['shift']}: not the id of the shift, of a queued one, or of one the rota already "
                          f"names ({', '.join(sorted(known)) or 'none yet'})")
        if new.get("manager") and not re.match(r"[A-Z]+-\d+(?!\S)", new["manager"]):
            return no(f"--manager opens with a badge id (MGR-4); not {new['manager']!r}")
        if new.get("ends"):
            t0 = dt.datetime.fromisoformat(f"{date.isoformat()}T{sl['start']}:00").astimezone()
            _, s0, s1 = office.slot_at(slots, t0.timestamp())
            _, why = read_ends(sid, s0, s1, new["ends"])
            if why:
                return no("refused: " + why)
        day = next((e for e in days if isinstance(e, dict) and e.get("date") == date.isoformat()), None)
        if day is None:
            day = {"date": date.isoformat()}
            dates = [str(e.get("date")) for e in days if isinstance(e, dict)]
            newest_first = len(dates) > 1 and dates == sorted(dates, reverse=True) and dates != sorted(dates)
            at = next((i for i, e in enumerate(days) if isinstance(e, dict) and
                       (str(e.get("date")) < day["date"] if newest_first else str(e.get("date")) > day["date"])), len(days))
            days.insert(at, day)
        keep(f"rota.days[{days.index(day)}].{sid}")
        entry = day[sid] if isinstance(day.get(sid), dict) else {}
        for k, v in new.items():
            if v:
                entry[k] = v
            else:
                entry.pop(k, None)  # an empty value takes the key out (a mistyped end)
        day[sid] = entry
        return 0, f"rota {date.isoformat()} {sid}: " + ", ".join(f"{k} {v or 'removed'}" for k, v in new.items())

    if cmd == "checkpoint":
        cps = state["checkpoints"]
        if verb == "add":
            lane, ms = text("lane"), text("milestone")
            if args or not lane or not ms or not re.fullmatch(r"[\w.-]+", lane):
                return no(usage)
            if any(isinstance(cp, dict) and cp.get("lane") == lane for cp in cps):
                return no(f"{lane} already has a checkpoint; change it with board.py checkpoint set {lane}")
            if same_badge(text("builder"), text("grader")):
                return no(f"refused: the grader is the builder ({text('grader')}); a grader is independent", 3)
            if runs_as_workflow(text("grader")):
                return no(WORKFLOW_GRADER.format(text("grader")), 3)
            blocks = (shift or {}).get("blocks") or []
            n = None
            if "block" in opts:
                n = index(opts["block"], blocks, "block")
                if n is None:
                    return no(f"--block takes a block of the current shift (1-{len(blocks)}); not {opts['block']!r}")
            cps.append({"lane": lane, "milestone": ms, "shift": (shift or {}).get("id"), "builder": text("builder"),
                        "grader": text("grader"), "set_at": f"{now:%Y-%m-%d %H:%M}", "note": text("note")})
            if n is not None:
                blocks[n]["checkpoint"] = lane
            if isinstance(state.setdefault("lanes", {}), dict):
                state["lanes"].setdefault(lane, ms)  # the lane's row on the map, named by what it gates
            return 0, (f"checkpoint {lane} set for {ms}" + (f", on block {n + 1}" if n is not None else "")
                       + ("" if text("grader") else "; it has no grader yet"))
        cp = next((x for x in cps if isinstance(x, dict) and x.get("lane") == (args[0] if len(args) == 1 else None)), None)
        if len(args) != 1 or not opts:
            return no(usage)
        if cp is None:
            return no(f"no checkpoint {args[0]} in state.checkpoints; add it with board.py checkpoint add")
        new = {**cp, **{k: text(k) for k in opts}}
        if same_badge(new.get("builder"), new.get("grader")):
            return no(f"refused: the grader would be the builder ({new.get('grader')}); a grader is independent", 3)
        if "grader" in opts and runs_as_workflow(text("grader")):
            return no(WORKFLOW_GRADER.format(text("grader")), 3)
        cp.update({k: text(k) for k in opts})
        return 0, f"checkpoint {args[0]}: " + ", ".join(f"{k} {text(k) or 'cleared'}" for k in opts)

    if cmd == "rounds":
        loops = state["rounds"]

        def count(k, most=999):
            """An option's whole number from 1 to `most`, or None."""
            return int(text(k)) if re.fullmatch(r"[0-9]{1,3}", text(k)) and 1 <= int(text(k)) <= most else None

        if verb == "open":
            rid, lane = text("id"), text("lane")
            if args or not lane or not text("by") or not re.fullmatch(r"\w[\w.-]*", rid):
                return no(usage)
            cap, dry = count("cap"), count("until-dry")
            if cap is None:
                return no(f"--cap takes the most rounds the loop may have, 1 to 999, stated before round one; not {text('cap')!r}")
            if "until-dry" in opts and (dry is None or dry > cap):
                return no(f"--until-dry takes how many rounds in a row may find nothing new, 1 to the cap ({cap}); not "
                          f"{text('until-dry')!r}")
            used = next((x.get("id") for x in loops_of(state) if same_words(x.get("id"), rid)), None)  # r1 is R1 to a reader
            if used:
                return no(f"refused: there is a loop {used} already (board.py rounds status {used}); a new loop has a new id", 3)
            same = [x for x in loops_of(state) if same_words(x.get("lane"), lane)]
            for x in same:
                if loop_open(x):
                    n = len(loop_series(x))
                    return no(f"refused: {lane} already has the open loop {x.get('id')}"
                              + (f" with {n} round(s), and a cap is stated before round one. Go on with it (board.py rounds "
                                 f"add {x.get('id')}), raise its cap on the user's words (rounds cap), or end it first "
                                 f"(rounds close {x.get('id')} --note \"why\")" if n else ", with no round yet: use it"), 3)
            # the count starts again here: the record says so when the loop before it had not come to 0
            before = same[-1] if same and loop_series(same[-1]) and loop_verdict(same[-1])[0] != "DONE" else None
            loops.append({"id": rid, "lane": lane, "cap": cap, **({"until_dry": dry} if dry else {}), "by": text("by"),
                          "opened": stamp, **({"after": str(before.get("id"))} if before else {}), "series": []})
            return 0, (f"loop {rid} opened on {lane}: at most {cap} round(s)" + (f", or until {dry} in a row find nothing new" if dry else "")
                       + (f". The loop before it, {before.get('id')}, was closed at {loop_verdict(before)[0]} ({loop_values(before, 12)})" if before else ""))
        if len(args) != 1:
            return no(usage)
        i = next((i for i, x in enumerate(loops) if isinstance(x, dict) and x.get("id") == args[0]), None)
        if i is None:
            return no(f"no loop {args[0]} in state.rounds (board.py rounds list); open it first with board.py rounds open")
        loop, rid = loops[i], args[0]
        keep(f"rounds[{i}]*")
        word, why = loop_verdict(loop)
        if loop.get("closed"):
            return no(f"refused: {rid} is closed; open a new loop (board.py rounds open)", 3)
        if verb == "close":
            if not text("note") and word != "DONE":
                return no(f"{rid} stands at {word}, {why}: closing it takes --note \"why\", for the next manager")
            loop["closed"] = {"at": stamp, "by": text("by") or "board.py", "note": text("note")}
            return 0, (f"{rid} closed at {word} after {len(loop_series(loop))} round(s)"
                       + (f"; {loop['failure']} stays as it is (board.py fail set {loop['failure']})" if loop.get("failure") else ""))
        if verb == "cap":
            cap = count("cap")
            if cap is None:
                return no(usage)
            if not text("words"):
                return no("refused: a cap was stated before round one, so raising it is the user's: --words \"the user's own words\"")
            if word == "DONE":
                return no(f"refused: {rid} is DONE, {why}; there is nothing to raise", 3)
            if cap <= loop["cap"]:
                return no(f"refused: {rid} has a cap of {loop['cap']}, and a cap is only raised; to end the loop sooner: board.py "
                          f"rounds close {rid} --note \"why\"", 3)
            loop.setdefault("caps", []).append({
                "at": stamp, "by": text("by") or "board.py", "was": loop["cap"], "cap": cap, "words": text("words"),
                # a STOP that is lifted starts the rows of idle rounds afresh, or the loop would still stand at it
                **({"from_round": len(loop_series(loop))} if word == "STOP" else {}),
                **({"failure": loop["failure"]} if loop.get("failure") else {})})
            filed = loop.pop("failure", None)
            loop["cap"] = cap
            return 0, (f"{rid} may have {cap} rounds, on the user's words" + (f"; its STOP ({why}) is lifted" if word == "STOP" else "")
                       + (f". {filed} stays open: close it with board.py fail set {filed} --status fixed|dropped --note \"why\""
                          if filed else ""))
        value, sha = text("value"), text("commit")
        if not value or not sha:
            return no(usage)
        if not re.fullmatch(r"[0-9]{1,12}" + ("" if loop.get("until_dry") else r"(?:\.[0-9]{1,6})?"), value):
            return no("--value takes " + ("how many new things this round found, a whole number" if loop.get("until_dry") else
                                          "a number that should fall, 0 or more (failures left, findings open)") + f"; not {value!r}")
        if not re.fullmatch(r"[0-9a-f]{7,40}", sha):
            return no(f"--commit takes the hash of the commit the round ran on (7 to 40 hex digits); not {sha!r}")
        if git("rev-parse", "--git-dir") and git("cat-file", "-t", sha) != "commit":
            return no(f"--commit {sha}: git knows no such commit here")
        if word == "DONE":
            return no(f"refused: {rid} is DONE, {why}; a new search or fix round is a new loop (board.py rounds open)", 3)
        if word == "STOP":
            return no(f"refused: {rid} stands at STOP, {why} ({loop_values(loop, 12)})" + (f", filed as {loop['failure']}" if loop.get("failure") else "")
                      + f". It goes on only when the user raises the cap (board.py rounds cap {rid} --cap <n> --words \"the user's own "
                      f"words\"); or close it (rounds close {rid} --note \"why\") and open a new loop", 3)
        num = float(value)
        loop.setdefault("series", []).append({"value": int(num) if num == int(num) else num, "commit": sha, "at": stamp,
                                              **({"by": text("by")} if text("by") else {})})
        word, why = loop_verdict(loop)
        n = len(loop_series(loop))
        if word == "STOP":
            fails = listed("failures")
            if fails is None:
                raise BadInput("state.failures is not a list, and a STOP is filed there; fix it by hand first")
            loop["failure"] = next_numbered(fails, "F")
            fails.append({"id": loop["failure"], "at": f"{now:%Y-%m-%d}",
                          # no lane in its field: an entry naming a lane covers that lane's failing runs too (failure_for)
                          "lane": None, "run_id": None, "verdict": None,
                          "what": f"the rounds {rid} on {loop['lane']} stopped at round {n}: {why}. The series: "
                                  + ", ".join(f"{x.get('value')} ({str(x.get('commit') or '?')[:10]})" for x in loop_series(loop)),
                          "plan": "", "owner": "", "status": "open", "shift": (shift or {}).get("id")})
        return 0, (f"{rid} round {n}: {word}, {why}. The series: {loop_values(loop, 12)}"
                   + (f". {loop['failure']} filed; no round {n + 1} without the user's words (rounds cap)" if word == "STOP" else ""))

    if cmd == "blocker":
        bl = state["blockers"]
        if verb == "add":
            if args or not text("what") or not text("owner"):
                return no(usage)
            needs = text("needs")
            if needs and not any(isinstance(d, dict) and d.get("id") == needs for d in state.get("decisions") or []):
                return no(f"--needs {needs}: no such decision in the register (board.py decide list); file it first with "
                          "board.py decide ask")
            if text("shift") and text("shift") not in shift_ids(state):
                return no(f"--shift {text('shift')}: not the id of the shift or of a queued one "
                          f"({', '.join(shift_ids(state)) or 'none'})")
            bl.append({"what": text("what"), "owner": text("owner"), **({"needs": needs} if needs else {}),
                       **({"shift": text("shift")} if text("shift") else {}), "at": stamp})
            return 0, (f"blocker {len(bl)} added" + (f" (it waits on {needs})" if needs else "")
                       + (f", for the shift {text('shift')}" if text("shift") else ", standing"))
        if len(args) != 1 or not text("note"):
            return no(usage)
        n = index(args[0], bl, "blocker")
        if n is None and not re.fullmatch(r"[0-9]+", args[0]):
            hits = [i for i, b in enumerate(bl) if isinstance(b, dict)
                    and str(b.get("what", "")).casefold().startswith(args[0].casefold())]
            if len(hits) > 1:
                return no(f"{len(hits)} blockers start with {args[0]!r}; give more of the text, or the number")
            n = hits[0] if hits else None
        if n is None:
            return no(f"no blocker {args[0]!r}: there are {len(bl)}, numbered as board.py check prints them")
        gone = bl.pop(n)
        what = gone.get("what", "") if isinstance(gone, dict) else str(gone)
        add_note(f"Blocker cleared: {what} ({text('note')})")
        return 0, f"blocker {n + 1} removed: {str(what)[:80]}"

    if cmd == "checklist":
        cl = state["checklist"]
        if verb == "add":
            if len(args) != 1 or not args[0].strip():
                return no(usage)
            cl.append(args[0].strip())
            return 0, f"checklist line {len(cl)} added"
        if verb == "reset":
            if args:
                return no(usage)
            keep("checklist[*")
            cl[:] = [check_item(c)[0] for c in cl]
            return 0, f"checklist: every tick cleared ({len(cl)} line(s))"
        n = index(args[0], cl, "line") if len(args) == 1 else None
        if n is None:
            return no(usage.replace("<n>", f"<1-{len(cl)}>"))
        if verb == "done":
            keep(f"checklist[{n}]")
            cl[n] = {"text": check_item(cl[n])[0], "done": stamp}
            return 0, f"checklist line {n + 1} ticked"
        gone = cl.pop(n)
        return 0, f"checklist line {n + 1} removed: {check_item(gone)[0][:80]}"

    if cmd == "shift":
        if shift is None:
            return no("the state has no shift object; fix it by hand first")
        if verb == "blocks":
            if args or "file" not in opts:
                return no(usage)
            blocks, why = load_json_arg(opts["file"], "--file")
            why = why or blocks_problem(blocks, "--file")
            if why:
                return no(why)
            keep("shift.blocks*")
            begun = [str(b.get("time") or i) for i, b in enumerate(shift.get("blocks") or [], 1)
                     if isinstance(b, dict) and b.get("status") in ("done", "in-progress", "partial", "skipped")]
            if begun:
                return no(f"refused: block(s) {', '.join(begun)} of the shift {shift.get('id')} are done, skipped, partial "
                          "or in progress; a plan is replaced only before its work begins. Queue the new plan "
                          "(board.py queue add) or change the blocks by hand", 3)
            shift["blocks"] = [{**b, "status": "pending"} for b in blocks]
            return 0, f"the shift {shift.get('id')} has {len(blocks)} block(s), all pending"
        changes = [k for k in ("crew-max", "heavy-ok", "milestone") if k in opts] + sorted(flags & {"workflow-ok"})
        if args or not text("by") or not (changes or "when" in opts) or ("off" in flags and "workflow-ok" not in flags):
            return no(usage)
        if ("crew-max" in opts or "heavy-ok" in opts or "workflow-ok" in flags) and not text("words"):
            return no("refused: crew_max, heavy_ok and workflow_ok are the user's; --words \"the user's own words\" is "
                      "required with --crew-max, --heavy-ok and --workflow-ok")
        if "crew-max" in opts and not re.fullmatch(r"[0-9]{1,3}", text("crew-max")):
            return no(f"--crew-max takes a whole number; not {text('crew-max')!r}")
        if "heavy-ok" in opts and text("heavy-ok") not in ("yes", "no"):
            return no(f"--heavy-ok takes yes or no; not {text('heavy-ok')!r}")
        if "milestone" in opts and not text("milestone"):
            return no(usage)
        said = []
        if "when" in opts:
            shift["when"] = text("when")
        if "crew-max" in opts:
            shift["crew_max"] = int(text("crew-max"))
            said.append(f"crew_max {shift['crew_max']}")
        if "heavy-ok" in opts:
            shift["heavy_ok"] = text("heavy-ok") == "yes"
            said.append(f"heavy_ok {text('heavy-ok')}")
        if "workflow-ok" in flags:
            shift["workflow_ok"] = "off" not in flags
            said.append(f"workflow_ok {'no' if 'off' in flags else 'yes'}")
        if "milestone" in opts:
            shift["milestone"] = text("milestone")
            said.append(f"milestone {shift['milestone']}")
        if said:
            record = (f"{now:%Y-%m-%d %H:%M} {text('by')}: {', '.join(said)}"
                      + (f", on the user's words: \"{text('words')}\"" if text("words") else ""))
            shift["when"] = (str(shift["when"]).rstrip() + "; " if shift.get("when") else "") + record
        return 0, f"shift {shift.get('id')}: " + (", ".join(said) or "when set")

    if cmd == "queue":
        queue = state["queue"]
        if verb == "add":
            if args or "file" not in opts:
                return no(usage)
            q, why = load_json_arg(opts["file"], "--file")
            if why:
                return no(why)
            if not isinstance(q, dict):
                return no("--file must hold one shift: an object with id, title, crew_max and blocks")
            for k in ("id", "title"):
                if not isinstance(q.get(k), str) or not q[k].strip():
                    return no(f"the queued shift needs {k!r} (a text)")
            if number(q.get("crew_max")) is None or q["crew_max"] != int(q["crew_max"]) or q["crew_max"] < 0:
                return no("the queued shift needs 'crew_max' (a whole number): the headcount the user set for it")
            why = blocks_problem(q.get("blocks"), "blocks")
            if why:
                return no(why)
            found = []
            read_shape(q, STATE_SCHEMA["queue"].fields, "", found)
            if found:
                return no(f"the queued shift's {found[0][0]} {found[0][1]}")
            if q["id"] in shift_ids(state):
                return no(f"the shift id {q['id']} is already used (the shift and the queue: {', '.join(shift_ids(state))})")
            at = len(queue)
            if "at" in opts:
                at = index(opts["at"], [*queue, None], "place")
                if at is None:
                    return no(f"--at takes a place in the queue (1-{len(queue) + 1}; 1 is promoted next); not {opts['at']!r}")
            queue.insert(at, q)
            return 0, f"queued {q['id']} at place {at + 1} of {len(queue)} ({len(q['blocks'])} block(s), crew_max {q['crew_max']})"
        want = 2 if verb == "move" else 1
        at = next((i for i, q in enumerate(queue) if isinstance(q, dict) and q.get("id") == (args[0] if args else None)), None)
        if len(args) != want or (verb == "rm" and not text("note")):
            return no(usage)
        if at is None:
            return no(f"no queued shift {args[0]} (board.py queue list)")
        if verb == "rm":
            gone = queue.pop(at)
            add_note(f"Queued shift {gone.get('id')} removed: {gone.get('title', '')} ({text('note')})")
            return 0, f"{gone.get('id')} removed from the queue; {len(queue)} left"
        to = index(args[1], queue, "place")
        if to is None:
            return no(f"queue move takes a place in the queue (1-{len(queue)}; 1 is promoted next); not {args[1]!r}")
        queue.insert(to, queue.pop(at))
        return 0, f"{args[0]} is at place {to + 1} of {len(queue)}"

    # milestone sync, milestone set
    ms = listed("milestones")
    if verb == "sync":
        if args:
            return no(usage)
        if ms is None:
            return no("state.milestones is not a list; fix it by hand first")
        road_ms = road_plan()[0]
        if not road_ms:
            if "prune" in flags:
                return no(f"refused: {ROADMAP_REL} names no milestone the tools can read, so --prune would drop every "
                          "planned one; nothing changed")
            return 0, f"milestone sync: {ROADMAP_REL} names no milestone the tools can read; nothing added"
        # a planned milestone nothing has touched is the roadmap's to rewrite: its title and lane follow the row
        fresh_lines = refresh_milestones(state, road_ms)
        added = seed_milestones(state, road_ms)
        gone, kept = prune_milestones(state, road_ms) if "prune" in flags else ([], [])
        stray = [str(m.get("id")) for m in ms if isinstance(m, dict) and m.get("id") not in road_ms]
        parts = [f"added {', '.join(added)} from {ROADMAP_REL} (planned; " + "; ".join(
            f"{k} {road_ms[k]['title'][:50]}" + (f" [{road_ms[k]['lane']}]" if road_ms[k]["lane"] else "") for k in added) + ")"
                 if added else f"nothing to add; the state has all {len(road_ms)} milestone(s) {ROADMAP_REL} names"]
        if fresh_lines:
            parts.append("refreshed from the roadmap: " + "; ".join(fresh_lines))
        if gone:
            parts.append(f"removed {', '.join(gone)} (planned, untouched, no longer in {ROADMAP_REL})")
        if kept:
            parts.append(f"kept though {ROADMAP_REL} no longer names them: {', '.join(kept)}")
        if stray and "prune" not in flags:
            parts.append(f"{', '.join(stray)} not in {ROADMAP_REL}: board.py milestone sync --prune removes the planned, "
                         "untouched ones")
        return 0, "milestone sync: " + "; ".join(parts)
    status = text("status")
    if len(args) != 1 or status not in MILESTONE_STATUSES:
        return no(usage)
    if ms is None:
        return no("state.milestones is not a list; fix it by hand first")
    item = next((m for m in ms if isinstance(m, dict) and m.get("id") == args[0]), None)
    fresh = item is None
    seeded = []
    if fresh:
        road_ms = road_plan()[0]
        if args[0] in road_ms:
            # an id the roadmap names: the state gets every milestone the roadmap names, so the road graph's check
            # of the two lists stays whole; this one keeps the --title and --lane given with it
            seeded = seed_milestones(state, road_ms)
            item = next(m for m in ms if isinstance(m, dict) and m.get("id") == args[0])
            item.update({k: text(k) for k in ("title", "lane") if text(k)})
            fresh = False
    # --title and --lane write a new milestone only. An existing one keeps its title, and its lane is what it is
    # judged on: naming another lane (one that has passed, say) is refused unless the user's override records it
    lane_was = "" if fresh else milestone_lane(state, item)
    relane = not fresh and bool(text("lane")) and text("lane") != lane_was
    if "force" in flags and status != "done" and not relane:
        return no(usage)
    if relane:
        if "force" not in flags:
            return no(f"refused: {args[0]} is judged on {('the lane ' + lane_was) if lane_was else 'no lane yet'}, and "
                      f"--lane {text('lane')} would re-point it: --title and --lane are for a milestone the list does "
                      "not have yet. To change an existing milestone's lane, record the user's override: --lane "
                      f"{text('lane')} --force --words \"the user's own words\"", 3)
        if not text("words"):
            return no("refused: --force records the user's override, so it needs --words \"the user's own words\"")
    if fresh:
        if not text("title"):
            return no(f"no milestone {args[0]} in state.milestones ({', '.join(str(m.get('id')) for m in ms if isinstance(m, dict)) or 'none yet'}); "
                      "the founder writes the list. To add it here, give --title (and --lane when it has one)")
        item = {"id": args[0], "title": text("title"), "status": "planned", "lane": text("lane"), "note": ""}
    else:
        item = dict(item)
        if relane:
            item["lane"] = text("lane")
    said = f"{args[0]} is {status}"
    if not fresh and text("title") and text("title") != str(item.get("title", "")):
        said += " (--title is for a new milestone: its title is unchanged)"
    # the user's override of the lane: written now, or kept from an earlier one while the lane is still that one,
    # also through a later PASS (it is why that lane judges the milestone)
    old = item.get("forced") if isinstance(item.get("forced"), dict) else {}
    moved = ({"at": stamp, "words": text("words"), "lane": text("lane"), "lane_was": lane_was} if relane else
             {k: old[k] for k in ("at", "words", "lane", "lane_was") if k in old}
             if "lane_was" in old and old.get("lane") == item.get("lane") else None)
    if status == "done":
        lane = milestone_lane(state, item)
        rec = read_lanes(state).get(lane) if lane else None
        verdict = (rec or {}).get("verdict")
        if lane and not item.get("lane"):
            item["lane"] = lane  # the lane it is judged on, so the check reads the same one
        if verdict == "PASS":
            item.pop("forced", None)
            if moved:
                item["forced"] = {**moved, "verdict": "PASS"}
            said += f" ({lane} PASS, run {rec['run_id']})"
        else:
            have = (f"its lane {lane} has {verdict} as its latest counted verdict (run {rec['run_id']}), not PASS" if verdict else
                    f"its lane {lane} has no counted run in {GYM_REL}/series" if lane else
                    "it names no lane (no `lane` of its own, no checkpoint, no row in state.lanes)")
            if "force" not in flags:
                return no(f"refused: {args[0]} is not done: {have}. A milestone is done only when its gym lane says "
                          "PASS. Run the lane's counted run, or record the user's override: --force --words \"the user's "
                          "own words\"", 3)
            if not text("words"):
                return no("refused: --force records the user's override, so it needs --words \"the user's own words\"")
            item["forced"] = {"at": stamp, "words": text("words"), "lane": lane, "verdict": verdict or "no run",
                              **({"lane_was": moved["lane_was"]} if moved else {})}
            said += f", forced on the user's words ({have})"
    else:
        if text("words") and not relane:
            return no(usage)
        item.pop("forced", None)
        if moved:
            item["forced"] = moved
    if relane:
        said += f"; its lane is now {text('lane')}, not {lane_was or 'none'}, on the user's words"
    item["status"] = status
    if "note" in opts:
        item["note"] = text("note")
    if fresh:
        ms.append(item)
        said += " (added to state.milestones)"
    else:
        ms[next(i for i, m in enumerate(ms) if isinstance(m, dict) and m.get("id") == args[0])] = item
    if seeded:
        others = [k for k in seeded if k != args[0]]
        said += (f" (added from {ROADMAP_REL}, with its title" + (f"; {', '.join(others)} added too, planned: the state "
                 "now has every milestone the roadmap names" if others else "") + ")")
    return 0, said


@damage_refused
def edit_state(argv, at=None, write=True, state=None, applied=None, gate=True):
    """The manager's routine state edits, so a round needs no scratch script. Each one sets `updated` to now and
    keeps the file's format; the caller rebuilds (main does). Only the manager runs these. The usage lines below and
    in EDIT_FORMS (the edits of every block, done by edit_more) give each form. New notes, decisions and
    research-and-review entries go to the top of their list, new failures to the end. `decide ask` from a manager
    (MGR-n) needs --from-inbox Q<n> the G.M. escalated, or --exception hook|key|usage with --from-inbox naming its
    copy (office.ask_refusal), while a G.M. is at the desk; with nobody there (gm_desk) it needs no inbox entry.
    Each command takes only its own options; any other is refused and nothing is written. A bare `--` ends the
    options, so a text may start with `--`: note --by MGR-1 -- "--force was wrong".
    Exit 0 written (or checked), 2 a command that cannot be read or names something unknown, 3 a rule's refusal.
    `at` replays a held edit at the time it was made; write=False checks the command and writes nothing. `state`
    is the state to edit when the caller has read it already (with write=False it is changed in memory only: how a
    held edit is checked against the edits held before it); `applied` is the id of the held edit being replayed,
    written into the state's `_applied` in the same write, so a replay cut short never applies it twice. `gate=False`
    (held_state's simulation of an edit already held) skips the checks made when it was held, as the replay does.
    """
    cmd, args = argv[0], argv[1:]
    usage_line = {"decide": 'usage: board.py decide ask --by <badge id> --question "text" [--options "a | b"] '
                            '[--recommend "text"] [--needed-before M12] [--brief <path>] [--id <id>] [--from-inbox Q<n>] '
                            '[--exception hook|key|usage] [--asked-by <badge id>] | decide answer D<n> --words '
                            '"the user\'s own words" [--said-in <session>] | decide withdraw D<n> --note "text" | decide withdraw D<n> '
                            '--words "the user\'s own words" [--note "text"] (an answer the user takes back) | decide adopt D<n> '
                            '[--by <badge id>] [--needed-before M3] | decide adopt D<n> --refresh | decide list [--open]',
                  "note": 'usage: board.py note --by <badge id> [--] "text"',
                  "usage": "usage: board.py usage <weekly percent 0-100> [--stop <percent 0-100>] "
                           "[--reset <ISO time of the weekly reset>] [--badge <badge id> --when before|after]",
                  "block": 'usage: board.py block <n> <status> [--note "text"]; statuses: ' + ", ".join(BLOCK_STATUSES),
                  "fail": 'usage: board.py fail --what "text" [--lane L] [--run-id R] [--verdict V] [--plan P] [--owner O] '
                          "[--status " + "|".join(FAIL_STATUSES) + "] [--from R12,R13]\n"
                          "       board.py fail set F<nnn> [--status " + "|".join(FAIL_STATUSES) + '] [--note "text"] '
                          '[--commit <sha>] [--plan P] [--owner O]   (change one that is filed: close it, plan it, reopen it)',
                  "rr": 'usage: board.py rr --kind review|research --by "<badge> <name>" --topic "text" [--report <path>] '
                        '[--commit <sha>] [--finding "a | b"] [--action "a | b"] [--slot <slot id>] [--date YYYY-MM-DD]'
                  }.get(cmd) or usage_of(cmd)
    asked = args[:args.index("--")] if "--" in args else args
    if "--help" in asked or "-h" in asked:  # the command's own usage, and nothing done
        print(usage_line)
        return 0
    got = read_argv(argv, usage_line)
    if got.wrong:
        return refuse(got.wrong)
    opts, pos, flags = got.opts, got.pos, got.flags
    if state is None:
        state, _ = read_state(required=True, fill=False)
    known_bad = damage_marks(state)  # what is wrong with the file already: kept as it is, and never the edit's fault
    now = at or dt.datetime.now().astimezone()
    if cmd == "decide":
        decs = state.setdefault("decisions", [])
        if not isinstance(decs, list):
            return refuse("state.decisions is not a list; fix it by hand first")
        verb = pos[0] if pos else ""
        took = {"ask": ("by", "question", "options", "recommend", "needed-before", "brief", "id", "from-inbox", "exception",
                        "asked-by"),
                "answer": ("words", "said-in"),
                "withdraw": ("note", "words"), "adopt": ("by", "needed-before")}.get(verb)
        if took is None or any(k not in took for k in opts) or (flags and (verb != "adopt" or opts)):
            return refuse(usage_line)
        known = [x.get("id") for x in decs if isinstance(x, dict)]
        if verb == "adopt":
            # a decision the roadmap's table already names gets its register entry under the same id
            if len(pos) != 2:
                return refuse(usage_line)
            road = road_plan()[1]
            have = next((x for x in decs if isinstance(x, dict) and x.get("id") == pos[1]), None)
            if "refresh" in flags:
                # the roadmap was rewritten after the entry was adopted: read the row again, unless a person has
                # asked or answered it through the register since
                if have is None:
                    return refuse(f"no decision {pos[1]} in state.decisions to refresh; adopt it first: board.py "
                                  f"decide adopt {pos[1]}")
                if have.get("from") != "roadmap" or have.get("by") != "roadmap" or have.get("settled"):
                    return refuse(f"refused: {pos[1]} was asked, adopted by a badge or settled through the register; "
                                  "--refresh reads again only an entry adopted from the roadmap by `roadmap` itself "
                                  "(init's, or adopt with no --by) that nobody has answered or withdrawn here")
                if pos[1] not in road:
                    return refuse(f"refused: {ROADMAP_REL}'s decisions table no longer names {pos[1]}; withdraw it: "
                                  f"board.py decide withdraw {pos[1]} --note \"text\"")
                fresh = adopted_decision(pos[1], road[pos[1]], now)
                have.clear()
                have.update(fresh)
                said = f"{pos[1]} read again from {ROADMAP_REL} ({fresh['status']}): {fresh['question'][:80]}"
            else:
                if have is not None:
                    return refuse(f"refused: the register already has {pos[1]} (board.py decide list); to read it "
                                  f"again from {ROADMAP_REL}: board.py decide adopt {pos[1]} --refresh")
                if pos[1] not in road:
                    return refuse(f"refused: {ROADMAP_REL}'s decisions table names no {pos[1]} "
                                  f"({', '.join(road) or 'it names none'}); a new question is filed with board.py "
                                  "decide ask")
                entry = adopted_decision(pos[1], road[pos[1]], now, str(opts.get("by") or "").strip(),
                                         str(opts.get("needed-before") or "").strip())
                decs.insert(0, entry)
                said = (f"{pos[1]} adopted from {ROADMAP_REL} ({entry['status']}"
                        + ("; it waits on the user" if entry["status"] == "open" else "") + f"): {entry['question'][:80]}")
        elif verb == "ask":
            if len(pos) != 1 or not str(opts.get("by") or "").strip() or not str(opts.get("question") or "").strip():
                return refuse(usage_line)
            # a manager's question goes to the G.M. first (.foundry/rules.md); a held edit was checked when it was held,
            # so neither its replay (applied) nor the held-state simulation of it (gate=False) checks it again
            qid, exc = str(opts.get("from-inbox") or "").strip(), opts.get("exception")
            (qs, desk), free = read_inbox(), ""
            qid = qid or same_in_inbox(opts["question"], qs, decs)  # one already in the inbox is linked, not left waiting
            if applied is None and gate:
                named = office.inbox_named({"decisions": decs}, every=True)
                twin = same_decision(opts["question"], decs, qs)
                if twin and qid not in named:
                    return refuse(f"refused: {twin} already asks the user this and is still open (board.py decide list "
                                  f"--open); one question is one entry. Answer it there: board.py decide answer {twin}"
                                  + (f"; then the G.M. closes {qid} (gm.py inbox close {qid})" if qid else ""), 3)
                why = office.ask_refusal(opts["by"].strip(), qid, exc and exc.strip(), qs, desk, named=named)
                if why and not desk and "from-inbox" not in opts and (exc is None or exc.strip() in office.ASK_EXCEPTIONS):
                    why, free = "", gm_desk()[1]  # nobody at the desk: the question goes straight to the user
                if why:
                    return refuse(why, 3)
            # the next id after the highest in the register or in the roadmap's decisions table: the road graph
            # and a blocker's --needs name a decision by this id, so one id never means two questions
            road = road_plan()[1]
            replayed, moved = applied is not None or not gate, ""
            if "id" in opts:
                did = str(opts["id"]).strip()
                if not dec_id_ok(did):
                    return refuse(f"--id {did}: not a decision id by the profile's roadmap.decision_id ({DEC_PAT})")
                there = decision_at(state, did)
                if replayed and there is None and did in road and same_words(road[did]["what"], opts["question"]):
                    pass  # its row was added while the ask was held, as the ask's own output said to
                elif (replayed and there is not None and there.get("from") != "roadmap"
                      and not same_words(there.get("question"), opts["question"])):
                    # another question took the number while this one was held: it gets the next one, and an edit held
                    # for it finds it by its words (replay_decision)
                    moved, did = did, next_decision_id(known + list(road) + held_asks())
                    if did is None:
                        return refuse(f"{moved} is another question in the register now, and the next id cannot be picked")
                elif did in known or did in road:
                    return refuse(f"refused: {did} is already "
                                  + ("in the register (board.py decide list)" if did in known
                                     else f"a decision of {ROADMAP_REL}: board.py decide adopt {did}"))
            else:
                did = next_decision_id(known + list(road) + (held_asks() if replayed else []))
                if did is None:
                    return refuse(f"refused: decide ask cannot pick the next id: the profile's roadmap.decision_id "
                                  f"({DEC_PAT}) is not a prefix and a number. Name it: --id <id>")
            decs.insert(0, {"id": did, "asked": now.isoformat(timespec="minutes"), "by": opts["by"].strip(),
                            "question": opts["question"].strip(),
                            "options": bars(opts.get("options")),
                            "recommend": str(opts.get("recommend") or "").strip(),
                            "needed_before": str(opts.get("needed-before") or "").strip(), "status": "open",
                            "answer": "", "answered": "", "brief": str(opts.get("brief") or "").strip(),
                            # whose question it is, beside who files it: the G.M. files a manager's
                            "asked_by": (str(opts.get("asked-by") or "").strip() or str(qs.get(qid, {}).get("from") or "").strip()
                                         or opts["by"].strip()),
                            **({"inbox": qid} if qid else {}), **({"exception": exc.strip()} if exc else {})})
            said = (f"{did} filed (open; it waits on the user)" + (f"; no inbox entry needed: {free}" if free else "")
                    + (f"; it was held as {moved}, which is another question now" if moved else ""))
            # as the check asks for it: a refusal, a key or the usage stop that is needed before nothing needs no row
            if (did not in road and roadmap_text() is not None and not road_is_starter()
                    and not (exc and not str(opts.get("needed-before") or "").strip())):
                said += (f". Next: {did} gets its row in {ROADMAP_REL}'s decisions table (the founder's edit; a manager names {did} "
                         f"in its proposal), then flow.py graph node add {did} and graph link {did} <what it gates>. Until then the "
                         "flow shows what it gates as ready")
        else:
            d = next((x for x in decs if isinstance(x, dict) and x.get("id") == (pos[1] if len(pos) == 2 else None)), None)
            if len(pos) != 2 or not (dec_id_ok(pos[1]) or pos[1] in known):
                return refuse(usage_line)
            if d is None:
                return refuse(f"no decision {pos[1]} in state.decisions (board.py decide list)")
            # an entry adopted from the roadmap whose row is gone (the roadmap was rewritten) is withdrawn whatever
            # its status: nothing else can take the starter's or an old roadmap's answer out of the register
            orphan = (verb == "withdraw" and d.get("from") == "roadmap" and d.get("status") != "withdrawn"
                      and pos[1] not in road_plan()[1])
            back = str(opts.get("words") or "").strip() if verb == "withdraw" and d.get("status") == "answered" else ""
            if verb == "withdraw" and "words" in opts and not back:
                return refuse(f"refused: --words marks an answer the user takes back, in the user's own words; {pos[1]} is "
                              f"{d.get('status', 'open')}" + (", and the words given are empty" if d.get("status") == "answered" else
                                                              ": withdraw an open one with --note \"why\""))
            if verb == "withdraw" and d.get("status") == "answered" and not back and not orphan:
                return refuse(f"{pos[1]} is already answered. When the user takes the answer back: board.py decide withdraw "
                              f"{pos[1]} --words \"the user's own words\" (the entry keeps the old answer beside them), then ask "
                              "the question again as a new decision")
            if d.get("status", "open") != "open" and not orphan and not back:
                return refuse(f"{pos[1]} is already {d.get('status')}; only an open decision is answered or withdrawn "
                              "(ask a new one if the question came back)")
            if verb == "answer":
                words = str(opts.get("words") or "").strip()
                if not words:
                    return refuse(f"refused: decide answer needs the user's own words (--words \"...\"); an empty "
                                  f"answer is not an answer, and {pos[1]} stays open")
                d.update(status="answered", answer=words, answered=now.isoformat(timespec="minutes"))
                if str(opts.get("said-in") or "").strip():  # the session the user typed the words in
                    d["relayed_from"] = str(opts["said-in"]).strip()
                said = f"{pos[1]} answered"
            elif back:
                why = str(opts.get("note") or "").strip()
                d.update(status="withdrawn", taken_back=back, withdrawn=now.isoformat(timespec="minutes"),
                         **({"note": why} if why else {}))
                said = (f"{pos[1]} taken back on the user's words; the entry keeps the old answer beside them. What the user wants "
                        "now is a new decision (decide ask), and the founder brings the roadmap's row and the graph's link into line")
            else:
                why = str(opts.get("note") or "").strip()
                if not why:
                    return refuse(f"refused: decide withdraw needs --note saying why {pos[1]} no longer needs an "
                                  "answer")
                d.update(status="withdrawn", note=why, withdrawn=now.isoformat(timespec="minutes"))
                said = f"{pos[1]} withdrawn" + (f" (adopted from {ROADMAP_REL}, which no longer names it)" if orphan else "")
            if d.get("from") == "roadmap":
                d["settled"] = "register"  # a person settled it here: `adopt --refresh` leaves it alone from now on
    elif cmd == "note":
        if len(pos) != 1 or not opts.get("by"):
            return refuse(usage_line)
        state.setdefault("notes", []).insert(0, {"at": now.isoformat(timespec="minutes"), "by": opts["by"], "text": pos[0]})
        said = f"note by {opts['by']} added"
    elif cmd == "usage":
        try:
            if len(pos) != 1:
                raise ValueError("one percent")
            pct = float(pos[0])
            stop = float(opts["stop"]) if "stop" in opts else None
            reset = parse_updated(opts["reset"]) if "reset" in opts else None
            # inf, nan and out-of-range percents are typos; nan would also write invalid JSON
            if not all(math.isfinite(v) and 0 <= v <= 100 for v in (pct, stop if stop is not None else 0)):
                raise ValueError("a percent is 0 to 100")
            if len({"badge", "when"} & set(opts)) == 1 or opts.get("when", "before") not in ("before", "after"):
                raise ValueError("a run's reading names the badge and which of the two it is")
        except ValueError:
            return refuse(usage_line)
        run = {k: opts[k].strip() for k in ("badge", "when") if k in opts}
        look = run and gate and applied is None  # when it is made or held; a replay was looked at when it was held
        ids = badge_ids() if look else ()
        if ids is None:
            return refuse(f"--badge {run['badge']!r} cannot be checked: the crew office's roster cannot be read ({OFFICE} roster "
                          "says why); nothing was recorded")
        if look and run["badge"] not in ids:
            return refuse(f"--badge {run['badge']!r} is on no roster line ({OFFICE} roster): a run's reading names its badge")
        found = damage_at(state, "usage", "usage.reset", "usage.points")
        if found:
            raise BadInput(f"{damage_text(found)}; fix it by hand first")
        u = state.setdefault("usage", {"stop": USAGE_STOP, "points": []})
        if reset is not None:
            old = parse_or_none(u.get("reset"))
            # compare instants, not spellings: only a later reset starts a new week (and a new line of points)
            if old is not None and reset < old:
                return refuse(f"--reset {opts['reset']} is earlier than the recorded reset {u['reset']}; a new week's "
                              "reset is later. " + usage_line)
            if old is None or reset > old:
                u["reset"], u["points"] = opts["reset"], []  # a new week starts a new line
        if stop is not None:
            u["stop"] = int(stop) if stop == int(stop) else stop
        u.setdefault("points", []).append({"at": now.isoformat(timespec="minutes"), "weekly": int(pct) if pct == int(pct) else pct, **run})
        said = f"usage {pct:g}% recorded ({len(u['points'])} point(s) this week)"
        if run:
            cost = next((r for r in usage_runs(u) if r["badge"] == run["badge"]), None)
            said += (f"; {run['badge']}: {cost['text']}" if cost else
                     f"; the reading {run['when']} {run['badge']}'s run" + (
                         ", and this week has none from before it, so there is no difference to print" if run["when"] == "after" else ""))
    elif cmd in ("fail", "rr"):
        if pos and not (cmd == "fail" and pos[0] == "set"):
            return refuse(usage_line)
        if cmd == "fail" and pos[:1] == ["set"]:
            # one that is filed: its status, plan or owner, with a dated note of why. Before this there was no
            # command for it, and each manager closed failures with a script of its own.
            fs = state.get("failures") if isinstance(state.get("failures"), list) else []
            f = next((x for x in fs if isinstance(x, dict) and x.get("id") == (pos[1] if len(pos) == 2 else None)), None)
            took = {k: opts[k] for k in ("status", "note", "commit", "plan", "owner") if k in opts}
            if len(pos) != 2 or len(took) != len(opts) or not took:
                print(usage_line)
                return 2
            if f is None:
                print(f"{pos[1]} is not a filed failure (the ids are F001, F002, ...; `board.py brief` lists the open ones)")
                return 2
            st = took.get("status")
            if st is not None and st not in FAIL_STATUSES:
                print(f"--status is one of {', '.join(FAIL_STATUSES)}")
                return 2
            if st in ("fixed", "dropped") and not (took.get("note") or took.get("commit")):
                print(f"closing {f['id']} as {st} takes --note \"why\" (or --commit <sha> for the fix): the next manager "
                      "reads why it was closed")
                return 3
            if took.get("commit") and not re.fullmatch(r"[0-9a-f]{7,40}", took["commit"]):
                print("--commit takes a sha (7 to 40 hex digits), as the commit's own output prints it")
                return 2
            was = f.get("status", "open")
            for k in ("plan", "owner"):
                if k in took:
                    f[k] = took[k]
            if st is not None:
                f["status"] = st
                if st in ("fixed", "dropped"):
                    f["closed"] = f"{now:%Y-%m-%d}"
                else:
                    f.pop("closed", None)
            if took.get("commit"):
                f["commit"] = took["commit"]
            if took.get("note"):
                f["note"] = (f["note"] + "; " if f.get("note") else "") + f"{now:%m-%d} {took['note']}"
            said = (f"{f['id']} is {f.get('status', 'open')}" + (f" (was {was})" if f.get("status", "open") != was else "")
                    + (f", fix {took['commit']}" if took.get("commit") else ""))
        elif cmd == "fail":
            st = opts.get("status") or ("planned" if opts.get("plan") and opts.get("owner") else "open")
            if pos or not opts.get("what") or st not in FAIL_STATUSES or opts.get("note") or opts.get("commit"):
                print(usage_line)
                return 2
            if len(opts["what"].strip()) < 10:
                # a placeholder filed as a failure takes a number for good and reads as a real one on the map
                print(f"--what {opts['what']!r} is too short to be a failure (under 10 characters): say what happened, in "
                      "a sentence. Nothing was filed")
                return 3
            froms = [x for x in re.split(r"[,\s]+", opts.get("from", "")) if x]
            if any(not re.fullmatch(r"R\d+", x) for x in froms):
                return refuse("--from takes report ids R<seq>, comma-separated; " + usage_line)
            fs = state.setdefault("failures", [])
            fid = next_numbered(fs, "F")
            fs.append({"id": fid, "at": f"{now:%Y-%m-%d}", "lane": opts.get("lane") or None,
                          "run_id": opts.get("run-id") or None, "verdict": opts.get("verdict") or None,
                          "what": opts["what"], "plan": opts.get("plan", ""), "owner": opts.get("owner", ""), "status": st,
                          **({"from": froms[0] if len(froms) == 1 else froms} if froms else {}),
                          "shift": state.get("shift", {}).get("id")})
            said = f"{fid} filed ({st})"
        else:
            if opts.get("kind") not in ("review", "research") or not opts.get("by") or not opts.get("topic"):
                return refuse(usage_line)
            slot_id, s0, _ = office.slot_at((state.get("rota") or {}).get("slots"), now.timestamp())
            rs = state.setdefault("research_review", [])
            rid = next_numbered(rs, "RR")
            rs.insert(0, {"id": rid, "date": opts.get("date") or f"{local_dt(s0):%Y-%m-%d}", "slot": opts.get("slot") or slot_id,
                          "kind": opts["kind"], "by": opts["by"], "topic": opts["topic"],
                          "findings": bars(opts.get("finding")), "actions": bars(opts.get("action")),
                          "report": opts.get("report", ""), "commit": opts.get("commit", "")})
            said = f"{rid} filed ({opts['kind']}, {rs[0]['slot']} {rs[0]['date']})"
    elif any(c == cmd for c, _ in EDIT_FORMS):
        rc, said = edit_more(cmd, opts, flags, pos, state, now)
        if rc:
            return rc
    else:
        blocks = state.get("shift", {}).get("blocks", [])
        if (len(pos) != 2 or not re.fullmatch(r"[0-9]+", pos[0]) or not 1 <= int(pos[0]) <= len(blocks)
                or pos[1] not in BLOCK_STATUSES):
            return refuse(usage_line.replace("<n>", f"<1-{len(blocks)}>"))
        b = blocks[int(pos[0]) - 1]
        b["status"] = pos[1]
        if opts.get("note"):
            b["note"] = (b["note"] + "; " if b.get("note") else "") + f"{now:%H:%M %m-%d} {opts['note']}"
        said = f"block {pos[0]} ({b.get('time', '')}) is {pos[1]}"
    check_shape(state, known_bad)  # also for an edit that is only held: one the write would refuse is refused now
    if not write:
        print(said + " (checked, not written)")
        return 0
    was = parse_or_none(state.get("updated"))
    if at is None or was is None or was < now:
        state["updated"] = now.isoformat(timespec="seconds")
    if applied:
        state["_applied"] = str(applied)  # the last held edit replayed into this state (apply_pending reads it)
    write_state(state)
    print(said)
    return 0


def read_inbox():
    """(the G.M.'s inbox folded, whether a G.M. is at the desk), from the crew office; the selftest swaps it."""
    return office.inbox(office.office_dir()), gm_desk()[0]


def gm_desk(crew=None):
    """(whether a G.M. is at the desk, the reason in words), by gm.py's own reading: one whose badge is on the clock but
    has gone STALE by the profile's limit is not. With no gm.py, or an office that cannot be read, the desk is empty:
    a question that reaches the user once too often costs less than one that waits on nobody."""
    try:
        import gm
        return gm.desk_facts(office.crew(office.office_dir()) if crew is None else crew)
    except Exception as e:
        return False, f"the G.M.'s desk could not be read ({type(e).__name__})"


def same_words(a, b):
    return " ".join(str(a or "").split()).casefold() == " ".join(str(b or "").split()).casefold()


def same_in_inbox(question, qs, decs):
    """The inbox question (Q<n>) still waiting that asks this in the same words and that no decision names, or ""."""
    named = office.inbox_named({"decisions": decs}, every=True)
    return next((k for k, q in qs.items() if q.get("status") in ("open", "escalated") and k not in named
                 and same_words(q.get("question"), question)), "")


def same_decision(question, decs, qs):
    """The id of an open decision that asks this in the same words, its own or those of the inbox question it names, or
    None: one that came from another inbox question too, because the user would read the same line twice."""
    asks = lambda d: [d.get("question"), (qs.get(d["inbox"]) or {}).get("question") if isinstance(d.get("inbox"), str) else None]
    return next((d.get("id") for d in decs if isinstance(d, dict) and d.get("status", "open") == "open"
                 and any(q and same_words(q, question) for q in asks(d))), None)


if __name__ == "__main__":  # a part of board.py, not a command: it says so, and what it is
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not fp.handle_version("board_edits.py", sys.argv[1:], __doc__):
        print("board_edits.py is a part of board.py and has no commands of its own; see `board.py --help`", file=sys.stderr)
        sys.exit(2)
