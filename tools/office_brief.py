#!/usr/bin/env python3
"""What a badge is hired on and told: the titles' cards and models, the file patterns a badge owns and the warnings
about them, a grader's lane files, the Tests line, the base check, and the brief itself, a workflow's too.

A part of office.py, not a command.
"""
import contextlib
import os
import re
import sys
from fractions import Fraction
from pathlib import Path

import foundry_profile as fp
from office_core import (
    KINDS, REFUSAL_LINE, ROLES, TOP, Refused, _num, ago, crew, git, has_resource, headcount, hhmm, main_branch,
    main_checkout, named_main_branch, need_resource, now_ts, office_dir, part_main, prof, read_roster, res_name,
    tool)

# --- titles: the card a badge is hired on ---
# A title is a card: the role its badge carries, the kinds it may be hired as, whether it must be independent of
# the build, and one line each for what it does, what it may write and what it hands in. Seven are built in; a
# project adds or changes cards in the profile ([titles.<name>] with like = "<built-in>" plus any field).
# {reviews}, {research} and {grader_owned} in a card's text are filled in from the profile when it is printed.

_WRITES_OWN = "the files its badge owns, in its own worktree or on its own branch"
TITLE_CARDS = {
    "builder": {"role": "BUILDER", "kinds": ["session", "temp"], "independent": False,
                "does": "builds what the job names, with the tests that show it works",
                "may_write": _WRITES_OWN,
                "hands_in": "its commits, the tests it ran with their results, and a report through handin"},
    "fixer": {"role": "BUILDER", "kinds": ["session", "temp"], "independent": False,
              "does": "fixes one filed failure: reproduces it, fixes the cause, and shows the test that now passes",
              "may_write": _WRITES_OWN,
              "hands_in": "its commits, the failure's id, and the test that failed before and passes now"},
    "grader": {"role": "GRADER", "kinds": ["session"], "independent": True,
               "does": "grades one lane, independent of the build: writes the lane's measure before the run and reads "
                       "the verdict the grader's code prints",
               "may_write": "only the measure's files ({grader_owned})",
               "hands_in": "the pinned measure and the verdict word, quoted from the grader's output"},
    "reviewer": {"role": "REVIEWER", "kinds": ["session", "temp", "workflow"], "independent": True,
                 "does": "reads a change or a plan it had no part in and says GO or NO-GO, its findings ranked by severity",
                 "may_write": "its review file only (under {reviews}/)",
                 "hands_in": "the review file: each finding with its file and line"},
    "scout": {"role": "SCOUT", "kinds": ["temp", "session", "workflow"], "independent": False,
              "does": "reads and reports: research, a survey, a question answered with its sources",
              "may_write": "its report file only (under {research}/)",
              "hands_in": "the report file"},
    "triager": {"role": "SCOUT", "kinds": ["temp", "session", "workflow"], "independent": False,
                "does": "sorts failure reports: reproduces each, names the cause or the next check, and drafts its "
                        "failure entry",
                "may_write": "its report file only (under {research}/)",
                "hands_in": "one entry per report: the report's id, the cause, an owner and a plan"},
    "cleaner": {"role": "SCOUT", "kinds": ["temp", "session"], "independent": False,
                "does": "cleans up at a shift's end: worktrees and branches already merged, leftovers on the shared "
                        "resource",
                "may_write": "nothing in the tree; it removes only what its brief lists",
                "hands_in": "the list of what it removed and what it left, each with the reason"},
}
CARD_TEXTS = ("does", "may_write", "hands_in")


def title_cards():
    """{title: card} in force: the built-in cards, then the profile's [titles.<name>] over them. A profile card
    starts from the built-in its `like` names (its own name when that is a built-in) and replaces any of role, kinds,
    does, may_write, hands_in, independent. A card the profile wrote wrongly keeps a `problem` text, and hire
    refuses that title with it."""
    cards = {k: {**v, "kinds": list(v["kinds"])} for k, v in TITLE_CARDS.items()}
    table = prof().get("titles") or {}
    for name, t in (table.items() if isinstance(table, dict) else []):
        name = str(name).strip().lower()
        if not isinstance(t, dict):
            cards[name] = {**cards.get(name, {}), "problem": f"[titles.{name}] is not a table"}
            continue
        like = str(t.get("like") or (name if name in TITLE_CARDS else "")).strip().lower()
        if like and like not in TITLE_CARDS:
            cards[name] = {"problem": f"[titles.{name}] like = {like!r} names no built-in card "
                                      f"({', '.join(TITLE_CARDS)})"}
            continue
        base = TITLE_CARDS.get(like)
        card = ({**base, "kinds": list(base["kinds"])} if base else
                {"role": "", "kinds": ["session", "temp"], "independent": False, "does": "", "may_write": "", "hands_in": ""})
        if like and like != name:
            card["like"] = like
        problems = []
        if "role" in t:
            card["role"] = str(t["role"]).strip().upper()
        if card["role"] not in ROLES or card["role"] in TOP:
            problems.append(f"role {card['role'] or '(none)'!r} is not one of "
                            f"{', '.join(r for r in ROLES if r not in TOP)} (give `like` or `role`)")
        if "kinds" in t:
            raw = t["kinds"] if isinstance(t["kinds"], list) else re.split(r"[,\s]+", str(t["kinds"]))
            kinds = [str(k).strip().lower() for k in raw if str(k).strip()]
            if not kinds or any(k.upper() not in KINDS for k in kinds):
                problems.append(f"kinds {t['kinds']!r}: a list of session, temp, workflow")
            else:
                card["kinds"] = kinds
        for k in CARD_TEXTS:
            if k in t:
                card[k] = str(t[k]).strip()
        if "independent" in t:
            if isinstance(t["independent"], bool):
                card["independent"] = t["independent"]
            else:
                problems.append(f"independent {t['independent']!r}: true or false")
        if problems:
            card["problem"] = f"[titles.{name}]: " + "; ".join(problems)
        cards[name] = card
    return cards


def title_of(rec):
    """A badge's title: the one it was hired on, else its role's own card (a badge from before titles)."""
    return str(rec.get("title") or rec.get("role", "")).lower()


def title_text(rec):
    """The title as the roster prints it: `fixer (builder)`, or the role alone when the title is the role's own."""
    t, role = title_of(rec), str(rec.get("role", "")).lower()
    return role if t == role else f"{t} ({role})"


def card_lines(rec):
    """The brief's "Your card (title)" block, or [] for a badge whose title has no card (the founder, the manager)."""
    title = title_of(rec)
    card = title_cards().get(title)
    if not card or card.get("problem"):
        return []
    p = prof()
    fill = {"{reviews}": p.rel("reviews").strip("/"), "{research}": p.rel("research").strip("/"),
            "{grader_owned}": ", ".join(str(x) for x in (p.get("measure.grader_owned") or [])) or "none listed"}

    def text(k):
        s = card.get(k) or "(the card does not say)"
        for a, b in fill.items():
            s = s.replace(a, b)
        return s
    head = f"Your card ({title}): role {card['role'].lower()}; hired as {' or '.join(card['kinds'])}"
    if card.get("independent"):
        head += "; independent: you had no part in what you judge, and you take no word of its author for a result"
    return [head, f"    Does: {text('does')}", f"    May write: {text('may_write')}", f"    Hands in: {text('hands_in')}"]


def flagged_of(title):
    """The profile's [flagged.<title>] ({"model": ..., "trailer": ...}) with its values as stripped text, or None.
    Work under a flagged title is built on the model named there, and every commit of it ends with the trailer, so a
    reviewer finds each one for an in-depth review."""
    f = prof().get("flagged") or {}
    t = f.get(title) if isinstance(f, dict) else None
    if not isinstance(t, dict):
        return None
    return {"model": str(t.get("model") or "").strip(), "trailer": str(t.get("trailer") or "").strip()}


