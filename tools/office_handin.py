#!/usr/bin/env python3
"""The hand-in: what office.py handin checks on a branch before a review or a merge (the badge's files, the walls
round the grader's files, preregs and their pins, line limits, the project's own check) and the file it writes.

A part of office.py, not a command.
"""
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import foundry_profile as fp
from office_core import (
    TOP, Refused, _num, append_event, check_running, cherry_marks, crew, freeze_text, git, git_identity, host_words, load_key, local, locked,
    main_branch, main_checkout, manager_of, part_main, prof, read_roster, replace_bytes, res_name, show_commits,
    tool, verify_line)
from office_brief import (
    flagged_of, grader_lane_files, grader_walls, gym_rel, lane_line_changes, lane_table_rel, other_trailer,
    owned_patterns, owns, path_fold, series_entry, title_of, title_text, workflow_text)
from office_hire import limit_lines

RUN_LINES = (("Run", "the run's id"), ("Agents", "how many agents ran"),
             ("Not covered", "what nobody read or checked, and why (\"nothing\" when that is so)"))


def workflow_handin(rec, body, c):
    """The hand-in check of a workflow: its report, and nothing of git's. The same (problems, warnings) as
    handin_checks."""
    bad, warn = [], []
    if not body.strip():
        return ["no report: a workflow hands in its findings and what it did not cover, with --file REPORT.md or "
                "--text \"...\""], warn
    said = {}
    for name, what in RUN_LINES:
        m = re.search(rf"^[ \t\ufeff>*#_-]*{name}[*_]*\s*:[*_]*[ \t]*(\S.*)$", body, re.I | re.M)
        if m:
            said[name] = m.group(1)
        else:
            warn.append(f"the report has no line `{name}: ...` ({what})")
    ran = re.match(r"\d{1,6}", said.get("Agents", ""))
    if ran and int(ran.group()) > (_num(rec.get("total")) or 0):
        warn.append(f"{ran.group()} agents ran and the hire allowed {_num(rec.get('total')) or 0:g} in the run: say so to the "
                    "manager")
    since = next((b["in_at"] for b in c.get("badges", ()) if b["id"] == rec["id"]), None)
    left = new_leftovers(main_checkout(), since) if since else []
    if left:
        warn.append(f"{len(left)} untracked file(s) in the main checkout are newer than the run's clock-in ({', '.join(left[:6])}"
                    f"{' …' if len(left) > 6 else ''}): a workflow writes nothing there; name to the manager each one that is "
                    "the run's")
    return bad, warn


CLAIMS_SHOWN = 10


