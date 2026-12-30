#!/usr/bin/env python3
"""One reading of an edit's command line, for the edit and for the held edit: `python tests/board_argv_test.py`.

A held edit that names an item by its number (`blocker rm 2`, `checkpoint add --block 3`) keeps which argument that
number was, and the replay writes the item's new number there. The edit and the hold used to read the line with a loop
each; a difference between the two would send a held edit to another item. Here every form an edit command has is given
with its options after, before and between the words, one of them twice, and behind a bare `--`. Each way is made
directly and held, and both must change the same thing. A form that has no line in FORMS fails the test.

The project is a scratch one in a temp folder; nothing outside it is read or written.
"""
import contextlib
import copy
import datetime as dt
import io
import json
import os
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
if "--tools" in sys.argv:
    TOOLS = Path(sys.argv[sys.argv.index("--tools") + 1]).resolve()
FAILS, OK = [], 0
SHA = "abc1234"
WORDS = "the user's own words"


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1200:]}" if got is not None else ""))


def shift(sid, *blocks):
    return {"id": sid, "title": f"shift {sid}", "crew_max": 2, "blocks": [{"title": b, "status": "pending"} for b in blocks]}


# (command, the words that belong to no option, its options, its flags) -> what the number in it names, for a line
# that names an item by a number: (kind, the number, the item's text)
FORMS = [
    ("note", ["a note"], {"by": "MGR-1"}, [], None),
    ("usage", ["12"], {"stop": "70", "reset": "2030-01-07T01:00-06:00"}, [], None),
    ("block", ["3", "done"], {"note": "why"}, [], ("block", "3", "third block")),
    ("fail", [], {"what": "a failure of some length", "lane": "G1", "plan": "p", "owner": "o", "from": "R1,R2"}, [], None),
    ("fail", ["set", "F001"], {"status": "fixed", "note": "done"}, [], None),
    ("rr", [], {"kind": "review", "by": "TMP-1 x", "topic": "t", "finding": "a | b", "action": "c"}, [], None),
    ("decide", ["ask"], {"by": "FDR-1", "question": "Which?", "options": "a | b", "asked-by": "MGR-3"}, [], None),
    ("decide", ["answer", "D1"], {"words": WORDS, "said-in": "local_1"}, [], ("decision", "D1", "q")),
    ("decide", ["withdraw", "D1"], {"note": "no longer"}, [], ("decision", "D1", "q")),
    ("log", ["add"], {"by": "MGR-1", "title": "t", "done": "a | b", "verdicts": "G1 PASS", "commits": SHA}, [], None),
    ("now", [], {"headline": "h", "position": "p", "tree": SHA}, [], None),
    ("rota", ["set"], {"date": "2030-01-02", "slot": "day", "shift": "Q1", "note": "n"}, [], None),
    ("rota", ["slots"], {"rr-min": "60"}, [], None),
    ("checkpoint", ["add"], {"lane": "G2", "milestone": "M1", "block": "2", "note": "n"}, [], ("block", "2", "second block")),
    ("checkpoint", ["set", "G1"], {"builder": "EMP-3", "grader": "EMP-4"}, [], None),
    ("blocker", ["add"], {"what": "w", "owner": "the user", "needs": "D1"}, [], ("decision", "D1", "q")),
    ("blocker", ["rm", "2"], {"note": "gone", "by": "MGR-1"}, [], ("blocker", "2", "second blocker")),
    ("checklist", ["add", "a line"], {}, [], None),
    ("checklist", ["done", "2"], {}, [], ("checklist", "2", "second line")),
    ("checklist", ["rm", "3"], {}, [], ("checklist", "3", "third line")),
    ("checklist", ["reset"], {}, [], None),
    ("shift", ["set"], {"crew-max": "3", "by": "MGR-1", "words": WORDS}, ["workflow-ok"], None),
    ("shift", ["blocks"], {"file": "BLOCKS"}, [], None),
    ("queue", ["add"], {"file": "SHIFT", "at": "2"}, [], ("queue-at", "2", "Q2")),
    ("queue", ["rm", "Q2"], {"note": "n", "by": "MGR-1"}, [], None),
    ("queue", ["move", "Q3", "1"], {}, [], ("queue", "1", "Q1")),
    ("rounds", ["open"], {"id": "R2", "lane": "G2", "cap": "5", "by": "MGR-1", "until-dry": "2"}, [], None),
    ("rounds", ["add", "R1"], {"value": "3", "commit": SHA, "by": "EMP-3"}, [], None),
    ("rounds", ["cap", "R1"], {"cap": "8", "words": WORDS}, [], None),
    ("rounds", ["close", "R1"], {"note": "why"}, [], None),
    ("milestone", ["set", "M1"], {"status": "done", "words": WORDS, "note": "n"}, ["force"], None),
    ("milestone", ["sync"], {}, ["prune"], None),
]
OLDER = {("note", None), ("usage", None), ("block", None), ("fail", None), ("fail", "set"), ("rr", None),
         ("decide", "ask"), ("decide", "answer"), ("decide", "withdraw")}