def other_trailer(message, trailer):
    """The line of a commit's message that names another model than the flagged `trailer` does (the same key, another
    value), or '' when there is none. The trailer in other letters is a slip of the pen, not another model."""
    key = re.match(r"([A-Za-z0-9][A-Za-z0-9-]*)\s*:", trailer)
    lines = [ln.strip() for ln in message.splitlines()]
    return next((ln for ln in reversed(lines) if key and ln.casefold() != trailer.casefold()
                 and re.match(re.escape(key.group(1)) + r"\s*:\s*\S", ln, re.I)), "")


def model_of(rec):
    """(model id, where it comes from) for a badge, or ('', ''): the hire's own --model, else [flagged.<title>]'s
    model, else the profile's [models] by title, then by role."""
    if rec.get("model"):
        return str(rec["model"]), "hire --model"
    title, role = title_of(rec), str(rec.get("role", ""))
    fl = flagged_of(title)
    if fl and fl["model"]:
        return fl["model"], f"[flagged.{title}]"
    models = prof().get("models") or {}
    for k in (title, role.lower(), role.upper()):
        if isinstance(models, dict) and models.get(k):
            return str(models[k]).strip(), f"[models] {k}"
    return "", ""


def model_lines(rec):
    """The brief's Model line, and the trailer line of a flagged title."""
    out = []
    model, _ = model_of(rec)
    if model:
        out.append(f"Model: {model} (the manager sets the session to it; say in your first progress note which model "
                   "you run on)")
    fl = flagged_of(title_of(rec))
    if fl and fl["trailer"]:
        out.append(f"Every commit of yours ends with the trailer: {fl['trailer']}. Your commits get an in-depth review.")
    return out


def effort_of(rec):
    """(effort level, where it comes from) for a badge, or ('', ''): the profile's [effort] by title, then by role, as
    [models] is read. The profile's own check has refused every level it does not know."""
    table = prof().get("effort") or {}
    title, role = title_of(rec), str(rec.get("role", ""))
    for k in (title, role.lower(), role.upper()):
        if isinstance(table, dict) and table.get(k):
            return str(table[k]).strip(), f"[effort] {k}"
    return "", ""


def effort_lines(rec):
    """The brief's Effort line; none when the profile names no level for the title or the role."""
    level, _ = effort_of(rec)
    return [f"Effort: {level} (the profile's level for this title: the manager starts you at it, or asks the user to open "
            "the session at it; no tool sets it)"] if level else []


def push_text():
    """The brief's push rule, by the profile's git.push: false (the default) is no push at all."""
    v = prof().get("git.push", False)
    on = v.strip().lower() in ("1", "true", "yes", "on") if isinstance(v, str) else bool(v)
    return "push only your own branch, never the main branch" if on else "no push"


# --- the files a badge owns, and what is said about them ---

RQ = "rq"  # a badge's seat when it reaches the shared resource through rq.py run --id <badge> (any seat; many share it)


def seat_arg(a):
    """hire's or amend's seat: --rq (through the queue) or --seat NAME; '' when neither is given."""
    rq, seat = getattr(a, "rq", False), getattr(a, "seat", None)
    if rq and seat:
        raise Refused("--rq and --seat: give one")
    if rq or seat:
        need_resource("--rq" if rq else "--seat")
    return RQ if rq else (seat or "")


def files_warnings(files, base=None):
    """A --files pattern that matches nothing and whose folder does not exist is probably a wrong path (src/core/**
    when the folder is src/app/core). A new file in an existing folder is fine."""
    base = Path(base) if base else main_checkout()
    out = []
    for pat in [p.strip() for p in re.split(r"[,;]", files or "") if p.strip()]:
        pat = pat.split(" (")[0].strip().strip("`'\"")  # "docs/x.md (new)": the path only
        # free text ("the review file only") and absolute paths are not checked
        if not pat or re.search(r"\s", pat) or "/" not in pat or pat.startswith("/") or re.match(r"^[A-Za-z]:", pat):
            continue
        fixed = []
        for part in pat.split("/"):
            if any(ch in part for ch in "*?["):
                break
            fixed.append(part)
        whole = len(fixed) == len(pat.split("/"))
        folder = base.joinpath(*fixed[:-1]) if whole else base.joinpath(*fixed)
        if folder.is_dir():
            continue  # the folder exists: a new file in it, or a pattern under it; no tree walk
        at = folder.relative_to(base).as_posix() + "/"
        if any(at.startswith(prof().rel(k).strip("/") + "/") for k in ("reviews", "research")):
            continue  # the profile names it for reports: the first review or research job makes it
        if not folder.is_dir():
            out.append(f"--files {pat!r} matches no file and {folder.relative_to(base).as_posix() or '.'}/ does not "
                       "exist in the main checkout: check the path (amend --set-files replaces the list)")
    return out


def vendored_files(base=None):
    """The repo paths of the files the profile's measure.vendored_paths names: files copied from elsewhere that are
    never edited in place. A glob is filled in from `base` (the main checkout); a folder stands for every file under
    it; a plain path is taken as written."""
    base = Path(base) if base else main_checkout()
    out = []
    globs = prof().get("measure.vendored_paths", []) or []
    for g in globs if isinstance(globs, list) else [globs]:
        g = str(g).replace("\\", "/").strip().strip("/")
        if not g or g.startswith("..") or re.match(r"^[A-Za-z]:", g):
            continue
        try:
            if any(ch in g for ch in "*?["):
                out += sorted(p.relative_to(base).as_posix() for p in base.glob(g) if p.is_file())
            elif (base / g).is_dir():
                out += sorted(p.relative_to(base).as_posix() for p in (base / g).rglob("*") if p.is_file())
            else:
                out.append(g)
        except (OSError, ValueError):
            continue
    return list(dict.fromkeys(out))


def vendored_hits(files, base=None):
    """The vendored paths a --files list covers."""
    pats, _ = owned_patterns(files)
    return [v for v in (vendored_files(base) if pats else []) if owns(pats, v)]


def vendored_warnings(files, base=None):
    """A --files list that covers a vendored file. A warning, not a refusal: the manager re-vendors on purpose now
    and then, and a broad pattern (lib/**) is fine as long as the employee is told."""
    hits = vendored_hits(files, base)
    if not hits:
        return []
    return [f"--files covers {', '.join(hits)}, vendored (measure.vendored_paths): it is not edited in place; a new "
            "version is copied in whole. Drop it from --files, or say in the job that this is a re-vendoring"]


def report_path_re():
    """A file under the profile's reviews or research folder, as a brief names it."""
    p = prof()
    return re.compile("(?:" + "|".join(re.escape(p.rel(k).strip("/")) for k in ("reviews", "research"))
                      + r")/[^\s`'\",;()<>\[\]]+")


def report_path_warnings(files, *texts):
    """A brief or done-when that names a reviews or research file which --files does not own: the employee commits
    the report the brief names and handin refuses it as outside the badge. A warning, not a refusal: the manager
    fixes --files (amend --add-files)."""
    pats, _ = owned_patterns(files)
    seen, out = set(), []
    for text in texts:
        for m in report_path_re().finditer(text or ""):
            path = m.group(0).rstrip(".:!?")
            if path.endswith("/") or path in seen:
                continue  # a folder named in passing is not a file the employee commits
            seen.add(path)
            if not owns(pats, path):
                out.append(f"the brief names {path}, which --files does not own: handin will refuse that report as "
                           "outside the badge. Add it to --files (amend --add-files), or fix the name in the brief")
    return out


HARNESS_PATHS = (".claude/settings.json", ".claude/hooks/")
HARNESS_BRIEF = ("deliver the .claude change as a patch file outside the tree, not a commit; the manager moves it to "
                 "a bench")


