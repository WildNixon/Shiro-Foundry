#!/usr/bin/env python3
"""Two briefs of one title share their opening: `python tests/brief_order_test.py`.

A provider's prompt cache reuses a prefix only up to the first text that differs, so `office.py hire` prints what is
the same for every hire of a title first and the badge's own lines last. Here two builders, two graders and two temps
are hired for different jobs, and each pair is compared:

  - they are the same text up to the first badge-specific line, `Your badge:`;
  - that line is in the last third of the brief (the jobs here are short; a long one only follows it);
  - the standing part names no badge, and opens by saying that clocking in comes first and where the command is;
  - the badge line is printed once, in the clock-in command; the other commands say <your badge line>;
  - every fact of the badge is there, below that line; files, limits and known bugs are sorted;
  - `brief`, `amend` and `me` print the same brief.

Every command is its own process on a scratch project in a temp folder. Nothing is written outside it.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
FAILS, OK = [], 0
MARK = "Your badge: "
HEAD = "--- brief (paste into start_session's prompt or the Agent prompt) ---\n"


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


def same_opening(a, b):
    """The lines two texts share before the first that differs."""
    out = []
    for x, y in zip(a.splitlines(), b.splitlines()):
        if x != y:
            break
        out.append(x)
    return out


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-brief-") as td:
        base = Path(td).resolve()
        root, office_dir = base / "proj", base / "office"
        (root / ".foundry").mkdir(parents=True)
        for f in ("src", "tests", "docs"):
            (root / f).mkdir()
        profile = root / ".foundry" / "foundry.toml"
        plain = 'project = "Testbed"\n'
        full = plain + '[resource]\nname = "the bench"\nseats = ["a"]\n[models]\nbuilder = "model-b"\n'
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        env.update(FOUNDRY_ROOT=str(root), FOUNDRY_MAIN=str(root), FOUNDRY_PATHS_OFFICE=str(office_dir),
                   FOUNDRY_PATHS_STATE=str(base / "state.json"), PYTHONDONTWRITEBYTECODE="1",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        (base / "state.json").write_text(json.dumps({
            "shift": {"id": "s1", "crew_max": 20, "blocks": []},
            "tooling_known": ["zeta: a later bug", "alpha: a first bug"]}), encoding="utf-8")

        def office(*args):
            r = subprocess.run([sys.executable, str(TOOLS / "office.py"), *args], cwd=str(root), env=env, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=300)
            return r.returncode, (r.stdout or "") + (r.stderr or "")

        def line_of(out):
            return next((x[len("badge: "):] for x in out.splitlines() if x.startswith("badge: ")), "")

        def hire(name, title, kind, *more):
            rc, out = office("hire", "--by", mgr, "--name", name, "--title", title, "--kind", kind, "--job", f"the job of {name}",
                             *more)
            check(f"{name} is hired", rc == 0 and HEAD in out, out)
            return line_of(out), out.split(HEAD, 1)[-1]

        for text, where in ((plain, "no shared resource"), (full, "a shared resource and a model")):
            profile.write_text(text, encoding="utf-8")
            if text is plain:
                office("found", "--name", "f")
                rc, out = office("appoint", "--name", "m", "--session", "local_m")
                mgr = line_of(out)
                rc, out = office("clock-in", "--badge", mgr)
                check("the manager clocks in", rc == 0, out)
            rq = ["--rq"] if text is full else []
            n = "2" if text is full else "1"
            pairs = {
                "builder": (hire("one" + n, "builder", "session", "--eta", "1h", "--files", "tests/, src/a.py (new, small), docs/x.md",
                                 "--done-when", "it runs", "--limit", "tests=5,src=9", *rq),
                            hire("two" + n, "builder", "session", "--eta", "3h", "--files", "src/", "--lane", "G1", *rq)),
                "grader": (hire("gr1" + n, "grader", "session", "--eta", "1h", "--lane", "G" + n + "1"),
                           hire("gr2" + n, "grader", "session", "--eta", "2h", "--lane", "G" + n + "2")),
                "scout": (hire("sc1" + n, "scout", "temp", "--eta", "20m"), hire("sc2" + n, "scout", "temp", "--eta", "30m")),
            }
            for title, ((line_a, a), (line_b, b)) in pairs.items():
                what = f"two {title} briefs, {where}"
                shared = same_opening(a, b)
                after = a.splitlines()[len(shared)] if len(shared) < len(a.splitlines()) else ""
                check(f"{what}: identical up to the badge's own first line", after.startswith(MARK), (len(shared), after))
                at, size = a.find(MARK), len(a)
                check(f"{what}: that line is in the last third", at > size * 2 / 3, (at, size))
                opening = a[:max(at, 0)]
                ids = re.findall(r"\b(?:EMP|TMP|MGR)-\d+\b", opening)
                check(f"{what}: the standing part names no badge", at > 0 and not ids, ids)
                first = a.splitlines()[0]
                check(f"{what}: the first line says to clock in before any other work, and where the command is",
                      "Clocking in comes before any other work" in first and "`Your badge:`" in first
                      and "foundry-employee" in first, first)
                for text_, line in ((a, line_a), (b, line_b)):
                    check(f"{what}: the badge line is printed once, in the clock-in command",
                          line and text_.count("SIG:") == 1 and f'clock-in --badge "{line}"' in text_, text_)
                    cmds = re.findall(r'(progress|fail|clock-out|me|add|handin) --badge "([^"]*)"', text_)
                    check(f"{what}: every standing command says <your badge line>",
                          {c for c, _ in cmds} == {"progress", "fail", "clock-out", "me", "add", "handin"}
                          and {v for _, v in cmds} == {"<your badge line>"}, cmds)
                check(f"{what}: the clock-in command follows the badge's line, and the job follows it",
                      0 < at < a.find("clock-in --badge") < a.find("\nJob: "), a[at:])
                check(f"{what}: the known tooling bugs stand above it, sorted",
                      0 < a.find("alpha: a first bug") < a.find("zeta: a later bug") < at, a)
                check(f"{what}: the last line is the manager as the roster has it now",
                      a.rstrip().splitlines()[-1].startswith("Manager at "), a[-400:])
            line_a, a = pairs["builder"][0]
            own = a[a.find(MARK):]
            check(f"the badge's own facts follow its line ({where})",
                  all(x in own for x in ("Job: the job of one", "Done when: it runs", "Approximate time: 60 min",
                                         "Files you own: ", "Line limit ", "Scratch: ")), own)
            check(f"files are sorted, a note with a comma stays with its file ({where})",
                  "Files you own: docs/x.md, src/a.py (new, small), tests/ (touch nothing else" in own, own)
            check(f"limits are sorted ({where})", "src 9, tests 5" in own, own)
            eid = re.search(r"ID:(EMP-\d+)", line_a).group(1) if line_a else "EMP-0"
            strip = lambda t: re.sub(r"Manager at \d\d:\d\d", "Manager at", t.strip())  # noqa: E731
            rc, out = office("brief", eid, "--by", mgr)
            check(f"`brief` reprints it ({where})", rc == 0 and strip(out.split(HEAD, 1)[-1]) == strip(a), out)
            office("clock-in", "--badge", line_a)
            rc, out = office("me", "--badge", line_a)
            check(f"`me` prints it ({where})", rc == 0 and strip(a) in strip(out), out)
            rc, out = office("amend", eid, "--by", mgr, "--job", "another job")
            b = out.split(HEAD, 1)[-1]
            check(f"an amended brief keeps the opening and changes only the badge's part ({where})",
                  rc == 0 and MARK in b and b.split(MARK)[0] == a.split(MARK)[0] and "\nJob: another job\n" in b, out)
        # --model names a model for one badge, so it is not in what a title's hires share
        profile.write_text(full, encoding="utf-8")
        _, own_model = hire("mod", "builder", "session", "--eta", "1h", "--files", "src/", "--model", "model-x", "--rq")
        check("a title's model stands in the opening, a hire's own --model in the badge's part",
              0 < pairs["builder"][0][1].find("Model: model-b") < pairs["builder"][0][1].find(MARK)
              and own_model.find("Model: model-x") > own_model.find(MARK) > 0 and "model-b" not in own_model, own_model)
        _, loose = hire("free", "scout", "temp", "--eta", "1h", "--files", "the report only, docs/b.md")
        check("a files text with free words keeps its order", "Files you own: the report only, docs/b.md (" in loose, loose)

    print(f"brief_order_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