def claims_handin(body, root, run=False):
    """The report's `calc:` lines worked out again (calc.py), with the files they name read in `root`: {"bad", "warn",
    "lines"}. `lines` go in the filed hand-in, the first of them on the screen too."""
    out = {"bad": [], "warn": [], "lines": []}
    if "calc:" not in body.lower():
        shares = len(set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?%", re.sub(r"(?ms)^\s*```.*?^\s*```", "", body))))
        if shares:
            out["lines"].append(f"- note: the report has {shares} percentage(s) and no `calc:` line, so none was worked out again")
        return out
    try:
        import calc
    except ImportError:
        out["warn"].append("the report has `calc:` lines, and this project's tools have no calc.py to work them out again: "
                           "run the Foundry's install.py")
        return out
    done, named = calc.check(body, root)
    if not done:
        return out
    count = {w: sum(d[2] == w for d in done) for w in ("true", "false", "unsure", "unreadable")}
    out["lines"].append(f"- claims worked out again: {len(done)} ("
                        + ", ".join(f"{n} {'cannot be told' if w == 'unsure' else w}" for w, n in count.items() if n) + ")")
    out["lines"] += [f"  - line {n}, {'cannot be told' if w == 'unsure' else w}: {claim or '(inside a line)'}{f' ({why})' if why else ''}"
                     for n, claim, w, why in done]
    for word, key, text in (("false", "bad", "is false: "), ("unsure", "warn", "cannot be told: "), ("unreadable", "warn", "cannot be read: ")):
        hits = [d for d in done if d[2] == word]
        out[key] += [f"the report's line {n}, `calc:{' ' + claim if claim else ''}`, {text}{why}" for n, claim, _, why in hits[:CLAIMS_SHOWN]]
        if len(hits) > CLAIMS_SHOWN:
            out[key].append(f"{len(hits) - CLAIMS_SHOWN} more claim(s) like these: `{tool('calc.py')} check <report>` prints them all")
    if named and not run:
        code, kept = git_bytes(["ls-files", "-z", "--", *named], cwd=root)
        loose = sorted(set(named) - set(kept.decode("utf-8", "replace").split("\0"))) if code == 0 else []
        if loose:
            out["lines"].append(f"- note: git does not keep {', '.join(loose[:6])}{' …' if len(loose) > 6 else ''}, so a claim about "
                                f"{'it' if len(loose) == 1 else 'them'} cannot be worked out again after this worktree is gone")
    return out


# `git … config … user.name <value>` or `--unset user.name`: a write. A read (--get, --list, -l, --show-*, no value,
# or only a redirect after the key) is not. A text match cannot be sure, so a hit in a diff is a warning to read
# the line; the shared config actually holding user.* is the problem.
GIT_CONFIG_WRITE = re.compile(
    r"\bgit\b[^\n|;&]*?\bconfig\b(?:(?!--get|--list|--show|\s-l\b)[^\n|;&])*?"
    r"(?:--unset(?:-all)?[\"',\s]+[\"']?user\.(?:name|email)\b|\buser\.(?:name|email)[\"']?[\s,]+(?!\d?>)[\"'\w$])")


def git_bytes(args, cwd=None, timeout=60):
    """(exit code, stdout bytes) of a git command, for file contents hashed as they are; (None, b'') when git cannot run."""
    try:
        r = subprocess.run(["git", *args], cwd=str(cwd) if cwd else None, capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None, b""
    return r.returncode, r.stdout


def lf_sha256(data):
    """The prereg pins' rule: sha256 of the bytes with CRLF read as LF."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def project_handin_check(top, changed):
    """The project's own hand-in check as (problem, warning, fact), each a text or None. The profile names it:
    measure.handin_check is a command line, run in the worktree when the branch changes a file that matches a glob in
    measure.handin_check_paths (a size audit after a change to shipped code, say). Both empty: skipped, nothing
    said. A problem when it exits non-zero; a warning that names it when it is configured and did not run."""
    p = prof()
    cmd = str(p.get("measure.handin_check", "") or "").strip()
    if not cmd:
        return None, None, None
    globs = p.get("measure.handin_check_paths", []) or []
    globs = [str(g).replace("\\", "/").strip().rstrip("/") for g in (globs if isinstance(globs, list) else [globs])
             if str(g).strip()]
    hit = [f for f in changed if owns(globs, f)]
    if not hit:
        why = ("measure.handin_check_paths names no path" if not globs else
               "no file your commits change matches measure.handin_check_paths")
        return None, (f"the project's hand-in check (`{cmd}`) was not run: {why}. If your change needs it, run it "
                      "yourself and give its result in the hand-in"), "not run"
    what = hit[0] + (f" and {len(hit) - 1} more" if len(hit) > 1 else "")
    try:
        limit = float(p.get("measure.handin_check_timeout_s", 900))
    except (TypeError, ValueError):
        limit = 900.0
    try:
        r = run_tree(cmd, top, limit)
    except subprocess.TimeoutExpired:
        return None, (f"the project's hand-in check (`{cmd}`) was not run to its end: no answer in {int(limit)} s. You "
                      f"changed {what}: run it yourself and give its result in the hand-in"), "not finished"
    except (OSError, subprocess.SubprocessError) as e:
        return None, (f"the project's hand-in check (`{cmd}`) was not run: it could not start ({type(e).__name__}). You "
                      f"changed {what}: run it yourself and give its result in the hand-in"), "not run"
    if r.returncode != 0:
        tail = " | ".join([l.strip() for l in (r.stdout + "\n" + r.stderr).splitlines() if l.strip()][-3:])[:300]
        return (f"the project's hand-in check (`{cmd}`, run because you changed {what}) exited {r.returncode}"
                + (f": {tail}" if tail else "") + ". Fix what it names and run handin again; if the brief says the "
                "manager runs it, say that in the hand-in instead"), None, f"exit {r.returncode}"
    return None, None, "passed"


def run_tree(cmd, cwd, limit):
    """Run a shell command line with a time limit that holds for everything it starts: at the limit the whole
    process tree is ended (its process group; on Windows `taskkill /T`), not the shell alone, which would leave
    its children running and, on Windows, the wait for their output open. Returns a CompletedProcess."""
    more = {"start_new_session": True} if os.name != "nt" else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    proc = subprocess.Popen(cmd, shell=True, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, **more)
    try:
        out, err = proc.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30)
            else:
                import signal
                os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, subprocess.SubprocessError):
            proc.kill()
        try:
            proc.communicate(timeout=10)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def prereg_pins(doc):
    """(contract path, every sha256 it was pinned by with the latest last, the commits named for it) from one prereg's
    JSON, or None when it pins no contract. Prereg formats vary by lane; these are the keys read as holding a
    contract's sha256 or commit:
      the contract:   contract (or contract_file) .sha256/.commit, contract_history[].sha256/.commit,
                      top-level contract_sha256/contract_commit, pinned.contract_sha256[_after_aN]
      each amendment: contract_sha256/contract_commit, contract.sha256/.commit, pinned_changes.contract/.contract_commit,
                      contract_pinned.sha256/.commit/.commits, contract_amendment_adopted.commit,
                      contract_amendments_adopted[].commit
      older pins:     contract_sha256_before, replaces_contract_sha256, contract_pinned.was, pinned.contract_sha256_before_a1
    The latest pin is the last of: contract_history, the contract block, the pinned block, then each amendment in
    order; an older pin never counts as the latest."""
    if not isinstance(doc, dict):
        return None
    c = doc.get("contract") if isinstance(doc.get("contract"), dict) else doc.get("contract_file")
    if not isinstance(c, dict) or not isinstance(c.get("path"), str):
        return None
    pins, older, commits = [], [], []

    def sha(v, into):
        if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v.strip()):
            into.append(v.strip())

    def cm(v):
        if isinstance(v, list):
            for x in v:
                cm(x)
        elif isinstance(v, str):
            m = re.match(r"([0-9a-f]{7,40})\b", v.strip())
            if m:
                commits.append(m.group(1))

    def blk(b, into=pins):
        if isinstance(b, dict):
            sha(b.get("sha256"), into)
            cm(b.get("commit"))
            cm(b.get("commits"))

    for h in doc.get("contract_history") or []:  # the texts read before the one the prereg pins
        blk(h)
    blk(c)
    sha(doc.get("contract_sha256"), pins)
    cm(doc.get("contract_commit"))
    pd = doc.get("pinned") if isinstance(doc.get("pinned"), dict) else {}
    sha(pd.get("contract_sha256_before_a1"), older)
    for k in sorted((k for k in pd if re.fullmatch(r"contract_sha256_after_a\d+", k)), key=lambda k: int(k.rsplit("a", 1)[1])):
        sha(pd[k], pins)
    sha(pd.get("contract_sha256"), pins)
    for am in doc.get("amendments") or []:
        if not isinstance(am, dict):
            continue
        sha(am.get("contract_sha256_before"), older)
        sha(am.get("replaces_contract_sha256"), older)
        cp = am.get("contract_pinned")
        if isinstance(cp, dict):
            sha(cp.get("was"), older)
        sha(am.get("contract_sha256"), pins)
        cm(am.get("contract_commit"))
        blk(am.get("contract"))
        blk(cp)
        pc = am.get("pinned_changes")
        if isinstance(pc, dict):
            sha(pc.get("contract"), pins)
            cm(pc.get("contract_commit"))
        ad = am.get("contract_amendment_adopted")
        cm(ad.get("commit") if isinstance(ad, dict) else None)
        for ad in am.get("contract_amendments_adopted") or []:
            cm(ad.get("commit") if isinstance(ad, dict) else None)
    latest = pins[-1:] if pins else older[-1:]
    every = [s for s in dict.fromkeys(older + pins) if s not in latest] + latest
    return c["path"].replace("\\", "/"), every, list(dict.fromkeys(commits))


def pinned_warnings(top, base, changed, head="HEAD"):
    """What a branch does to a contract or prereg that `base`'s <gym>/prereg pins: a pinned contract changed
    to text no pin holds, or to an older pin; one dropped; a commit a prereg names dropped from the branch (reset or
    rebased away); a pinned prereg's contract block or earlier amendments rewritten. Warnings, not problems: the
    manager decides. `head` is the branch tip to check (HEAD; a ref name reads another branch, read-only)."""
    out = []
    _, ls = git(["ls-tree", "--name-only", base, gym_rel() + "/prereg/"], top)
    _, mine = git(["log", "--format=%H%x09%s", f"{base}..{head}"], top)
    titles = {}  # a branch commit's title -> its short sha: a named commit rebased away has a copy with its title
    for row in mine.splitlines():
        sha_, _, title = row.partition("\t")
        titles.setdefault(title.strip(), sha_[:8])
    mine = {row.partition("\t")[0] for row in mine.splitlines() if row.strip()}
    for p in [x.strip() for x in ls.splitlines() if x.strip().endswith(".json")]:
        _, text = git(["show", f"{base}:{p}"], top)
        try:
            doc = json.loads(text)
        except ValueError:
            continue
        if not isinstance(doc, dict):
            continue
        new = None
        if p in changed:
            rc, now_text = git(["show", f"{head}:{p}"], top)
            if rc != 0:
                out.append(f"your branch removes {p}, a prereg {base} has pinned: a pin is never removed without the "
                           "manager's word")
            else:
                try:
                    new = json.loads(now_text)
                except ValueError:
                    new = None
                olds = doc.get("amendments") if isinstance(doc.get("amendments"), list) else []
                news = new.get("amendments") if isinstance(new, dict) and isinstance(new.get("amendments"), list) else []
                # the template `lane add` wrote pins nothing: the grader's first pin rewrites none
                first = (str(doc.get("status") or "").strip().upper().startswith("TEMPLATE") and not olds
                         and not (prereg_pins(doc) or ("", [], []))[1])
                if not isinstance(new, dict) or (new.get("contract") != doc.get("contract") and not first) or news[:len(olds)] != olds:
                    out.append(f"your branch rewrites what {base}'s {p} pinned (its contract block or an earlier "
                               "amendment). One such change is allowed, with the manager's word: a re-pin puts the contract's new "
                               "sha256 in contract.sha256 in place and the old one in a dated amendment (contract_sha256_before). "
                               "If this is one, say so in the hand-in; if not, put the text back and add a dated amendment")
        pin = prereg_pins(doc)
        if not pin:
            continue
        path, pins, named = pin
        repin = (prereg_pins(new) or (None, [], []))[1] if new else []  # the branch's own prereg pinning it anew
        if path in changed and pins:
            rc, data = git_bytes(["show", f"{head}:{path}"], top)
            if rc != 0:
                out.append(f"your branch removes {path}, which {base}'s {p} pins by sha256: a pinned contract is never "
                           "removed without the manager's word")
            elif lf_sha256(data) not in (pins[-1], *repin[-1:]):
                old = lf_sha256(data) in pins
                out.append(f"your branch changes {path}, which {base}'s {p} pins by sha256 (latest {pins[-1][:12]}); "
                           + ("its text is an older pin's: was a pinned amendment dropped? " if old else
                              "its text matches no pin: ")
                           + "a pinned contract changes only by a new appended amendment, with the manager's word, and "
                           "the grader pins it again before counted data: its new sha256 in the prereg's contract.sha256 in "
                           "place, the old one in a dated prereg amendment (contract_sha256_before)")
        for cm in named if mine else []:
            rc, hist = git(["rev-list", "--max-count=500", cm, f"^{base}"], top)
            hist = hist.split()
            if rc != 0 or not hist or hist[0] in mine or not (set(hist) & mine):
                continue  # unknown, on main already, held by the branch, or another branch's commit
            _, title = git(["log", "-1", "--format=%s", cm], top)
            copy = titles.get(title.strip())
            out.append(f"{base}'s {p} names commit {cm} for {path}, which shares your branch's history but is no "
                       "longer on it (" + (f"rebased: {copy} has its title; the prereg still names the old sha" if copy
                                           else "reset or rebased away?") +
                       "): restore it, or tell the manager before the hand-in")
    return out


def bar_problems(top, touched, befores, bases):
    """(problems, warnings) for the bars a branch moves after data: a prereg among the paths `touched` whose bar at HEAD is
    not what it was at one of the commits `befores` (where the branch began), under a prereg_id that a point of the lane's
    series was measured under. The points are those of each of `bases` (the main branch is always one) and of the branch
    itself, each held to the prereg its own run read; one whose run git cannot tell, to the base's. A prereg with no point
    is free to change, and so is one under a new prereg_id: it takes a new series."""
    from gym_init import BAR_ASIDE, bar_moves, prereg_then
    gym, bad, warn = gym_rel(), [], []

    def doc_at(rev, path):
        rc, out = git_bytes(["show", f"{rev}:{path}"], top)
        try:
            doc = json.loads(out) if rc == 0 else None
        except (ValueError, RecursionError):
            return None
        return doc if isinstance(doc, dict) else None

    for path in sorted(touched):
        m = re.fullmatch(re.escape(gym) + r"/prereg/([^/]+)\.json", path, re.I)
        now = doc_at("HEAD", path) if m else None
        if now is None:
            continue
        lane, pid, runs = m.group(1), now.get("prereg_id", ""), {}
        was = [x for x in (doc_at(r, path) for r in befores) if x and x.get("prereg_id", "") == pid]
        if was and all(x == now for x in was):
            continue
        for rev in (*bases, "HEAD"):
            doc = doc_at(rev, f"{gym}/series/{lane}.json") or {}
            meta = doc.get("meta") if isinstance(doc.get("meta"), dict) else {}
            if meta.get("prereg") in (None, pid):
                for i, p in enumerate(doc.get("points") if isinstance(doc.get("points"), list) else []):
                    p = p if isinstance(p, dict) else {}
                    runs.setdefault(str(p.get("run_id") or f"number {i + 1}"), (p, rev))
        if not runs:
            continue
        # no text under this prereg_id where the branch began: an id taken up again is held to its points all the same
        if not was or any(bar_moves(x, now) for x in was):
            seen = {}
            for run, (p, rev) in runs.items():
                key = (str(p.get("commit") or run), rev)
                if key not in seen:
                    then = prereg_then(top, gym, lane, p)
                    if not then or then.get("prereg_id", "") != pid:
                        then = doc_at(rev, path) if rev != "HEAD" else (was or [None])[0]
                    seen[key] = bar_moves(then, now) if then and then.get("prereg_id", "") == pid else []
                if seen[key]:
                    bad.append(f"your branch moves the bar in {path} ({'; '.join(seen[key][:4])}), and {gym}/series/{lane}.json holds "
                               f"{len(runs)} point(s) under {pid!r} (first with the old bar: run {run}): once a run has data no bar "
                               "moves, in place or by an amendment. Put it back. A new bar is a new prereg: give it a new prereg_id, "
                               "and ask the manager to move the old series aside before the next counted run")
                    break
            continue
        other = sorted({k for x in was for k in {*x, *now} if x.get(k) != now.get(k) and not BAR_ASIDE.search(str(k).lower())})
        if other:
            warn.append(f"your branch changes {', '.join(other[:6])} in {path} in place, and its series holds data: an amendment "
                        "appends and edits no field, and may then only fix reporting. Say in the hand-in why it moves no bar")
    return bad, warn


def new_leftovers(main, since):
    """the untracked files (ignored ones aside) in the checkout `main` made after `since`, by name."""
    _, out = git(["ls-files", "--others", "--exclude-standard", "-z"], main)
    new = []
    for f in filter(None, out.split("\0")):
        try:
            st = (Path(main) / f).lstat()
            if getattr(st, "st_birthtime", st.st_ctime) >= since:
                new.append(f)
        except OSError:
            continue
    return sorted(new)


def handin_checks(rec, repo, base, commits, c, report=None):
    """The pre-hand-in checks as (problems, warnings, facts). A problem is something the manager would send back;
    a warning is something the hand-in must say."""
    bad, warn, facts = [], [], {}
    rc, top = git(["rev-parse", "--show-toplevel"], repo)
    if rc != 0:
        raise Refused(f"{repo} is not a git checkout; run handin from your own worktree")
    top = Path(top.strip())
    unchecked = []

    def failed(args, rc, what):
        line = (f"could not check {what}: `git {' '.join(args[:3])}` "
                + ("gave no answer in time or could not run" if rc is None else f"exited {rc}"))
        if line not in unchecked:
            unchecked.append(line)
            bad.append(line + ". Nothing is taken as clean that was not looked at: find out why git fails here "
                       "(`git status` in this worktree), then run handin again")

    def need(args, what):
        """git's answer, for a check that cannot be made without it. A git that fails or gives no answer in time
        is a PROBLEM that names what was not checked: a check that did not run never reads as a clean one."""
        rc, out = git(args, top)
        if rc != 0:
            failed(args, rc, what)
            return ""
        return out
    # the main checkout is the one whose git dir is the common dir; a linked worktree's is not
    _, gd = git(["rev-parse", "--path-format=absolute", "--git-dir"], top)
    _, cd = git(["rev-parse", "--path-format=absolute", "--git-common-dir"], top)
    in_main = bool(gd.strip()) and Path(gd.strip()).resolve() == Path(cd.strip()).resolve()
    _, branch = git(["rev-parse", "--abbrev-ref", "HEAD"], top)
    _, tip = git(["rev-parse", "--short=8", "HEAD"], top)
    facts.update(worktree=top.as_posix(), branch=branch.strip(), tip=tip.strip(), in_main=in_main)
    rc, _ = git(["rev-parse", "--verify", "--quiet", base + "^{commit}"], top)
    if rc != 0:
        raise Refused(f"no base {base!r} in this repo (--base names the branch you were cut from)")
    if commits:
        shas = []
        for s in commits:
            rc, full = git(["rev-parse", "--verify", "--quiet", s + "^{commit}"], top)
            if rc != 0:
                bad.append(f"commit {s} does not exist in this repo (or the short sha is ambiguous): quote a sha from "
                           "the commit's own output")
            else:
                shas.append(full.strip())
    else:
        shas = need(["rev-list", "--reverse", f"{base}..HEAD"], "which commits are yours").split()
    facts["commits"] = [s[:8] for s in shas]
    if not shas and not bad:
        warn.append(f"no commit of yours on {branch.strip()} past {base}: a report-only job names its report file in the "
                    "clock-out note; a job done in the main checkout passes --commits a,b")
    pats, loose = owned_patterns(rec.get("files", ""), top)
    # the tree: every untracked file by its own path; the report passed with --file (or --findings) is not a leftover while it is
    # untracked (an edited tracked report is); and in the main checkout, which every employee there shares, only paths
    # this badge owns are this badge's to commit.
    # every list of names is read with -z and split on NUL: git prints a name that holds a quote, a backslash or a
    # control character quoted otherwise, and a quoted name matches no wall
    st = need(["status", "--porcelain", "-z", "--no-renames", "--untracked-files=all"], "whether the tree is clean")
    rows = [(l[:2], l[3:]) for l in st.split("\0") if len(l) > 3]
    for one in [report] if isinstance(report, str) else report or []:
        try:
            rel = Path(one).resolve().relative_to(top.resolve()).as_posix()
            rows = [(code, p) for code, p in rows if not (p == rel and code == "??")]
        except ValueError:
            pass
    dirty = [p for _, p in rows]
    if in_main:
        others = [p for p in dirty if not owns(pats, p)]
        dirty = [p for p in dirty if owns(pats, p)]
        if others:
            warn.append(f"the main checkout has {len(others)} changed path(s) that are not in your files (first: "
                        f"{others[0]}): not yours to commit; tell the manager if a counted run is near")
        if check_running(top):
            warn.append(check_running(top))
    elif since := next((b["in_at"] for b in c.get("badges", ()) if b["id"] == rec.get("id")), None):
        left = new_leftovers(Path(cd.strip()).parent, since)
        if left:
            warn.append(f"{len(left)} untracked file(s) in the main checkout are newer than your clock-in ({', '.join(left[:6])}"
                        f"{' …' if len(left) > 6 else ''}): if one is yours, name it to the manager; your output goes in "
                        "your own worktree or scratch folder, by absolute path")
    if dirty:
        bad.append(f"the tree is not clean ({len(dirty)} path(s), first: {dirty[0]}): commit your files or "
                   "remove the leftovers; the manager merges commits, not a working tree")
    # the files against the badge
    def names(out):
        return [f.lstrip("\n") for f in out.split("\0") if f.strip("\n")]

    def per_commit(args, sha_list, what):
        """show_commits, as `need` asks: a git that fails, or that leaves a sha out, is a PROBLEM."""
        rc, got = show_commits(top, args, sha_list)
        lost = [s[:8] for s in sha_list if s not in got]
        if rc != 0:
            failed(["show", "--no-renames", *args], rc, what)
        elif lost:
            bad.append(f"could not check {what}: git gave no answer for {', '.join(lost[:6])}. Nothing is taken as clean "
                       "that was not looked at")
        return got

    files_of = {}  # {sha: its files}: each commit is asked for once

    def commit_files(sha_list):
        for s, out in per_commit(["--name-only", "-z"], [s for s in sha_list if s not in files_of],
                                 "the files of the commits").items():
            files_of[s] = names(out)
        return sorted({f for s in sha_list for f in files_of.get(s, ())})

    def alone(rng):
        """The commits of a range that no other local branch holds, from one git; None when it cannot say."""
        rc, out = git(["rev-list", *rng, "--not", f"--exclude={branch.strip()}", "--branches"], top)
        return set(out.split()) if rc == 0 else None

    def held_by(s, lone):
        """The other branches that hold commit s; git is asked only when the range's own answer does not say none."""
        if lone is not None and s in lone:
            return []
        _, refs = git(["for-each-ref", "--contains", s, "--format=%(refname:short)", "refs/heads"], top)
        return [r for r in refs.split() if r != branch.strip()]

    changed = commit_files(shas)
    facts["files"] = changed
    merged_from = set()  # the other branches that hold a commit --commits left out
    if commits and not in_main:  # --commits narrows what is judged; what it leaves out is still shown
        _, out = git(["log", "--reverse", "--format=%H %s", f"{base}..HEAD"], top)
        mine, others = [], []
        unnamed_ = [l.partition(" ") for l in out.split("\n") if l and l.split(" ")[0] not in shas]
        lone = alone([f"{base}..HEAD"]) if unnamed_ else set()
        commit_files([s for s, _, _ in unnamed_ if lone is None or s in lone])  # one git for all, before each is asked for
        for s, _, subject in unnamed_:
            held = held_by(s, lone)
            merged_from.update(held)
            where = ("on " + (main_branch() if main_branch() in held else held[0]) if held else
                     "on no other branch" if commit_files([s]) else "a merge or an empty commit")
            (mine if where == "on no other branch" else others).append(f"{s[:8]} {subject[:60]!r} ({where})")
        for rows_, to, say in ((mine, bad, "no other branch holds: name each as yours, or say whose it is and take it out"),
                               (others, warn, "came in from another branch or a merge, and were not judged: say in the hand-in whose they are")):
            if rows_:
                to.append(f"{len(rows_)} commit(s) past {base} that --commits does not name {say}: " + ", ".join(rows_[:12])
                          + (" …" if len(rows_) > 12 else ""))
    if not in_main and base != main_branch():  # commits below --base are judged by nobody here: name the unclaimed ones
        _, fork = git(["merge-base", base, "HEAD"], top)
        rc, out = git(["log", "--format=%H %s", fork.strip(), f"^{main_branch()}"], top)
        under = []
        lone = alone([fork.strip(), f"^{main_branch()}"]) if rc == 0 and out.strip() else set()
        for s, _, subject in (l.partition(" ") for l in out.split("\n") if rc == 0 and l):
            if not held_by(s, lone):
                under.append(f"{s[:8]} {subject[:60]!r}")
        if under:
            warn.append(f"{len(under)} commit(s) on no other branch lie below --base {base} and were not judged: "
                        + ", ".join(under[:12]) + (" …" if len(under) > 12 else "") + ": say in the hand-in whose they are")
    # The walls look at more than each commit's own list: a merge that kept one parent's copy (`git merge -s ours`)
    # prints nothing in `git show --name-only`, and --commits a,b names only some commits. So the branch's whole
    # difference from the base counts too: what it changed since the fork (base...HEAD) and where its tree differs from
    # the base as it is now (base HEAD). A path in the second list alone is the branch's doing only when the branch's
    # copy is not the fork point's: where the base alone moved on since the fork (the branch is behind), a merge takes
    # the base's copy and nothing is lost, so that path is not held against the badge. And the walls always stand
    # against the profile's main branch as well as the base given: --base names the branch a badge was cut from (for the
    # own-files check), and a walled change made on that branch, or a --base HEAD, would otherwise pass unseen.
    mainb = main_branch()
    wall_bases = [base]
    if mainb != base:
        rc, _ = git(["rev-parse", "--verify", "--quiet", mainb + "^{commit}"], top)
        if rc == 0:
            wall_bases.append(mainb)
            warn.append(f"--base is {base}, not the main branch {mainb}: your own files were checked against {base}; the "
                        f"road graph, the measure's files and the run records were checked against both {base} and {mainb}")
        elif rec.get("role") != "MANAGER":
            bad.append(f"cannot check the walls: no {mainb} here (--base is {base}, and the road graph, the measure's "
                       f"files and the run records are always checked against the main branch {mainb}). Run handin in a "
                       "checkout of the project's own repository")
        else:
            warn.append(f"no {mainb} here: the walls were checked against {base} only")

    def blob(rev, path):
        rc, out = git(["rev-parse", "--verify", "--quiet", f"{rev}:{path}"], top)
        return out.strip() if rc == 0 else ""

    def wall_view(b):
        """One base's view: (files of the commits looked at, since-the-fork files, files only differing now, forks)."""
        if b == base:
            in_commits = changed
        else:  # the main branch: every commit past it, whatever --base or --commits named
            out = need(["rev-list", f"{b}..HEAD"], f"the commits past {b}")
            in_commits = sorted(set(changed) | set(commit_files(out.split())))
        since_fork, now_differs = [], []
        for into, spec in ((since_fork, [f"{b}...HEAD"]), (now_differs, [b, "HEAD"])):
            into += names(need(["diff", "--no-renames", "--name-only", "-z", *spec],
                               f"the branch's tree against {b} (the road graph, the measure's files, the run records)"))
        mbs = need(["merge-base", "--all", b, "HEAD"], f"where the branch forked from {b}")
        return (in_commits, sorted(set(since_fork) - set(in_commits)),
                sorted(set(now_differs) - set(since_fork) - set(in_commits)), mbs.split())

    views = [(b, wall_view(b)) for b in wall_bases]
    facts["tree_files"] = views[0][1][1]
    fold = path_fold(top)

    def named(prefixes, whole=True):
        """(the walled paths, each with where it was seen; a sentence on the tree's ones) or ([], ''). A path is
        walled when it is one of the prefixes or under it (whole=False: when it starts with one)."""
        pre = [fold(w) for w in prefixes]

        def hit(f):
            # a glob in the list (gym/collect_*.py) matches the path whole; `owns` reads it as every path list of the profile
            g = fold(f)
            # whole: a file, a folder (everything under it) or a glob, as every other path list of the profile
            return owns(pre, g) if whole else any(g.startswith(w) for w in pre)

        a, b, seen = [], [], set()
        for _, (in_commits, _, _, _) in views:
            for f in in_commits:
                if hit(f) and f not in seen:
                    seen.add(f)
                    a.append(f)
        for bname, (_, tree, behind_only, forks) in views:
            for f in sorted(tree + behind_only):
                if f in seen or not hit(f):
                    continue
                # a path that differs only now is the branch's doing when its copy is not every fork point's
                if commits and bname != mainb and mainb in wall_bases and blob(mainb, f) == blob("HEAD", f):
                    continue  # the main branch's own copy, merged in; the main branch's view still looks
                if f in tree or not forks or any(blob(m, f) != blob("HEAD", f) for m in forks):
                    seen.add(f)
                    b.append((f, bname))
        out = [f"{f} (in a commit)" for f in a] + [f"{f} (the branch's tree differs from {bn})" for f, bn in b]
        how = ("" if not b else f" A path marked as the tree differing is in no commit checked here: a merge that "
               f"kept one side (`git merge -s ours`) or a commit not named in --commits. `git diff --name-only "
               f"{b[0][1]} HEAD` lists it, and merging this branch would put your copy in place of {b[0][1]}'s.")
        return out, how

    def listed(hit):
        return ", ".join(hit[:6]) + (" …" if len(hit) > 6 else "")

    def clean_list(v):
        return [str(w).replace("\\", "/").strip("/") for w in (v if isinstance(v, list) else [v]) if str(w).strip("/\\")]

    # The walls are the main checkout's as well as this worktree's: a branch that is behind main, or that changes
    # the profile itself, is not checked against its own, looser list. Both lists count.
    theirs = main_profile_walls(top)
    differs = []

    def prof_list(key):
        mine = clean_list(prof().get(key) or [])
        more = [w for w in clean_list(theirs.get(key) or []) if w not in mine] if theirs else []
        if theirs and sorted(mine) != sorted(clean_list(theirs.get(key) or [])):
            differs.append(key)
        return mine + more

    # the road graph is the manager's: flow.py graph takes the manager's badge
    road, how = named([prof().rel("flow").strip("/") + "/road."], whole=False)
    if road and rec.get("role") not in TOP:
        bad.append(f"your branch changes the road graph ({listed(road)}): only the manager edits it, through "
                   "`flow.py graph ... --by <the manager's line>`. Take the change out and ask the manager for it." + how)
    # the measure is the grader's: the wall between the one who builds and the one who grades
    if rec.get("role") != "GRADER":
        graded, how = named(prof_list("measure.grader_owned"))
        if graded:
            bad.append(f"your branch changes the measure's files ({listed(graded)}): "
                       "only a grader writes what the profile lists under measure.grader_owned. Take the change out and "
                       "send the grader a patch or a written request." + how)
    # a badge hired on a lane. A builder (or fixer) on the lane is refused the lane's grader files whatever its
    # badge's files say, and its lane's line in run.py and row in the lane-inputs table, read line by line. A grader
    # owns those two shared files whole on its badge (a path cannot be split), so a line of another lane's is a warning
    # it must explain, not a problem: git can say which lines moved, not whether the manager allowed it.
    lane = rec.get("lane") or ""
    if lane and grader_lane_files(lane, top):
        if rec.get("role") != "GRADER":
            walls, how = named(grader_walls(lane, top))
            if walls:
                bad.append(f"your branch changes lane {lane}'s grader files ({listed(walls)}): you were hired on the "
                           "lane, and its prereg, lane file and collector are the grader's. Take the change out and "
                           "send the grader a patch or a written request." + how)
        for shared in (gym_rel() + "/run.py", lane_table_rel()):
            what = "line in LANES" if shared.endswith("run.py") else f"[lanes.{lane}] row"
            for b in wall_bases:
                mine, other = lane_line_changes(top, b, shared, lane)
                if mine is None:
                    warn.append(f"`git diff {b}...HEAD -- {shared}` did not run: lane {lane}'s {what} was not checked")
                    break
                if rec.get("role") != "GRADER" and mine:
                    bad.append(f"your branch changes lane {lane}'s {what} in {shared} ({'; '.join(mine[:3])}): that "
                               "line is the lane's grader's. Take it out and send the grader the change.")
                    break
                if rec.get("role") == "GRADER" and other:
                    warn.append(f"your branch changes {len(other)} line(s) of {shared} outside lane {lane}'s {what} "
                                f"({'; '.join(other[:2])}{' …' if len(other) > 2 else ''}): the file is shared by every lane; say in the hand-in who "
                                "allowed it (the manager) or take it out")
                    break
    # A grader's badge holds its lane's series file as `lane add` writes it, empty. Points decide what the map shows as
    # PASS, so a branch that brings some, or drops some, needs the manager's word: a --files that names the file itself
    if rec.get("role") == "GRADER" and lane and grader_lane_files(lane, top):
        series = f"{gym_rel()}/series/{lane}.json"
        given = owned_patterns(str(rec.get("files") or "").replace(series_entry(lane), ""))[0]

        def points(rev):
            """How many points the file holds at `rev`: 0 for no file or an empty series, -1 when it does not read."""
            if not blob(rev, series):
                return 0
            try:
                return len(json.loads(git(["show", f"{rev}:{series}"], top)[1])["points"])
            except (ValueError, KeyError, TypeError, RecursionError):
                return -1

        # against the main branch as well as --base, as the walls: a point committed below a --base would pass unseen
        if (any(fold(f) == fold(series) for _, v in views for f in [*v[0], *v[1]]) and series_entry(lane) in str(rec.get("files"))
                and not owns(given, series) and blob("HEAD", series) != blob(mainb, series)
                and (points("HEAD") or any(points(m) for _, v in views for m in v[3]))):
            bad.append(f"your branch changes the points of {series}: your badge owns that file only as `gym_init.py lane add` "
                       "writes it, empty. A counted run writes the points, and whoever queued it commits them as the run's own "
                       "commit. Take the change out; when the manager means you to commit them, ask for the file by name "
                       f"(office.py amend --add-files {series})")
    # a prereg's bar stands from the first counted point on, whichever badge changes it
    begun = [m for _, v in views for m in v[3]] + ([f"{shas[0]}^"] if in_main and shas else [])
    b_bad, b_warn = bar_problems(top, {f for _, v in views for f in [*v[0], *v[1]]}, list(dict.fromkeys(begun)), wall_bases)
    bad += b_bad
    warn += b_warn
    # a run's records decide what the map shows as PASS: the run writes them, whoever queued it commits them
    if rec.get("role") not in ("GRADER", "MANAGER"):
        recs, how = named(prof_list("measure.records"))
        if recs:
            bad.append(f"your branch changes a run's records ({listed(recs)}): a run's records are written by the run "
                       "and committed by whoever queued the counted run (the manager, or a grader), never by the "
                       "badge that built what is measured (measure.records in the profile). Take the change out; if a "
                       "counted run wrote them in your worktree, tell the manager, who commits them." + how)
    moved = sorted(k for k in os.environ if k in ("FOUNDRY_PROFILE", "FOUNDRY_MAIN_BRANCH")
                   or k.startswith(("FOUNDRY_MEASURE_", "FOUNDRY_PATHS_FLOW")))
    if moved and rec.get("role") not in TOP:
        # the walls stand where the profile puts them, and these variables stand in for the profile
        warn.append(f"this check ran with {', '.join(moved)} set in its environment: each stands in for the profile and "
                    "can move or empty the walls (the main branch, the measure's files, the run records). The manager "
                    "runs the hand-in check again without them before the merge")
    if differs:
        warn.append(f"this worktree's profile and the main checkout's differ in {', '.join(sorted(set(differs)))}: the walls "
                    "were checked against both lists. Merge the main branch into yours if it is only behind; a change of "
                    "the profile is the founder's")
    if pats:
        outside = [f for f in changed if not owns(pats, f)]
        # what the branch changed since it forked that is in no commit looked at: a commit left out of --commits,
        # or a merge that kept one side (on the base branch itself the list is empty)
        # A file another branch's commit brought in by a merge is not this badge's, as long as the copy here is that
        # branch's own (the warning above names the commit); a copy that is nobody else's is this branch's doing
        unnamed = [f for f in facts["tree_files"] if not owns(pats, f)
                   and not any(blob(r, f) == blob("HEAD", f) for r in merged_from)]
        cannot = (f" Your badge also lists {'; '.join(repr(x) for x in loose)}, which names no path that can be checked: "
                  "if one of these files is what it means, ask the manager to name the path (office.py amend --add-files)"
                  if loose else "")
        if outside:
            bad.append(f"{len(outside)} changed file(s) outside the files your badge owns ({rec.get('files')}): "
                       + ", ".join(outside[:6]) + (" …" if len(outside) > 6 else "")
                       + ": take them out, or ask the manager to widen the badge (office.py amend --add-files). "
                       f"If your branch was cut from a branch other than {base}, pass --base <that branch>." + cannot)
        if unnamed:
            bad.append(f"{len(unnamed)} file(s) your branch changed since it forked from {base} are outside the files "
                       f"your badge owns and in no commit checked here ({', '.join(unnamed[:6])}{' …' if len(unnamed) > 6 else ''}): "
                       "a commit left out of --commits, or a merge that kept one side. The manager merges the branch, "
                       f"not a list of commits: take the change out of the branch (`git diff --name-only {base}...HEAD` "
                       "lists it), or ask the manager to widen the badge." + cannot)
    elif changed or facts["tree_files"]:
        warn.append("your badge names no checkable file list, so the changed files were not checked against it")
    # 6. a builder's hand-in is of its own branch: on the main branch, with no commits named, there is nothing to check
    if (rec.get("role") == "BUILDER" and not commits and not shas and not unchecked
            and facts["branch"] in (mainb, "HEAD") and in_main):
        bad.append(f"this is the main checkout on {mainb}, with no commit of yours past {base}: handin checks the branch "
                   "it is run in, and here that is nobody's. Run it in your own worktree (`cd` there first), or, if the "
                   "job was done here, name its commits with --commits a,b")
    # main's place
    if not in_main:
        _, mb = git(["merge-base", base, "HEAD"], top)
        _, behind = git(["rev-list", "--count", f"HEAD..{base}"], top)
        facts["base"] = mb.strip()[:8]
        if behind.strip() not in ("", "0"):
            warn.append(f"{base} has {behind.strip()} commit(s) your branch lacks (you forked at {mb.strip()[:8]}): say so in "
                        "the hand-in; rebase only if the brief allows it, and never rewrite a commit already merged")
        dup = [s[:8] for s, there in cherry_marks(top, base, "HEAD")[1].items() if there]
        facts["copies"] = dup
        if dup:
            warn.append(f"{len(dup)} of your commits are already in {base} as copies ({', '.join(dup[:4])}): name only "
                        "the new ones, or the manager's merge conflicts")
    # git config: a linked worktree writes the main repo's .git/config
    # An identity the project had before this badge was hired (the hire keeps it on the badge) is not this job's doing
    is_, was = git_identity(top), rec.get("git_identity")
    if is_ is None:
        bad.append("could not check the repo's own git config for an identity a test wrote: `git config` failed. Find out why "
                   "git fails here, then run handin again")
    for k, v in (is_ or {}).items():
        then = was.get(k) if isinstance(was, dict) else None
        if v and v == then:
            warn.append(f"the repo's own git config sets {k} = {v!r}, as it did when this badge was hired: it is not this job's "
                        "doing. If the project did not mean it, that is the manager's to unset")
        elif v:
            since = ("this badge has no record of what it held at the hire" if then is None else
                     f"it was {then!r} when this badge was hired" if then else "it was not set when this badge was hired")
            bad.append(f"the repo's own git config sets {k} = {v!r}, and {since}: a test or script ran `git config` in a "
                       "worktree, which rewrites every checkout's identity; tell the manager (do not unset it yourself "
                       "unless you set it), and set a scratch identity by GIT_AUTHOR_*/GIT_COMMITTER_* env instead")
        elif then:
            warn.append(f"the repo's own git config no longer sets {k}: it was {then!r} when this badge was hired. If a test or "
                        "script of yours unset it, tell the manager")
    hits = []
    for s, out in per_commit(["--unified=0"], shas, "what the commits add").items():
        cur = ""
        for l in out.splitlines():
            if l.startswith("+++ b/"):
                cur = l[6:]
            elif (l.startswith("+") and not l.startswith("+++") and not l[1:].lstrip().startswith(("#", "//"))
                  and GIT_CONFIG_WRITE.search(l)
                  and Path(cur).name != "office.py" and not cur.endswith(".md")):
                hits.append(cur)
    if hits:
        warn.append("a commit adds what reads as a `git config user.*` write (" + ", ".join(sorted(set(hits))[:4]) + "): "
                    "if it is one, use GIT_AUTHOR_NAME/GIT_AUTHOR_EMAIL/GIT_COMMITTER_* in the command's environment "
                    "instead; if it is not, say so in the hand-in")
    warn += pinned_warnings(top, base, changed)
    if rec.get("limit"):  # the brief's line limit, counted, not taken on trust
        lim_bad, facts["limit"] = limit_lines(top, base, rec["limit"], {s: commit_files([s]) for s in shas} if commits else None)
        bad += lim_bad
    # a flagged title: every commit of the badge ends with the profile's trailer, so the in-depth review finds it
    fl = flagged_of(title_of(rec))
    if fl and fl["trailer"] and shas:
        bare, other, let = [], [], rec.get("other_model") if isinstance(rec.get("other_model"), dict) else {}
        said = per_commit(["-s"], shas, "the messages of the commits")
        for s in shas:
            if fl["trailer"] in [l.strip() for l in said.get(s, "").splitlines()]:
                continue
            line = other_trailer(said.get(s, ""), fl["trailer"])
            if line and s in let:
                warn.append(f"commit {s[:8]} names another model (`{line}`) than the title {title_of(rec)} is flagged for, and "
                            f"{let[s].get('by')} lets it pass: \"{let[s].get('why')}\". The in-depth review does not find it by the "
                            "title's trailer line: name it to the reviewer by its sha")
            else:
                (other if line else bare).append(f"{s[:8]} `{line}`" if line else s[:8])
        if other:
            bad.append(f"{len(other)} commit(s) name another model than the title's trailer line `{fl['trailer']}` "
                       f"({', '.join(other[:6])}{' …' if len(other) > 6 else ''}). If that is not true, reword the commit on your own "
                       "branch. If that model did build it, keep the line as it is and send the manager this text: only the "
                       f"manager lets such a commit pass, `office.py amend {rec['id']} --other-model <sha> --why \"...\"`")
        if bare:
            bad.append(f"{len(bare)} commit(s) lack the trailer line `{fl['trailer']}` ({', '.join(bare[:6])}"
                       f"{' …' if len(bare) > 6 else ''}): the title {title_of(rec)} is flagged for an in-depth review "
                       "([flagged] in the profile), and the review finds a commit by that line. Reword each commit on "
                       "your own branch so its message ends with it (never a commit already merged)")
    # the project's own hand-in check
    hc_bad, hc_warn, hc_fact = project_handin_check(top, changed)
    if hc_fact:
        facts["handin_check"] = hc_fact
    if hc_bad:
        bad.append(hc_bad)
    if hc_warn:
        warn.append(hc_warn)
    if c["vm"]["sweeps"] or c["vm"].get("unmarked"):
        warn.append(f"a counted sweep or run is (or may be) in the queue of {res_name()}: commit nothing in the main checkout and put no "
                    "file there; the manager merges after it ends")
    fz = c.get("freeze") or {}
    if fz.get("on"):
        warn.append(f"the main checkout is frozen ({freeze_text(fz, c.get('now'))}): commit nothing there and put no "
                    "file there; the manager merges after the freeze is lifted")
    return bad, warn, facts


WALL_KEYS = ("measure.grader_owned", "measure.records")


def main_profile_walls(top):
    """The walls' lists as the main checkout's profile has them ({key: list}), or None when this worktree reads
    that same file (the main checkout itself, one profile named by FOUNDRY_PROFILE, no profile there)."""
    import tomllib
    p = prof()
    mine = Path(p.file) if getattr(p, "file", None) else None
    theirs = main_checkout() / ".foundry" / "foundry.toml"
    try:
        if os.environ.get("FOUNDRY_PROFILE") or not theirs.is_file() or (mine and mine.resolve() == theirs.resolve()):
            return None
        doc = tomllib.loads(theirs.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    out = {}
    for key in WALL_KEYS:
        sec, name = key.split(".")
        v = (doc.get(sec) or {}).get(name) if isinstance(doc.get(sec), dict) else None
        out[key] = v if v is not None else fp.DEFAULTS.get(sec, {}).get(name, [])
    return out


def build_size(path, most=50_000, secs=2.0):
    """(bytes, whole) of the files under `path`, no link followed. whole is False, and the size a floor, when the walk
    stopped after `most` entries or `secs` seconds, or a folder could not be read."""
    size, seen, whole, stop, todo = 0, 0, True, time.monotonic() + secs, [path]
    while todo:
        try:
            with os.scandir(todo.pop()) as entries:
                for e in entries:
                    seen += 1
                    if seen > most or time.monotonic() > stop:
                        return size, False
                    if e.is_dir(follow_symlinks=False) and not getattr(e, "is_junction", bool)():  # 3.12+, Windows
                        todo.append(e.path)
                    elif e.is_file(follow_symlinks=False):
                        size += e.stat(follow_symlinks=False).st_size
        except OSError:
            whole = False
    return size, whole


def build_line(facts, **limits):
    """what handin says of the build output (the profile's git.build_dirs) in the badge's own worktree; '' when there
    is none. A folder that is a link, or that lies outside the worktree, is left out: it is not this badge's to clear."""
    said, top = [], Path(facts["worktree"])
    for rel in prof().get("git.build_dirs") or []:
        rel = str(rel).replace("\\", "/").strip("/")
        path = top / rel
        if not rel or ".." in Path(rel).parts or facts["in_main"] or not path.is_dir() or path.resolve() != top.resolve() / rel:
            continue
        size, whole = build_size(path, **limits)
        said.append(f"{path.as_posix()} holds {'' if whole else 'at least '}{size / 1e6:,.1f} MB")
    return ("build output: " + "; ".join(said) + ". Once the review is in, remove it (a temp whose run has ended: the "
            "manager does); handin deletes nothing") if said else ""


def keep_earlier_handin(out, mark, body, findings=False):
    """when handins/<id>.md is a READY hand-in with a report other than `body`, move it to the next free
    <id>.<n>.md and return that path. A NOT READY one, or a re-run with the same report (or none), is overwritten,
    and None is returned (each fix-and-rerun must not leave another file). `findings`: this run brings findings other
    than those kept with it, which is a new round whatever the report says."""
    if not (body or findings) or not out.is_file():
        return None
    old = out.read_text(encoding="utf-8", errors="replace")
    was = old.split(mark, 1)[1].strip() if mark in old else ""
    if not findings and (not was or was == body.strip()) or not old.split("\n", 1)[0].rstrip().endswith(": READY"):
        return None
    n = 1
    while out.with_name(f"{out.stem}.{n}.md").exists():
        n += 1
    dest = out.with_name(f"{out.stem}.{n}.md")
    for _ in range(50):
        try:
            out.replace(dest)
            return dest
        except PermissionError:  # some systems will not move a file a reader has open this instant
            time.sleep(0.05)
    out.replace(dest)
    return dest


def read_findings(f, name):
    """(problems, facts) of a findings file (findings.py): each fault as one PROBLEM text under `name`, and the count
    by severity and by mark, as the clock event keeps it."""
    import findings
    rows, wrong = findings.load_findings(f)
    bad = [f"the findings file {name} does not read: {x.removeprefix(Path(f).as_posix() + ': ')}" for x in wrong[:10]]
    if len(wrong) > 10:
        bad.append(f"the findings file {name}: {len(wrong) - 10} more like these (`{tool('findings.py')} check {name}`)")
    return bad, {"n": len(rows), **{k: sum(r["severity"] == k for r in rows) for k in findings.SEVERITY},
                 **{k: sum(r["mark"] == k for r in rows) for k in findings.MARK}, **({"problems": len(wrong)} if wrong else {})}


def findings_text(f):
    """"3 (high 1, med 2, low 0; R 2, X 0, S 1)": a hand-in's findings as its file and its print name them."""
    part = lambda keys: ", ".join(f"{k} {f[k]}" for k in keys)
    return (f"{f['n']} ({part(('high', 'med', 'low'))}; {part(('R', 'X', 'S'))})"
            + (f", and {f['problems']} problem(s) in the file" if f.get("problems") else ""))


def cmd_handin(a, d, now):
    key = load_key(d)
    roster = read_roster(d)
    rec = verify_line(key, roster, a.badge)
    c = crew(d, now)
    commits = [x.strip() for x in (a.commits or "").split(",") if x.strip()]
    # a check the manager runs for an employee (--by) is logged under the manager, as amend is, so it
    # does not count as the employee being heard
    by = manager_of(key, roster, a.by, c)["id"] if a.by else None
    files = a.file or []
    if len(files) > 1:
        raise Refused(f"--file was given {len(files)} times ({', '.join(files)}): a hand-in holds one report. Put them in one "
                      "file, or name the others in it")
    a.file = files[0] if files else None
    text = getattr(a, "text", None)
    if text is not None and not text.strip():
        raise Refused("--text is empty: give the report's text, or leave --text out")
    if a.file and text is not None:
        raise Refused("give the report as --file or as --text, not both")
    if a.file and not Path(a.file).is_file():
        raise Refused(f"--file {a.file!r}: no such file" + (" (a hire that cannot write one passes its report with --text)"))
    found = None
    if a.findings is not None:
        try:
            found = Path(a.findings).read_bytes()
        except OSError as e:
            raise Refused(f"--findings {a.findings!r} cannot be read ({type(e).__name__}): name the file with your findings "
                          "(`[]` in it when there are none)") from None
    base = a.base or main_branch()
    run = rec["kind"] == "WORKFLOW"  # a report and no branch: nothing of git's is looked at
    if run and commits:
        raise Refused(f"--commits: {rec['id']} is a workflow and commits nothing. Hand in its report without it; a fix it "
                      "found is a builder's or a fixer's badge")
    bad, warn, facts = ([], [], {"commits": [], "files": [], "tip": "", "branch": "", "worktree": ""}) if run else \
        handin_checks(rec, Path(a.repo) if a.repo else Path.cwd(), base, commits, c,
                      report=[x for x in (a.file, a.findings) if x])
    out = d / "handins" / f"{rec['id']}.md"
    mark = "## The employee's report"
    body = ""
    if a.file:
        body = Path(a.file).read_text(encoding="utf-8", errors="replace")
    elif text is not None:  # the report given as text is written by the tool, with LF line ends
        body = text.replace("\r\n", "\n").replace("\r", "\n")
    elif out.is_file():  # a re-run without --file keeps the report an earlier run filed
        old = out.read_text(encoding="utf-8", errors="replace")
        body = old.split(mark, 1)[1].strip() if mark in old else ""
    # the findings are kept as they were given, a file that does not read too: a re-run without --findings reads the
    # kept file again, so a fault in it stays a PROBLEM until a good file is handed in. An earlier round's go with it
    beside = out.with_name(f"{rec['id']}.findings.json")
    # a second round's report or findings never overwrite the first's
    kept = keep_earlier_handin(out, mark, body, found is not None and beside.is_file() and beside.read_bytes() != found)
    if kept and beside.is_file():
        fp.replace_file(beside, kept.with_name(f"{kept.stem}.findings.json"))
    if found is not None:
        beside.parent.mkdir(parents=True, exist_ok=True)
        replace_bytes(beside, found)
    ff = None
    if beside.is_file():
        wrong, ff = read_findings(beside, a.findings if found is not None else beside.as_posix())
        bad += wrong
    if run:
        w_bad, w_warn = workflow_handin(rec, body, c)
        bad, warn = bad + w_bad, warn + w_warn
    said = claims_handin(body, Path(facts["worktree"]) if facts.get("worktree") else main_checkout(), run)
    bad, warn = bad + said["bad"], warn + said["warn"]
    verdict = "READY" if not bad else "NOT READY"
    lines = [f"# Hand-in {rec['id']} {rec['name']} ({title_text(rec)}): {verdict}",
             "",
             f"- checked {local(now):%Y-%m-%d %H:%M %Z} by `office.py handin`{' (run by ' + by + ')' if by else ''}: "
             f"{len(bad)} problem(s), {len(warn)} warning(s)",
             *([f"- workflow: hired for {workflow_text(rec)}; host {host_words(rec)}",
                "- no branch and no commits: the report was checked, and no worktree was looked at"] if run else [
             f"- worktree: {facts['worktree']}" + (" (the main checkout)" if facts["in_main"] else ""),
             f"- branch: {facts['branch']} at {facts['tip']}" + (f", forked from {base} at {facts['base']}" if facts.get("base") else ""),
             f"- commits ({len(facts['commits'])}): {', '.join(facts['commits']) or 'none'}",
             f"- files changed ({len(facts['files'])}): {', '.join(facts['files'][:40]) or 'none'}" + (" …" if len(facts["files"]) > 40 else "")]),
             f"- job: {rec.get('job', '')}",
             f"- done when: {rec.get('done_when') or '(none given)'}"]
    if "handin_check" in facts:
        lines.append(f"- the project's hand-in check (`{prof().get('measure.handin_check')}`): {facts['handin_check']}")
    if facts.get("limit"):
        lines.append("- net lines against the brief's limit: " + ", ".join(f"{k} {v}" for k, v in facts["limit"].items()))
    if ff:
        lines.append(f"- findings: {findings_text(ff)}, kept as {beside.name}")
    lines += said["lines"]
    built = "" if run else build_line(facts)
    lines += [f"- PROBLEM: {x}" for x in bad] + [f"- warning: {x}" for x in warn] + ([f"- {built}"] if built else [])
    if body:
        lines += ["", mark, "", body.rstrip()]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    with locked(d):
        append_event(d, {"at": now, "id": by or rec["id"], "ev": "handin", "ok": not bad, "tip": facts["tip"],
                         "branch": facts["branch"], "worktree": facts["worktree"], "report": bool(body),
                         "problems": len(bad), "warnings": len(warn), **({"findings": ff} if ff else {}),
                         **({"for": rec["id"]} if by else {})})
    print(f"hand-in check for {rec['id']}: {verdict} ({len(bad)} problem(s), {len(warn)} warning(s))")
    if not run:
        print(f"  {facts['branch']} at {facts['tip']} in {facts['worktree']}; {len(facts['commits'])} commit(s), {len(facts['files'])} file(s)")
    for x in bad:
        print(f"  PROBLEM  {x}")
    for x in warn:
        print(f"  warning  {x}")
    if built:
        print(f"  {built}")
    if ff:
        print(f"  findings: {findings_text(ff)}; kept as {beside.as_posix()}"
              + ("" if found is not None else "  (given in an earlier run)"))
    if said["lines"]:
        print("  " + said["lines"][0][2:])
    print(f"  written: {out.as_posix()}" + ("" if a.file or text is not None else
                                             "  (the report an earlier run filed is kept)" if body else
                                             "  (no --file or --text: the check only; pass your report with one)"))
    if kept:
        print(f"  the earlier hand-in, with another report, is kept as {kept.as_posix()}")
    if run:
        print("  give the report and run it again" if bad else
              f"  then: `{tool('board.py')} usage <percent> --badge {rec['id']} --when after`, and clock-out --result …")
    else:
        new = [s for s in facts["commits"] if s not in facts.get("copies", ())]  # a copy on the main branch is not merged twice
        print("  fix the problems and run it again; then clock out with the same commits" if bad else
              f"  then: clock-out --result … --commits {','.join(new) or '<none>'}")
    if not bad and rec.get("role") == "BUILDER" and rec.get("kind") != "TEMP":  # a temp has one go
        print("  clock out now: a fix round after the review comes under a new badge. Stay on the clock only when your brief's "
              "job says to wait")
    return 1 if bad else 0


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def reviews_since(rec, since, cwd=None, ref=None):
    """(the keys, [(path, keys it names)]) for the files under the profile's reviews folder that `ref` (the main
    branch) gained after `since` (a clock-in) and that name the badge's lane or a milestone (M1, by the profile's
    roadmap.milestone_id) its job or done-when names; (keys, None) when git cannot say."""
    ref = ref or main_branch()
    text = f"{rec.get('job', '')} {rec.get('done_when', '')}"
    try:
        stones = re.findall(r"\b(?:" + str(prof().get("roadmap.milestone_id") or r"M\d+") + r")\b", text)
    except re.error:
        stones = re.findall(r"\bM\d+\b", text)
    keys = sorted({k for k in [rec.get("lane") or ""] + stones if k})
    if not keys:
        return keys, []
    when = dt.datetime.fromtimestamp(since, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rc, c0 = git(["rev-list", "-1", "--first-parent", f"--before={when}", ref], cwd)
    if rc != 0:
        return keys, None
    rc, names = git(["diff", "--name-only", "--diff-filter=AM", c0.strip() or EMPTY_TREE, ref, "--",
                     prof().rel("reviews").strip("/")], cwd)
    if rc != 0:
        return keys, None
    hits = []
    for p in [x.strip() for x in names.splitlines() if x.strip()]:
        _, body = git(["show", f"{ref}:{p}"], cwd)
        named = [k for k in keys if re.search(rf"(?<![A-Za-z0-9]){re.escape(k)}(?!\d)", body)]
        if named:
            hits.append((p, named))
    return keys, hits


if __name__ == "__main__":
    sys.exit(part_main("office_handin.py", __doc__))