def harness_hits(files):
    """The harness-config paths (.claude/settings.json, .claude/hooks/) a --files list covers. Each hooks path is
    probed (a made-up probe.py, every real file under .claude/hooks/ listed now, and the file a pattern names, so
    `.claude/*/guard.py` warns). Some file systems ignore case, so patterns and probes are compared lower-cased, and
    an absolute or loose entry is read from its `/.claude/` on."""
    pats, loose = owned_patterns(files)
    pats = [p.lower() for p in pats]
    for raw in loose:  # "D:/repo/.claude/hooks/x.py", which owned_patterns keeps as free text
        low = raw.strip().strip("`'\"").replace("\\", "/").lower()
        i = low.find("/.claude/")
        if i >= 0 or low.endswith("/.claude"):
            pats.append(low[i + 1:].rstrip("/") if i >= 0 else ".claude")
    hooks = prof().root / ".claude" / "hooks"
    real = sorted(".claude/hooks/" + f.relative_to(hooks).as_posix().lower()
                  for f in (hooks.rglob("*") if hooks.is_dir() else []) if f.is_file())
    named = []
    for p in pats:  # the file a glob names, its wildcards filled in: `.claude/*/guard.py` probes hooks/guard.py
        last = re.sub(r"\[[^\]]*\]", "x", p.rsplit("/", 1)[-1]).replace("*", "probe").replace("?", "x")
        if last and last not in (".", ".."):
            named.append(".claude/hooks/" + last)
    hits = []
    for h in HARNESS_PATHS:
        probes = [h + "probe.py", *real, *named] if h.endswith("/") else [h]
        if any(owns(pats, pr) for pr in probes) or (h.endswith("/") and any(p.startswith(h) for p in pats)):
            hits.append(h.rstrip("/"))
    return hits


def harness_warnings(files, kind):
    """A TEMP badge whose --files names .claude/hooks/ or .claude/settings.json. Such a change needs the user's
    approval typed in the employee's own session, and a temp has no box the user types in. A warning, not a refusal:
    the temp may still draft the change as a patch."""
    hits = harness_hits(files) if str(kind).upper() == "TEMP" else []
    if not hits:
        return []
    return [f"--files names {', '.join(hits)} on a TEMP badge: a harness-config change needs the user's approval "
            "typed in the employee's own session, which a temp lacks. The brief tells it to " + HARNESS_BRIEF
            + "; hire a session (a bench) for the commit"]


class FilesRefused(Refused):
    """A --files pattern under a folder that does not exist (exit 2, not 3)."""
    code = 2


def spaced_paths(files):
    """The entries of a --files text that read as several paths with spaces between them ("src/a.py src/b.py"):
    the list is separated by commas, and such an entry is free text to the hand-in check, which then checks no
    file against it."""
    out = []
    text = re.sub(r"\s\([^)]*\)", "", files or "")
    for raw in [p.strip() for p in re.split(r"[,;](?![^{]*\})", text) if p.strip()]:
        words = raw.strip("`'\"").split()
        if len(words) > 1 and all(re.search(r"[/*]|\.\w+$", w) for w in words):
            out.append(raw)
    return out


def unchecked_files(files, base=None):
    """The entries of a --files text the hand-in check cannot check a file against (owned_patterns' second list)."""
    return owned_patterns(files, Path(base) if base else main_checkout())[1]


def refuse_bad_files(files, force):
    """hire and amend refuse a pattern whose folder is missing, and an entry that reads as several paths separated
    by spaces, unless --force-files (a folder the job creates; a file name that holds a space)."""
    bad = files_warnings(files)
    bad += [f"--files entry {e!r} reads as several paths with spaces between them: separate them with commas "
            f"({', '.join(e.split())}), or the hand-in check can check no file against it" for e in spaced_paths(files)]
    if bad and not force:
        raise FilesRefused("; ".join(bad) + ". Fix the list, or pass --force-files if it is meant (a folder the job "
                           "creates, a name that holds a space)")
    return bad


def unchecked_note(files):
    """One line for hire and amend when a --files list holds entries handin cannot check, or None."""
    loose = unchecked_files(files)
    if not loose:
        return None
    pats = owned_patterns(files, main_checkout())[0]
    return (f"handin cannot check a file against {'; '.join(repr(x) for x in loose)} (free text, or a name that is "
            "not a path here)" + ("" if pats else ": the badge has no checkable file list at all, so handin will check no "
                                  "changed file against it") + ". Name paths or globs for every file the job may change")


LIMIT_SLACK = 20  # lines a badge may go past its brief's limit before handin calls it a PROBLEM


# --- workflows: many agents under one badge ---

def parse_tokens(text):
    """hire --budget as a whole number of tokens: 200k, 1.5M or a plain number. A Refused names what it takes."""
    m = re.fullmatch(r"([0-9]{1,12}(?:\.[0-9]{1,6})?)\s*([km]?)", str(text or "").strip().lower())
    # exact, not a float: 2.01 * 1000 is a hair under 2010 as a float and would read as no whole number
    n = Fraction(m.group(1)) * {"": 1, "k": 10**3, "m": 10**6}[m.group(2)] if m else 0
    if n < 1 or n != int(n):
        raise Refused(f"--budget {text!r}: the tokens the run may spend, as 200k, 1.5M or a whole number")
    return int(n)


def tokens_text(n):
    """A number of tokens as a person says it: 200k, 1.5M, 950."""
    n = _num(n)
    if n is None:
        return "not known"
    for size, word in ((1e6, "M"), (1e3, "k")):
        if n >= size and n % (size / 1000) == 0:
            return f"{n / size:.6g}{word}"
    return f"{n:.0f}"


def workflow_text(b):
    """What a workflow badge was hired for, in a few words; '' for any other badge."""
    if b.get("kind") != "WORKFLOW":
        return ""
    return (f"up to {_num(b.get('agents')) or 0:g} agents at once, {_num(b.get('total')) or 0:g} in the run, "
            f"budget {tokens_text(b.get('budget'))} tokens")


def workflow_brief(rec, mgr, state=None):
    """The brief of a workflow badge: for the session that starts the script, with the text every agent of it gets. What
    is the same for every run comes first and this run's own lines last."""
    p, cmd, board = prof(), tool(), tool("board.py")
    folder = f"<scratchpad>/{rec['id']}/"
    lines = [
        f"You start one workflow for {p.project}: a script that runs many agents under one badge. The badge and the job "
        "are at the end of this brief. Before the script starts, clock in with the command there.",
        "",
        "One badge, one line on the clock:",
        "- You, the session that starts the script, hold the badge: you clock in, post progress, hand in and clock out. "
        "The script's agents run no office command and no board command, and get no badge line.",
        "- Start it only where the user's own words allow a workflow and it can end inside the slot: it lives and dies with "
        "this session. If the harness refuses to start it, that is the answer: clock out as failed and tell the manager.",
        "- Write the agent count and the budget below into the script. At the budget it stops, and says what it left.",
        "",
        "What the script tells every agent (this text first and the same for all, its own question last):",
        "- Read only. A command that writes runs in a worktree of the agent's own, never in the main checkout.",
        "- Change no code, no roadmap, no road graph, no state, no gym file. Grade nothing, merge nothing, start no agent.",
        "- Return findings, each one JSON object: where (path:line, from the checkout's top), what, severity (high, med, "
        "low), mark (R when you made it happen, with the command in repro; S when you only read it; X when you looked "
        f"into it and it is not one), by (the badge id below). `{tool('findings.py')} merge` joins them.",
        "- Say what you did not look at. Nothing found is an answer; a guess is not a finding.",
        "",
        "What comes out is a finding, however many agents agree on it: never a grade and never a milestone, which moves on a "
        "counted run. Where the card below asks for GO or NO-GO, hand in the findings; the manager decides on them.",
        "",
        "The hand-in. It holds the findings, and these three lines, each on a line of its own:",
        "    Run: <the run's id, as the harness names it>",
        "    Agents: <how many ran> (<how many gave no answer, and which part each had>)",
        "    Not covered: <what nobody read or checked, and why; \"nothing\" when that is so>",
        "It has no branch and no commits, so the check reads the report only.",
        REFUSAL_LINE,
        "While a counted run is queued or a freeze is on, nothing in the main checkout may change, tracked or not.",
        f"Post progress at least every 30 min:  {cmd} progress --badge \"<the badge line>\" --pct N --eta 20m --note "
        "\"what the run is on\"",
        f"Log a hole or a failure of the process when you hit it:  {tool('journal.py')} add --badge \"<the badge line>\" "
        "--kind hole|failure|improvement --what \"...\" --fix \"<a draft fix>\"",
    ]
    known = [str(k) for k in ((state or {}).get("tooling_known") or []) if k]
    if known:
        lines.append("Known tooling bugs and their workarounds (state.tooling_known):")
        lines += [f"    - {k}" for k in known]
    lines += ["", f"This run: badge {rec['id']} ({rec['name']}, {title_text(rec)}), hired by the manager {mgr['id']}."]
    lines += card_lines(rec) + model_lines(rec) + effort_lines(rec)
    lines += [f"Agents: at most {_num(rec.get('agents')) or 0:g} at once and {_num(rec.get('total')) or 0:g} in the whole run.",
              f"Budget: {tokens_text(rec.get('budget'))} tokens for the whole run.",
              f"Job: {rec['job']}"]
    if rec.get("done_when"):
        lines.append(f"Done when: {rec['done_when']}")
    if rec.get("lane"):
        lines.append(f"Lane: {rec['lane']} (read about it; its verdict is its grader's)")
    if rec.get("files"):
        lines.append(f"Files: {rec['files']} (what the run reads, or where its report goes; no commit comes from this badge)")
    if rec.get("vmdir") == RQ:
        lines.append(f"{res_name()[:1].upper() + res_name()[1:]}: through the queue only, one job at a time for the whole run, "
                     f"`{tool('rq.py')} run --id {rec['id']} --job \"...\" --max {p.get('resource.default_max') or '30m'} -- <command>`")
    elif rec.get("vmdir"):
        lines.append(f"Seat: {p.get('resource.seat_env') or 'FOUNDRY_SEAT'}={rec['vmdir']} on {res_name()}, one command at a "
                     "time for the whole run")
    lines += [f"Approximate time: {ago(rec.get('eta_s') or 0)} from your clock-in.",
              manager_now_line(),
              "In this order:",
              f"    {board} usage <percent> --badge {rec['id']} --when before     (the week's usage, read in the app)",
              f"    {cmd} clock-in --badge \"{rec['line']}\"",
              f"    ... the script; keep each agent's answer as a file under {folder} ...",
              f"    {cmd} handin --badge \"<the badge line>\" --file {folder}report.md     (or --text \"...\")",
              f"    {board} usage <percent> --badge {rec['id']} --when after",
              f"    {cmd} clock-out --badge \"<the badge line>\" --result done|partial|failed --note \"...\"",
              "The two usage lines are the manager's to run, in the main checkout."]
    return "\n".join(lines)