def ways(cmd, words, opts, flags):
    """The same edit written in every order the grammar allows: (what it is called, its argv)."""
    pairs = [["--" + k, v] for k, v in opts.items()] + [["--" + k] for k in flags]
    flat = [x for p in pairs for x in p]
    out = [("options after the words", [cmd, *words, *flat])]
    if flat:
        out.append(("options before the words", [cmd, *flat, *words]))
        out.append(("options in the other order", [cmd, *words, *(x for p in reversed(pairs) for x in p)]))
        if len(words) > 1:
            out.append(("options between the words", [cmd, words[0], *flat, *words[1:]]))
        if words and len(pairs) > 1:
            out.append(("words among the options", [cmd, *pairs[0], *words, *(x for p in pairs[1:] for x in p)]))
        if opts:  # the last one counts; the first here is a number, which the hold must not take for the item's
            k = next((k for k in ("block", "at") if k in opts), list(opts)[-1])
            out.append(("an option given twice", [cmd, f"--{k}", "1", *words, *flat]))
    if words:
        out.append(("the words behind a bare --", [cmd, *flat, "--", *words]))
        out.append(("the last word behind a bare --", [cmd, *words[:-1], *flat, "--", words[-1]]))
    return out


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-argv-", ignore_cleanup_errors=True) as td:
        base = Path(td).resolve()
        root = base / "proj"
        (root / ".foundry").mkdir(parents=True)
        (root / ".foundry" / "foundry.toml").write_text('project = "T"\n', encoding="utf-8")
        for k in [k for k in os.environ if k.startswith(("FOUNDRY_", "GIT_"))]:
            os.environ.pop(k)
        os.environ.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_PATHS_OFFICE=str(base / "office"),
                          FOUNDRY_SWEEP_GUARD="1", GIT_CEILING_DIRECTORIES=str(base))
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(TOOLS))
        import board
        board.git = lambda *a: ""
        (base / "office").mkdir()
        blocks, queued = base / "blocks.json", base / "shift.json"
        blocks.write_text(json.dumps(shift("x", "new one", "new two")["blocks"]), encoding="utf-8")
        queued.write_text(json.dumps(shift("Q9", "its block")), encoding="utf-8")
        (root / "docs").mkdir()
        (root / "docs" / "ROADMAP.md").write_text("| M1 | one | G1 | x |\n| M2 | two | | x |\n", encoding="utf-8")  # M9 is not in it
        files = {"BLOCKS": str(blocks), "SHIFT": str(queued)}

        state = {"updated": "2030-01-01T06:00:00+00:00", "now": {"headline": "h", "position": "p", "tree": ""},
                 "shift": shift("S1", "first block", "second block", "third block"),
                 "queue": [shift("Q1", "a"), shift("Q2", "b"), shift("Q3", "c")],
                 "blockers": [{"what": f"{x} blocker", "owner": "the user"} for x in ("first", "second", "third")] + [
                     {"what": "--odd blocker", "owner": "the user"}],
                 "checklist": [{"text": "first line", "done": "2030-01-01T05:00:00+00:00"}, "second line", "third line"],
                 "milestones": [{"id": "M1", "title": "one", "status": "planned", "lane": "G1", "note": ""},
                                {"id": "M9", "title": "gone", "status": "planned", "lane": "", "note": ""}], "lanes": {},
                 "checkpoints": [{"lane": "G1", "milestone": "M1"}], "log": [], "notes": [], "research_review": [],
                 "failures": [{"id": "F001", "what": "x", "status": "open"}],
                 "decisions": [{"id": "D1", "question": "q", "status": "open"}],
                 "rounds": [{"id": "R1", "lane": "G1", "cap": 5, "series": []}]}
        board.STATE.parent.mkdir(parents=True)
        board.write_state(state)
        when = dt.datetime.now().astimezone().replace(microsecond=0)

        def direct(argv):
            """(exit code, what it printed, the state after) of the edit made in memory."""
            st, buf = copy.deepcopy(state), io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = board.edit_state(list(argv), at=when, write=False, state=st)
            return rc, buf.getvalue(), st

        def held(argv):
            """(exit code, what it printed, the line held or None, the state once it is applied) of the edit held."""
            board.write_pending([])
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = board.hold_edit(list(argv), when)
            lines = board.read_pending()
            return rc, buf.getvalue(), lines[0] if lines else None, board.held_state(state, lines)

        verbs = set(board.EDIT_FORMS) | OLDER
        have = {(c, w[0]) if w and (c, w[0]) in verbs else (c, None) for c, w, *_ in FORMS}
        check("every form of every edit command has a line here", have == verbs and {c for c, _ in have} == set(board.EDITS),
              sorted(map(str, have ^ verbs)))

        for cmd, words, opts, flags, names in FORMS:
            opts = {k: files.get(v, v) for k, v in opts.items()}
            form = f"{cmd} {words[0] if words else ''}".strip()
            first = None
            for way, argv in ways(cmd, words, opts, flags):
                what = f"{form}, {way}"
                got = board.read_argv(argv)
                check(f"{what}: the values, the words and the flags are read", (got.opts, got.pos, got.flags, got.wrong)
                      == (opts, words, set(flags), ""), got)
                check(f"{what}: and each stands where it is said to", {k: argv[i] for k, i in got.opt_at.items()} == got.opts
                      and [argv[i] for i in got.pos_at] == got.pos, got)
                rc, said, st = direct(argv)
                check(f"{what}: the edit is taken and changes the state", rc == 0 and st != state, (rc, said))
                first = first or st
                check(f"{what}: it is the same edit as with the options last", st == first)
                hrc, hsaid, line, after = held(argv)
                check(f"{what}: held, then applied, it changes what the direct edit changes", hrc == 0 and after == st, (hrc, hsaid, line))
                ref = (line or {}).get("ref")
                if names is None:
                    check(f"{what}: held with no item named", line is not None and ref is None, line)
                    continue
                kind, number, text = names
                at = ref["arg"] if ref else 0
                check(f"{what}: the held edit points at the argument the edit reads its number from",
                      ref == {"kind": kind, "arg": at, "key": text} and argv[at] == number
                      and at in [*got.pos_at, *got.opt_at.values()], (argv, ref))
                # the list has moved on by the time of the replay: the number is written back at that argument alone
                moved = copy.deepcopy(state)
                if kind == "decision":  # its question is filed under another id by then, and its own names another
                    moved["decisions"] = [{"id": "D1", "question": "another", "status": "open"}, {**state["decisions"][0], "id": "D2"}]
                    out, why = board.replay_argv(line["argv"], ref, moved)
                    check(f"{what}: at the replay only that argument is written again, with the question's id then",
                          why is None and [(i, b) for i, (a, b) in enumerate(zip(line["argv"], out)) if a != b] == [(at, "D2")], (why, out))
                    continue
                where = moved["shift"]["blocks"] if kind == "block" else moved["queue" if kind == "queue-at" else
                                                                               {"blocker": "blockers"}.get(kind, kind)]
                where.insert(0, copy.deepcopy(where[-1]) | {"title": "new", "id": "Q0", "what": "new"}
                             if isinstance(where[-1], dict) else "a new line")
                out, why = board.replay_argv(line["argv"], ref, moved)
                changed = [i for i, (a, b) in enumerate(zip(line["argv"], out or [])) if a != b]
                check(f"{what}: at the replay only that argument is written again, with the item's number then",
                      why is None and changed == [at] and out[at] == str(int(number) + 1), (why, out))

            for k, v in opts.items():  # `--note=why` is not a form these commands have
                argv = [cmd, *words, *(x for o, w in opts.items() if o != k for x in ("--" + o, w)), f"--{k}={v}"]
                rc, said, st = direct(argv)
                hrc, hsaid, line, _ = held(argv)
                check(f"{form}: --{k}=value is refused by name (exit 2), made directly or held, and nothing is kept",
                      rc == hrc == 2 and f"{cmd} takes no option --{k}=" in said and said == hsaid and line is None
                      and st == state, (rc, said, hrc, hsaid))

        # an option with no value, and one that eats the option after it
        for argv, why in ((["blocker", "rm", "2", "--note"], "--note needs a value"),
                          (["blocker", "rm", "2", "--by", "--note", "gone"], "--by needs a value (a value may not start with --)"),
                          (["queue", "add", "--at", "--file", files["SHIFT"]], "--at needs a value (a value may not start with --)"),
                          (["checkpoint", "add", "--lane", "G2", "--milestone", "M1", "--block"], "--block needs a value")):
            rc, said, st = direct(argv)
            hrc, hsaid, line, _ = held(argv)
            check(f"{' '.join(argv[:3])} ... {argv[-1][-10:]}: refused the same way made directly or held", rc == hrc == 2
                  and said == hsaid == why + "\n" and line is None and st == state, (said, hsaid))

        # a text that begins with dashes: behind a bare `--`, or as the value of the commands that take one
        for argv, find in ((["note", "--by", "MGR-1", "--", "--force was wrong"], lambda s: s["notes"][0]["text"] == "--force was wrong"),
                           (["note", "--by", "MGR-1", "--", "--"], lambda s: s["notes"][0]["text"] == "--"),
                           (["block", "3", "done", "--note", "--force was used"],
                            lambda s: s["shift"]["blocks"][2]["note"].endswith("--force was used")),
                           (["block", "--note", "--", "3", "done"], lambda s: s["shift"]["blocks"][2]["note"].endswith(" --")),
                           (["checklist", "add", "--", "--block 2"], lambda s: s["checklist"][-1] == "--block 2"),
                           (["blocker", "rm", "--note", "n", "--", "--odd"], lambda s: len(s["blockers"]) == 3
                            and all(b["what"] != "--odd blocker" for b in s["blockers"]))):
            rc, said, st = direct(argv)
            hrc, hsaid, line, after = held(argv)
            check(f"{' '.join(argv)}: the text is taken as it is, made directly or held", rc == hrc == 0 and find(st)
                  and after == st, (rc, said, hrc, hsaid, line))
        rc, said, _ = direct(["note", "--by", "MGR-1", "--force was wrong"])
        check("... and with no bare -- before it, it is an option note does not have", rc == 2 and "note takes no option --force was wrong" in said, said)
        board.write_pending([])
    print(f"board_argv_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