def start_here(d, rec):
    """The file a session's brief is written to, so the user who opens the session pastes one line."""
    return Path(d) / "briefs" / f"{rec['id']}-start-here.md"


def write_start_here(d, rec, text):
    """Write the start-here file and return the line `hire` prints of it. Its first line names the project folder: a
    session opened in the parent folder loads none of the project's skills or settings. The badge is minted by now,
    so a file that cannot be written is said, and the hire stands."""
    f, root = start_here(d, rec), main_checkout().as_posix()
    try:
        fp.atomic_write(f, f"Project folder: {root} (open the session in this folder, not in the one above it)\n\n{text}\n")
    except OSError as e:
        return f"! start here: {f.as_posix()} could not be written ({e}); paste the brief below instead"
    return (f"start here: {f.as_posix()} (the brief below as a file; add your context to it, and a session the user opens in "
            f"{root} needs one line: \"Read {f.as_posix()} and do it.\")")


def manager_now_line(temp=False):
    """The manager and its session as the roster has them when the brief is printed, not the id the hiring manager
    pasted at hire, which goes stale at the next change of manager. A temp gets no word on messages: it can send none."""
    try:
        roster = read_roster(office_dir())
    except (OSError, ValueError):
        roster = {}
    mid = roster.get("manager")
    m = (roster.get("badges") or {}).get(mid) if mid else None
    now = now_ts()
    when = hhmm(now)
    if not m:
        return f"Manager at {when} (this print): none appointed in the roster" + (
            "." if temp else "; check office.py roster before you message one.")
    # the roster keeps the last appointed manager after it clocks out, so say its status
    try:
        status = next((b["status"] for b in crew(office_dir(), now)["badges"] if b["id"] == m["id"]), "unknown")
    except (OSError, ValueError, KeyError):
        status = "unknown"
    if status in ("OUT", "REVOKED"):
        return (f"Manager at {when} (this print, from the roster): none on the clock; the last appointed, {m['id']} "
                f"{m.get('name', '')} (session {m.get('session') or 'not recorded'}), is {status}." + ("" if temp else
                " Check office.py roster for the manager on the clock before you message one."))
    return (f"Manager at {when} (this print, from the roster): {m['id']} {m.get('name', '')} ({status}), session "
            f"{m.get('session') or 'not recorded'}." + (" You cannot message it: your final message is your hand-back." if temp
            else " A session id pasted with this brief may be older: check office.py roster before you message the manager."))


def branch_line():
    """The brief's one branch line."""
    p = prof()
    mb, pre = main_branch(), str(p.get("git.branch_prefix", "claude/"))
    wts = str(p.get("git.worktrees") or "").replace("\\", "/")
    # with no git.worktrees the command puts the worktree at ../<job>; the text says so
    where = ("" if wts else " The profile names no git.worktrees, so that command puts the worktree in ../<job>, a "
             "folder beside the main checkout, not inside it.")
    return (f"Branch: if your session starts in its own worktree{' (under ' + wts + ')' if wts else ''}, work on that "
            f"branch and report its name (a new one fast-forwarded to {mb} first; a fix round keeps its branch as it "
            f"is). Otherwise (a temp or a bench in the main checkout) make a worktree of your own for {pre}<job>, cut "
            f"from {mb} or from the sha the brief names (`git worktree add -b {pre}<job> {wts or '..'}/<job> {mb}`), "
            f"work only there, and leave the main checkout on {mb}: never switch its branch.{where} Never commit on "
            f"{mb}. `office.py me` prints the branch you are on.")


def base_check_lines(shas, ask_how="Ask the manager for the right sha before you start"):
    """where each commit of hire's --base-check stands against main_branch(), the branch the worktree is cut
    from, read when the brief is printed. Only merge-base's exit 0 says present. rev-parse exits 1 for a commit git does
    not know; any other failure is NOT CHECKED. rev-parse also takes a branch or tag with a hex name: its sha gives it away."""
    mb, top, out, dead = main_branch(), main_checkout(), [], False

    def ask(*args):  # after the first timeout (None) git is asked nothing more
        nonlocal dead
        rc, said = (None, "") if dead else git(args, top, timeout=10)
        dead = dead or rc is None
        return rc, said.strip()
    for s in shas:
        rc, sha = ask("rev-parse", "-q", "--verify", s + "^{commit}") if re.fullmatch(r"[0-9a-fA-F]{4,64}", s) else (1, "")
        if rc == 1 or rc == 0 and not sha.startswith(s.lower()):
            out.append(f"{s}: UNKNOWN, git finds no one commit with this sha. {ask_how}.")
            continue
        rc = ask("merge-base", "--is-ancestor", sha, mb)[0] if rc == 0 else None
        if rc == 0:
            out.append(f"{s}: on {mb}.")
        elif rc == 1:
            rc, refs = ask("for-each-ref", "--contains", sha, "--format=%(refname:short)", "refs/heads", "refs/remotes")
            refs = refs.split()
            more = f" and {len(refs) - 5} more" if len(refs) > 5 else ""
            held = "held by " + (', '.join(refs[:5]) + more or 'no branch') if rc == 0 else "its branches NOT CHECKED, git failed"
            out.append(f"{s}: MISSING from {mb}; {held}. Merge {s} into your "
                       "branch first, before any other work.")
        else:
            out.append(f"{s}: NOT CHECKED, git could not compare it with {mb}. Check it yourself before you start.")
    return [f"Base check against the main branch {mb} as it was at {hhmm(now_ts())} (this print); your own worktree may "
            "differ:"] + [f"    - {x}" for x in out] if out else []


def scratch_line(rec):
    """the brief's one scratch line. Temps are subagents and share their session's scratchpad, so two temps
    writing loose there overwrite each other's files; a folder per badge id keeps them apart (.foundry/rules.md)."""
    where = ("the scratch folder your session gives you, which other temps share" if rec.get("kind") == "TEMP"
             else "your session's own scratchpad")
    return (f"Scratch: keep every scratch file in a folder of its own named for your badge id, under {where} "
            f"(<scratchpad>/{rec['id']}/), never loose and never in another badge's folder.")


@contextlib.contextmanager
def env_without(keys):
    """the environment without the variables named, put back as they were on the way out, even when the body
    raises (the selftest runs some of its git calls without the GIT_* variables)."""
    saved = {k: os.environ.pop(k) for k in keys if k in os.environ}
    try:
        yield saved
    finally:
        for k in keys:
            os.environ.pop(k, None)
        os.environ.update(saved)


def branch_warning(root=None, shift=None):
    """a plain warning when the main checkout's branch is not the shift's branch (the profile's main_branch),
    naming both; None when they are equal or the branch cannot be read. It reads git only: it changes nothing and
    switches nothing. Silent when the profile names no main_branch (it cannot know the shift's branch);
    an unborn branch is named (symbolic-ref reads it before any commit); a detached HEAD is said as such."""
    shift = shift or named_main_branch()
    if not shift:
        return None
    root = Path(root) if root else main_checkout()
    rc, out = git(["symbolic-ref", "--short", "-q", "HEAD"], root, timeout=20)
    here = out.strip() if rc == 0 else ""
    detached = False
    if not here:  # detached (symbolic-ref exits 1), or not a repository (both fail: None)
        rc, out = git(["rev-parse", "--abbrev-ref", "HEAD"], root, timeout=20)
        here = out.strip() if rc == 0 else ""
        detached = here == "HEAD"
    if not here or (here == shift and not detached):
        return None
    if detached:
        return (f"WARNING: the main checkout ({root.as_posix()}) is on a detached HEAD (no branch), not the shift's "
                f"branch {shift}. A commit made there now belongs to no branch. Nothing was changed or switched: ask "
                f"the session that left it there to switch it back to {shift}, and work on other branches in "
                "worktrees of their own.")
    return (f"WARNING: the main checkout ({root.as_posix()}) is on {here}, not the shift's branch {shift}. A commit "
            f"made there now lands on {here}. Nothing was changed or switched: ask the session that switched it to "
            f"switch it back to {shift}, and work on other branches in worktrees of their own.")


JOURNAL_LINE = ("The journal is `journal.py add` (and `mine`) for you, nothing else: plan, carry, ready, approve and set "
                "are the manager's, and journal.py refuses them to you. Draft any plan text in your report, and the "
                "manager enters it.")
# The Foundry tools that have a selftest: a brief whose files touch one names it.
FOUNDRY_TOOLS = ("office.py", "rq.py", "board.py", "journal.py", "flow.py", "plan_flow.py", "lanes_for.py",
                 "foundry_profile.py", "gm.py")


def gym_rel():
    return prof().rel("gym").strip("/")


def no_selftest(path):
    """Files no selftest reads (docs, a gym contract): a brief that owns only these gets no selftest to run."""
    return bool(re.search(r"\.md$", path)) or path.startswith(gym_rel() + "/contracts/")


def lane_files(lane):
    """The lane's files, <gym>/lanes/<lane>_*.py (or <lane>.py), repo-relative; none when the gym folder is missing."""
    if not lane or not re.fullmatch(r"[A-Za-z0-9]+", lane):
        return []
    p = prof()
    lanes = p.gym("lanes")
    if not lanes.is_dir():
        return []
    return sorted(f.relative_to(p.root).as_posix() for f in
                  (list(lanes.glob(f"{lane.lower()}_*.py")) + list(lanes.glob(f"{lane.lower()}.py"))))


def lane_selftests(lane):
    """The lane files that run their own selftest when started with no argument: those that define `selftest` and have
    an `if __name__ == "__main__"` block. A file without the block defines its functions and exits 0, which reads as a
    pass; its selftest runs only inside the gym's own selftest (measure.selftest). A file with the block and no
    selftest is another program, such as the lane's collector."""
    out = []
    for rel in lane_files(lane):
        try:
            text = (prof().root / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if (re.search(r"^if __name__ == [\"']__main__[\"']\s*:", text, re.M)
                and re.search(r"^def selftest\s*\(", text, re.M)):
            out.append(rel)
    return out


def lane_table_rel():
    """The lane-inputs table lanes_for.py reads, repo-relative: <gym>/lane-inputs.toml."""
    return gym_rel() + "/lane-inputs.toml"


def lane_rows(root=None):
    """{lane: [paths]} from the gym's lane-inputs table ({} when it is missing or does not parse)."""
    try:
        import tomllib
        doc = tomllib.loads(((Path(root) if root else prof().root) / lane_table_rel()).read_text(encoding="utf-8"))
    except (ImportError, OSError, ValueError):
        return {}
    lanes = doc.get("lanes") if isinstance(doc.get("lanes"), dict) else {}
    return {str(k): [str(x) for x in (v.get("paths") or []) if isinstance(x, str)]
            for k, v in lanes.items() if isinstance(v, dict)}


def lane_collectors(lane, root=None):
    """The collectors a lane owns alone: <gym>/collect_<lane>.py and collect_<lane>_*.py (a new lane's, named by the convention, even before
    the file exists), and each <gym>/collect_*.py the lane's row in the lane-inputs table names that no other lane's row
    names. A collector several lanes share (collect_control_room.py) is no one lane's: it is left out, and the grader of
    one lane asks the manager before changing it."""
    g = gym_rel()
    rows = lane_rows(root)
    mine = [x for x in rows.get(lane, []) if re.fullmatch(re.escape(g) + r"/collect_[^/]*\.py", x)]
    alone = [x for x in mine if not any(x in v for k, v in rows.items() if k != lane)]
    # collect_<lane>.py and collect_<lane>_*.py, never collect_<lane>*.py, which would give GX1's grader
    # GX10's collector
    own = [f"{g}/collect_{lane.lower()}.py", f"{g}/collect_{lane.lower()}_*.py"]
    return own + sorted(x for x in alone if not owns(own, x))


def series_entry(lane):
    """The lane's series file as a grader's badge holds it: the empty one only, for its points are a run's record."""
    return f"{gym_rel()}/series/{lane}.json (empty as `lane add` writes it)"


def grader_lane_files(lane, root=None):
    """The files a grader hired with --lane owns, as --files text entries (each note in brackets is stripped by
    owned_patterns): the lane's contract, prereg, series file (`gym_init.py lane add` writes it empty) and lane file,
    its line in run.py's LANES, its row in the lane-inputs table, and its collectors. Patterns, not a listing, so a new
    lane's files are owned before they exist. Empty for a lane name that is not a plain word."""
    if not lane or not re.fullmatch(r"[A-Za-z0-9]+", lane):
        return []
    g, lo = gym_rel(), lane.lower()
    return ([f"{g}/contracts/{lane}-*", f"{g}/prereg/{lane}.json", series_entry(lane), f"{g}/lanes/{lo}_*.py", f"{g}/lanes/{lo}.py",
             f"{g}/run.py (its {lane} line in LANES only)", f"{lane_table_rel()} (its [lanes.{lane}] row only)"]
            + lane_collectors(lane, root))


def grader_walls(lane, root=None):
    """The lane's grader files that a builder or fixer hired on the same lane is refused at hand-in, whatever its
    badge's files say: all of grader_lane_files but the contract (the builder writes the lane's contract,
    references/builder.md) and the two shared files, which are checked line by line (lane_line_changes)."""
    shared = (gym_rel() + "/run.py", lane_table_rel())
    pats, _ = owned_patterns(", ".join(grader_lane_files(lane, root)))
    return [p for p in pats if p not in shared and "/contracts/" not in p]


def lane_line_owners(path, text):
    """For each line of a shared gym file, the lane it belongs to, or None. run.py: the lane a line gives in LANES (one
    lane per line, as run.py says). The lane-inputs table: the lane whose [lanes.<lane>] table (or a sub-table of it)
    the line lies in, header included; a line in any other table belongs to none."""
    lines = text.splitlines()
    if path.endswith("/run.py"):
        key = re.compile(r"^\s*(?:LANES\s*=\s*\{)?\s*[\"']([A-Za-z0-9]+)[\"']\s*:")
        return [(key.match(l).group(1) if key.match(l) else None) for l in lines]
    out, cur = [], None
    for l in lines:
        m = re.match(r"^\s*\[+\s*([^\]]+?)\s*\]+", l)
        if m:
            parts = m.group(1).replace('"', "").replace("'", "").split(".")
            cur = parts[1].strip() if len(parts) > 1 and parts[0].strip() == "lanes" else None
        out.append(cur)
    return out


def lane_line_changes(top, b, path, lane):
    """(the lane's own lines, other lines) that the branch at `top` changed in a shared gym file (run.py, the
    lane-inputs table) since it forked from `b`. A blank or bracket-only line, and a line removed and added again
    in the same lane's line or table with only a trailing comma or brace changed (a new last entry in LANES), count as
    neither. A line removed from one lane's table and added in another's counts on both sides (two lanes'
    rows swapped, or a row moved into another lane's table). (None, None) when git cannot say."""
    rc, mb = git(["merge-base", b, "HEAD"], top)
    if rc != 0 or not mb.split():
        return None, None
    mb = mb.split()[0]
    rc, diff = git(["diff", "-U0", "--no-renames", "--no-color", mb, "HEAD", "--", path], top)
    if rc != 0:
        return None, None

    def text(rev):
        rc_, out = git(["show", f"{rev}:{path}"], top)
        return out if rc_ == 0 else ""

    old_s, new_s = lane_line_owners(path, text(mb)), lane_line_owners(path, text("HEAD"))
    removed, added, o, n = [], [], 0, 0
    for l in diff.splitlines():
        m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", l)
        if m:
            o, n = int(m.group(1)), int(m.group(2))
        elif l.startswith("-") and not l.startswith("---"):
            removed.append((l[1:], old_s[o - 1] if 0 < o <= len(old_s) else None))
            o += 1
        elif l.startswith("+") and not l.startswith("+++"):
            added.append((l[1:], new_s[n - 1] if 0 < n <= len(new_s) else None))
            n += 1

    def norm(s):
        return s.strip().rstrip(",}] \t")

    # a line cancels against its twin on the other side only within the same lane's line or table, one for one
    gone = [(norm(t), who) for t, who in removed]
    come = [(norm(t), who) for t, who in added]
    mine, other = [], []
    for side, rows, opp in (("-", removed, list(come)), ("+", added, list(gone))):
        for t, who in rows:
            k = norm(t)
            if not k.strip("{}[]"):
                continue
            if (k, who) in opp:
                opp.remove((k, who))
                continue
            (mine if who == lane else other).append(f"{side}{t.strip()}")
    return mine, other


def tools_touched(pats):
    """The Foundry tools (repo paths) a list of owned patterns covers."""
    rel = prof().rel("tools").strip("/")
    here = Path(__file__).resolve().parent
    parts = {n: [f.name for f in here.glob(n[:-3] + "_*.py")] for n in ("office.py", "board.py")}  # tested through it
    return [f"{rel}/{n}" for n in FOUNDRY_TOOLS if any(owns(pats, f"{rel}/{x}") for x in (n, *parts.get(n, ())))]


def tests_lines(rec):
    """The brief's Tests line: the lane's own selftest, the selftest of each Foundry tool the badge's files touch, and
    the gym's selftest (measure.selftest) when a lane is named."""
    p = prof()
    pats, _ = owned_patterns(rec.get("files", ""))
    if pats and all(no_selftest(x) for x in pats):
        return ["Tests: none. Every file you own is docs or a gym contract, which no selftest reads: run none, and say "
                "so in the hand-in."]
    lane = rec.get("lane") or ""
    gym_cmd = str(p.get("measure.selftest") or "").strip() if lane else ""
    own = lane_selftests(lane)
    quiet = [f for f in lane_files(lane) if f not in own]
    steps, note = [], ""
    if own:
        steps.append("the lane's own selftest, " + ", ".join(f"`{p.py} {f}`" for f in own))
    elif quiet:  # started alone it exits 0 and prints nothing, which is no pass
        note = (f" {lane}'s lane file ({', '.join(quiet)}) has no `__main__` block that runs a selftest, so "
                "started alone it tests nothing: its selftest runs only inside the gym's own selftest.")
    # a project's copy of the tools has no cases to run; flow.py and plan_flow.py check the project's own files anywhere
    tools = [t for t in tools_touched(pats) if Path(t).name in ("flow.py", "plan_flow.py") or fp.selftest_file(t).is_file()]
    if tools:
        steps.append("the selftest of each crew tool you touch, " + ", ".join(f"`{p.py} {t} selftest`" for t in tools))
    if gym_cmd:
        steps.append(f"the gym's own selftest, `{gym_cmd}` (every lane's verdict selftest; " + (
            "give the command a time limit that covers it)" if rec.get("kind") == "TEMP" else
            "if it takes over 2 minutes, run it in the background and wait for its notice)"))
    proj_cmd = str(p.get("commands.test") or "").strip()
    if proj_cmd:  # the project's own test command, named once in the profile so every brief carries it
        steps.insert(0, f"the project's tests, `{proj_cmd}`")
    head = ("Tests, run in your worktree: " + "; then ".join(steps) + "." if steps else
            "Tests, run in your worktree: the brief names no crew tool or gym selftest for these files.")
    return [head + note + " Run your job's own tests too, and name each test and its result in the hand-in. Never run "
            "`board.py check` or `board.py build` in the main checkout."]


def files_in_order(files):
    """A badge's --files text with its entries sorted, so two briefs built from one state are the same text. A comma
    inside a note in brackets or a {a,b} group parts no entries. Text with free words in it is left as it was written:
    its order may be a sentence's."""
    if owned_patterns(files)[1]:
        return files
    parts, depth = [""], 0
    for ch in files:
        depth = max(0, depth + (ch in "({") - (ch in ")}"))
        if ch in ",;" and not depth:
            parts.append("")
        else:
            parts[-1] += ch
    return ", ".join(sorted(x.strip() for x in parts if x.strip()))


def brief(rec, mgr, state=None):
    """The brief a hire prints. What is the same for every hire of a title comes first, so two briefs of one title
    share their opening (a cached prefix is reused only up to the first text that differs). The lines of the badge
    itself come last, from `Your badge:` on: a line that names the badge, its job, its files or the time of the print
    goes into `own`, never into `lines`. A temp runs inside the manager's session, cannot message it, and ends when its
    turn ends: its lines never tell it to message anyone or to end its turn before the hand-back."""
    if rec.get("kind") == "WORKFLOW":
        return workflow_brief(rec, mgr, state)
    temp = rec.get("kind") == "TEMP"
    p = prof()
    cmd = tool()
    res = res_name()
    lines = [
        f"You are a {p.project} employee, title {title_text(rec)}. Clocking in comes before any other work: first invoke "
        f"the {p.skill('employee')} skill and follow it, then run the clock-in command printed under `Your badge:` near "
        "the end of this brief. It holds your signed badge line, which every command below takes where it says "
        "<your badge line>. Your job, your files and your time are there too: read to the end before you start.",
        "",
    ]
    lines += card_lines(rec)
    models = model_lines(rec)
    own_model = models[:1] if rec.get("model") else []  # hire --model names it for this badge, not for the title
    lines += models[len(own_model):]
    lines += effort_lines(rec)
    lines += [
        "Post progress at each step and at least every 30 min:",
        f"    {cmd} progress --badge \"<your badge line>\" --pct N --eta 40m --note \"what you are on\"",
        f"Report every failure for the manager's list:  {cmd} fail --badge \"<your badge line>\" --what \"...\" [--lane L --run-id R --verdict V]",
        f"When the job ends:  {cmd} clock-out --badge \"<your badge line>\" --result done|partial|failed|handed-off --note \"...\" --commits a,b",
    ]
    if has_resource():
        lines.append(
            f"Every command on {res} goes through its queue (rq.py run), a workaround included, one job at a time "
            "under your badge: the queue refuses a second `run` under an id that waits or holds a seat, so a second "
            "job can neither replace the first's entry nor be freed by its release. " + (
                "Run the job in the foreground, with a time limit on the command that covers its wait and its run: your turn's "
                "end ends your run, and nothing wakes you after it. A job you cannot wait for, yours or another badge's, goes "
                "in the hand-back (`--result partial`)." if temp else
                "Run the job in the background and end your turn: its end wakes you, and the roster shows your queue place "
                "meanwhile, so post progress when something changes, not to say you still wait. Waiting on another badge's "
                "queued job, post once with --waiting-on <that badge>."))
    if rec.get("role") == "GRADER" and has_resource():
        lines.append("Waiting on a queued run (the builder's dev run, the manager's counted run): post `progress "
                     "--waiting-on <its badge or queue id>` now, as soon as you wait, not later; until you do, the roster "
                     "counts you STALE.")
    lines += [
        "Post a run folder with progress --run <folder>: it lies in your worktree, not in the main checkout.",
        f"Your record at any time (this brief, amendments, the manager{', your place in the queue' if has_resource() else ''}):  "
        f"{cmd} me --badge \"<your badge line>\"",
        "Log a hole, a failure of the process or an improvement in the crew skill, its tools or this brief when you hit it, "
        f"not only at the end:  {tool('journal.py')} add --badge \"<your badge line>\" "
        "--kind hole|failure|improvement --what \"...\" --fix \"<a draft fix>\"  (no run outcome or verdict in it)",
        JOURNAL_LINE,
        branch_line(),
        f"Before you clock out, in your worktree:  {cmd} handin --badge \"<your badge line>\" [--file <your report> | "
        "--text \"<your report>\" if you cannot write a file]",
        "At the end: hand in, clock out, and give your report as your final message." if temp else
        "At the end: hand in, clock out, message the manager, and stop. Never clear yourself (auto mode refuses it): "
        "the manager retitles a bench and the user /clears it.",
        REFUSAL_LINE,
    ]
    if has_resource():
        lines.append("While a counted sweep or run is queued or running (the roster says COUNTED SWEEP or run), commit "
                     "nothing in the main checkout, not even a report: commit in your own worktree.")
    else:
        lines.append(f"While a counted run is going (you see it as FREEZE in `{cmd} me`), commit nothing in the main "
                     "checkout, not even a report: commit in your own worktree.")
    lines += [
        f"You never hire, start sessions, appoint, promote, or edit {p.rel('state')} or the map.",
    ]
    if not temp:
        lines += [
            "If blocked, message the manager on the clock, not the session that started you: managers change every slot, and",
            f"    {cmd} roster      names the current one and its session."]
    else:
        lines += [
            "You run inside the manager's session and cannot message it. Run every command in the foreground. If you are blocked, "
            "or need an answer, a wider badge or the user: do the parts that do not need it, clock out with --result partial, and "
            "hand back with the question. That is also how you ask or tell the manager where anything else says to.",
            "Your hand-back ends your run, so send it only after handin and clock-out have printed OK (handin: READY, unless "
            "you clock out partial, failed or handed-off; with no commits, clock-out alone) and no background command of yours is alive.",
            # never the main checkout's office, which an isolated temp cannot write
            f"A private finding (one that must not be committed) goes in your own worktree's "
            f"{p.rel('office').strip('/')}/private/; name its path first in your final message, and the "
            "manager copies it to the main checkout before your worktree is removed."]
    known = sorted(str(k) for k in ((state or {}).get("tooling_known") or []) if k)
    if known:
        lines.append("Known tooling bugs and their workarounds (state.tooling_known):")
        lines += [f"    - {k}" for k in known]

    own = [
        "",
        f"Your badge: {rec['id']} ({rec['name']}, {title_text(rec)}), hired by the manager {mgr['id']}. Clock in with it "
        "before any other work:",
        f"    {cmd} clock-in --badge \"{rec['line']}\"",
        "",
        f"Job: {rec['job']}",
    ]
    if rec.get("done_when"):
        own.append(f"Done when: {rec['done_when']}")
    own += own_model
    if rec.get("lane"):
        extra = ""
        if rec["role"] == "GRADER":
            owned = [str(x) for x in (p.get("measure.grader_owned") or [])]
            blind = [str(x) for x in (p.get("measure.grader_no_read", []) or [])]
            extra = (f" (you are its independent grader: the {p.skill('gym')} skill applies"
                     + (f"; never open {' or '.join(blind)}" if blind else "")
                     + (f"; you own only {', '.join(owned)}" if owned else "")
                     + (f"; {gym_rel()}/run.py and {lane_table_rel()} are shared by every lane: change only your "
                        f"lane's line and row, and ask the manager before any other (handin warns on a line of "
                        f"another lane's); a collector several lanes share is on no lane's badge: the manager adds it "
                        f"to yours (office.py amend) when the job needs it" if grader_lane_files(rec["lane"]) else "")
                     + ")")
        own.append(f"Lane: {rec['lane']}" + extra)
    if rec.get("files"):
        own.append(f"Files you own: {files_in_order(rec['files'])} (touch nothing else; git add -- <paths> only; {push_text()})")
        hits = vendored_hits(rec["files"])  # the employee reads it too
        if hits:
            own.append(f"Vendored, never edited in place: {', '.join(sorted(hits))}. Leave it unless the job says you "
                       "re-vendor it (copy the new version in whole)" + ("" if temp else "; ask the manager if unsure"))
        if harness_warnings(rec["files"], rec.get("kind", "")):
            own.append(f"Harness config ({', '.join(harness_hits(rec['files']))}): its change needs the user's approval "
                       f"typed in your own session, which a temp lacks: {HARNESS_BRIEF}.")
    if has_resource():
        seat_env = str(p.get("resource.seat_env") or "FOUNDRY_SEAT")
        if rec.get("vmdir") == RQ:
            own.append(f"{res[:1].upper() + res[1:]}: through the queue only, `{tool('rq.py')} run --id {rec['id']} "
                       f"--job \"...\" --max {p.get('resource.default_max') or '30m'} -- <command>` "
                       f"(it picks the seat and sets {seat_env}); never set {seat_env} by hand")
        elif rec.get("vmdir"):
            own.append(f"Seat: {seat_env}={rec['vmdir']} on {res} is yours alone; never two commands at once in it")
    if rec.get("limit"):  # a field handin reads, not prose
        own.append("Line limit (net lines added past your base, by gm.py size area): "
                   + ", ".join(f"{k} {v}" for k, v in sorted(rec["limit"].items())) + f". `handin` counts them; more than "
                   f"{LIMIT_SLACK} over is a PROBLEM: stop there and " + ("hand back partial, saying why." if temp else
                                                                    "report to the manager before you go on."))
    own += base_check_lines(rec.get("base_check") or [], **(
        {"ask_how": "Clock out partial and hand back with the question"} if temp else {}))
    own.append(scratch_line(rec))
    if rec.get("adr"):
        own.append(f"Your ADR number: {rec['adr']}, reserved for you at hire ({p.rel('decisions').strip('/')}/"
                   f"{rec['adr']}-<topic>.md). Cite other drafts by file name, never by a number they took on their "
                   "own branch.")
    own += tests_lines(rec)
    own += [
        f"Approximate time: {ago(rec.get('eta_s') or 0)} from your clock-in.",
        manager_now_line(temp),
    ]
    return "\n".join(lines + own)


_FOLD = {}


def path_fold(top):
    """The function that makes two spellings of one path equal in the checkout at `top`: os.path.normcase and lower
    case where the file system does not tell Gym/Prereg from gym/prereg (found once per checkout: are the repo's
    .git and .GIT the same path?), else the path as it is. Paths here use /, as git prints them."""
    key = str(top)
    if key not in _FOLD:
        try:
            a = Path(top) / ".git"
            _FOLD[key] = bool(a.exists() and (Path(top) / ".GIT").exists() and os.path.samefile(a, Path(top) / ".GIT"))
        except OSError:
            _FOLD[key] = False
    if _FOLD[key]:
        return lambda p: os.path.normcase(str(p)).replace("\\", "/").lower()
    return lambda p: str(p)


def owned_patterns(files, base=None):
    """A badge's --files text as (patterns that can be checked, entries that cannot): free text ("the review file
    only") and absolute paths are not patterns, as in files_warnings. A bare word ("none", "tests") is free text
    too, unless `base` holds a file or folder of that name ("docs", "Makefile")."""
    pats, loose = [], []
    text = re.sub(r"\s\([^)]*\)", "", files or "")  # "docs/x.md (new, see {a,b})": the note goes first
    for raw in [p.strip() for p in re.split(r"[,;](?![^{]*\})", text) if p.strip()]:  # not inside {a,b}
        pat = raw.strip("`'\"").replace("\\", "/")
        pat = pat[2:] if pat.startswith("./") else pat
        bare = not re.search(r"[/.*]", pat)
        if (not pat or re.search(r"\s", pat) or pat.startswith("/") or re.match(r"^[A-Za-z]:", pat)
                or (bare and not (base and (Path(base) / pat).exists()))):
            loose.append(raw)
            continue
        todo = [pat]
        while todo:  # {a,b}, which fnmatch does not know, one group at a time
            p = todo.pop(0)
            m = re.search(r"\{([^{}]*)\}", p)
            if m:
                todo += [p[:m.start()] + alt.strip() + p[m.end():] for alt in m.group(1).split(",")]
            else:
                pats.append(p.rstrip("/"))
    return pats, loose


def owns(pats, path):
    """Does a list of owned patterns cover a repo path? A pattern is a file, a folder (everything under it) or a
    glob, where * and ** both cross folders, and `**/` also matches no folder at all (`.claude/**/*.json`
    owns `.claude/settings.json`)."""
    import fnmatch

    def zero_folder(p):  # the pattern with every subset of its `**/` removed
        out, todo = [], [p]
        while todo:
            q = todo.pop()
            if q in out:
                continue
            out.append(q)
            i = q.find("**/")
            while i >= 0:
                todo.append(q[:i] + q[i + 3:])
                i = q.find("**/", i + 1)
        return out

    for p0 in pats:
        for p in zero_folder(p0):
            if path == p or path.startswith(p + "/") or fnmatch.fnmatchcase(path, p.replace("**", "*")):
                return True
            if p.endswith("/**") and path.startswith(p[:-3].rstrip("/") + "/"):
                return True
    return False


def pattern_tokens(p):
    """A pattern of owns() as the steps of a small automaton: ("lit", c), ("set", "[ab]"), ("any",) for `?`,
    ("star",) for * and **, which both cross folders, and ("skip", 3), which may jump over the two steps that follow:
    `**/` is anything up to a slash, or nothing."""
    out, i = [], 0
    while i < len(p):
        if p.startswith("**/", i):
            out += [("skip", 3), ("star",), ("lit", "/")]
            i += 3
        elif p[i] == "*":
            out.append(("star",))
            i += 1
        elif p[i] == "?":
            out.append(("any",))
            i += 1
        else:
            j = i + 1 + p.startswith("!", i + 1)
            end = p.find("]", j + 1) if p[i] == "[" else -1  # a "]" that comes first is one of the set, as in fnmatch
            out.append(("set", p[i:end + 1]) if end > 0 else ("lit", p[i]))
            i = end + 1 if end > 0 else i + 1
    return out


def tokens_meet(a, b):
    """Is there one path that both token lists match? A walk over the pairs of places in the two, no file system: a
    pair is reached when some text leads to both places. A path has no empty part, so no slash follows a slash, starts
    the text or ends it."""
    import fnmatch

    def takes(t, c):
        return t[0] in ("star", "any") or (t[1] == c if t[0] == "lit" else fnmatch.fnmatchcase(c, t[1]))

    def other(x, y):  # one character that is no slash and that both take
        near = {chr(ord(c) + k) for t in (x, y) if len(t) > 1 for c in t[1] for k in (-1, 0, 1) if 0 < ord(c) + k < 0x110000}
        return any(takes(x, c) and takes(y, c) for c in near | {"a", "~"} if c != "/")

    todo, seen, met = [(0, 0, True)], set(), {}
    while todo:
        at = i, j, slash = todo.pop()
        if at in seen:
            continue
        seen.add(at)
        if i == len(a) and j == len(b) and not slash:
            return True
        x, y = a[i] if i < len(a) else None, b[j] if j < len(b) else None
        if x and x[0] in ("skip", "star"):
            todo += [(i + 1, j, slash)] + ([(i + x[1], j, slash)] if x[0] == "skip" else [])
        if y and y[0] in ("skip", "star"):
            todo += [(i, j + 1, slash)] + ([(i, j + y[1], slash)] if y[0] == "skip" else [])
        if not x or not y or "skip" in (x[0], y[0]):
            continue
        to = (i + (x[0] != "star"), j + (y[0] != "star"))
        if not slash and takes(x, "/") and takes(y, "/"):
            todo.append((*to, True))
        if (x, y) not in met:
            met[x, y] = other(x, y)
        if met[x, y]:
            todo.append((*to, False))
    return False


def patterns_overlap(a, b):
    """Can one file be under both patterns, by the rules of owns()? A pattern with no wildcard is a path and everything
    under it; one with a wildcard is what the wildcard matches."""
    plain = [p.removesuffix("/**") for p in (a, b)]
    for x, y in (plain, plain[::-1]):  # by their text first: a folder may be named "[id]", which owns() takes as it is
        if not re.search(r"[*?]", x) and (y + "/").startswith(x + "/"):
            return True
    fixed = [re.split(r"[*?\[]", p, maxsplit=1)[0] for p in (a, b)]
    if not (fixed[0].startswith(fixed[1]) or fixed[1].startswith(fixed[0])):
        return False  # most pairs: they differ before the first wildcard

    def forms(p):
        bare = p.replace("**/", "")  # `**/docs` owns docs and, as a plain path, everything under it
        lit = [("lit", c) for c in bare]
        return ([] if re.search(r"[*?\[]", bare) else [lit, lit + [("lit", "/"), ("star",)]]) + ([pattern_tokens(p)] if p != bare
                or re.search(r"[*?\[]", p) else [])

    return any(tokens_meet(x, y) for x in forms(a) for y in forms(b))


def overlap_warnings(rec, files, c):
    """One line for each badge on the clock (hired and not in yet counts) whose checkable patterns can cover a file
    that `files`, this badge's new ones, cover too. A warning: a reviewer reads what a builder owns. Left out: two readers'
    patterns in the reviews and research folders, unless both name the one same file, and the two gym files that every
    grader holds for its lane's own lines (handin reads those line by line), and a workflow, which commits nothing."""
    if rec["kind"] == "WORKFLOW":
        return []
    base = main_checkout()
    fold, p = path_fold(base), prof()
    readers = ("REVIEWER", "SCOUT")
    reports = [fold(p.rel(k).strip("/")) for k in ("reviews", "research")]
    shared = [fold(x) for x in (gym_rel() + "/run.py", lane_table_rel())]
    mine = list(dict.fromkeys(owned_patterns(files, base)[0]))
    out = []

    def by_design(b, x, y):
        if rec["role"] == "GRADER" == b["role"]:
            return x == y and x in shared
        return (rec["role"] in readers and b["role"] in readers and any((x + "/").startswith(r + "/") and (y + "/").startswith(r + "/")
                for r in reports) and not (x == y and re.search(r"\.\w+$", x)))

    for b in headcount(c):
        if b["id"] == rec["id"] or b["kind"] == "WORKFLOW":
            continue
        hits = [(x, y) for y in dict.fromkeys(owned_patterns(b.get("files", ""), base)[0]) for x in mine
                if patterns_overlap(fold(x), fold(y)) and not by_design(b, fold(x), fold(y))]
        if hits:
            out.append(f"{b['id']} {b['name']} ({title_text(b)}) is on the clock with "
                       + ", ".join(y if x == y else f"{y} (here: {x})" for x, y in hits[:4])
                       + (f" and {len(hits) - 4} more" if len(hits) > 4 else "") + ": both can pass their own hand-in. Split "
                       "the files, or say in both briefs which lands first")
    return out


if __name__ == "__main__":
    sys.exit(part_main("office_brief.py", __doc__))
