"""PreToolUse hook: the road graph is manager driven; the crew reads it and never edits it. The hook refuses a
tool call that writes a protected file directly, in any checkout or worktree. The protected files are
hooks.protect when the project's own profile file sets it; otherwise they are road.graph.json and
road.edits.jsonl under the profile's paths.flow (default docs/flow), so a project that moves paths.flow moves the
protection with it. Their only writer is `flow.py graph ...`, which takes the manager's badge and logs the edit.

It refuses everyone, the manager too, so it needs no idea of who is asking: the manager's way in is the script.
Reading (Read, Grep, cat, git show, git log, git diff) and committing (git add, git commit) pass.

Edit, Write and NotebookEdit are refused by path. The path is first read as the file system reads it: `.` and
`..` are resolved in the text (docs/progress/../flow/road.graph.json), and trailing dots and spaces and an NTFS
stream suffix (road.graph.json. and road.graph.json::$DATA) are dropped, without regard to case. A shell command
is refused when it names a protected file together with a form that writes: a redirect onto it, tee, sed -i,
rm/mv/del/truncate, cp onto it, the PowerShell content and item cmdlets, git checkout/restore/rm/mv/apply/stash
of it.

A writer counts only as the command that runs, not as a word it is given (grep -c move <file> runs): the first word
of a stage, or the word after sudo, env, xargs, `then` and the like. Where the hook cannot tell which word runs (a
block, a loop, a shell, a runner such as ssh, a variable as the command, a wrapper's option it does not know), a
writer anywhere in the stage counts. It counts only in the stage of a pipe that names the file (cat <file> | tee
/tmp/copy runs; cat a | tee <file> does not), a copy when the file is any plain argument but the first, and git behind any of its own options. The
forms that touch git's index alone run (git reset <file>, git restore --staged, git rm --cached). A quoted text
with a space is prose and is dropped first (a commit message on one line or many), but for a path into a
protected file or folder, and for the command handed to a shell (bash -c "...", powershell -Command "...", cmd /c
"...", eval "..."), which is read as a command line of its own.

A shell command that never names the file can still replace it through its folder, so the folder a protected file
lies in (docs/flow) is a target too, for these forms only: rm, rmdir, mv and the PowerShell item cmdlets with the
folder as an argument (or fed by a pipe from a command that names it); a copy whose destination is the folder;
find on it with -delete or -exec rm; and git checkout, restore, clean, stash, rm and mv with a pathspec that is
the folder or covers it from above (`.`, `docs`, `:/`). A wildcard counts when it can match a protected file or
its folder (docs/flow/*, docs/fl*, and for git '*.json'), and not otherwise ('*.py', docs/*.md). After `cd` into
the folder in the same command, `.` is the folder and a bare wildcard is read there. Reading the folder (ls, git
status, git add, git diff, git log, copying it away) passes.

All of that is best effort, on the command's text alone. What it does not see is listed in the README beside
this file (a script that opens the file itself, a Windows 8.3 short name, a link, a name built from a variable, a
git command with no pathspec). Those are caught by `flow.py graph verify` (the signed log) and at hand-in.

How a shell command names a protected file. A bare name that is distinctive (it has two or more dots, like
road.graph.json, or is 16 characters or longer) is matched wherever it stands, so `cd docs/flow && rm
road.graph.json` is caught. A name that is not (state.json, config.toml) is matched by its path tail, the last two
path parts (progress/state.json), so it does not stop every command that mentions some state.json; the price is
that `cd docs/progress && rm state.json` is not seen. A file at the top of the repository has only its name.

The profile: the hook reads paths.tools out of $CLAUDE_PROJECT_DIR/.foundry/foundry.toml itself (tomllib) and
looks for foundry_profile.py there, then in $CLAUDE_PROJECT_DIR/scripts/foundry (the default paths.tools), then
in ../tools beside itself. With the module, the profile in force is read through it (and the main checkout is
named for it, so it does not ask git). Without it, the hook goes by what the toml file alone says. A hook must
never crash the session, so when neither can be read, the built-in defaults stand.

Reads the hook's JSON on stdin; exit 2 with a reason on stderr blocks the call; exit 0 lets it run.
It needs _shell.py beside it. Settings may run this file, or pre_tool.py, which runs it only when the call can matter.
Selftest: <python> graph_readonly.py selftest (its cases are in test_graph_readonly.py, which is not installed)
"""
import bisect
import contextlib
import fnmatch
import functools
import io
import json
import os
import posixpath
import re
import sys
from pathlib import Path

try:
    from _shell import ASSIGN, REDIR_WORD, base_name, lead, strip_heredoc_bodies
except ImportError:
    if __name__ != "__main__":
        raise
    print("graph_readonly hook inactive: _shell.py is missing beside it", file=sys.stderr)
    sys.exit(1)

DEFAULT_FLOW = "docs/flow"
GRAPH_FILES = ("road.graph.json", "road.edits.jsonl")  # under paths.flow
DEFAULT_PROTECT = [f"{DEFAULT_FLOW}/{n}" for n in GRAPH_FILES]
DEFAULT_PREFIX = "FB1"
DEFAULT_TOOLS = "scripts/foundry"
# before a path tail: no name character, so progress/state.json does not match in myprogress/state.json
TAIL_START = r"(?<![A-Za-z0-9_.-])"
TOKEN = r"[^\s\"'|;&<>()]*"  # the rest of one shell word
# a quoted string that is a path: no space before its first slash (D:/..., /c/..., $DIR/..., ./...)
PATHLIKE = re.compile(r"[^\s\\/]*[\\/]")
# a word that writes its argument, anywhere in one stage of a pipe that cannot be read further (git, and sed or perl with a
# suffix after -i, are read word by word: git_writes, in_place)
WRITERS = re.compile(
    r"(?:^|[\s;&|(`/\\{])(?:tee|rm|mv|del|erase|ren|rename|move|truncate|shred|unlink|dd|install|patch|touch"
    r"|sed\s+(?:-[a-z]*\s+)*-[a-z]*i|perl\s+(?:-[a-z]*\s+)*-[a-z]*i"
    r"|set-content|add-content|clear-content|out-file|remove-item|move-item|rename-item|new-item|ri|sc|ac|mi|rni|ni"
    r")(?=\s|$|\.exe)", re.I)

# --- a protected file's folder as the target of a command (the forms that replace the file without naming it)
# one shell word: quoted parts and bare characters run together; a quote left open is a word of its own
WORD = re.compile(r"(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s\"'])+|[\"']")
OPERATOR = re.compile(r"[0-9&]*>[>|]?|\|")  # a redirect or a pipe: set apart as a word of its own
SUBSHELL = re.compile(r"[$<>]\(|`")  # a command (or process) substitution starts a command of its own
SUBST = "$()"  # what stands in the outer command where one started
# a command ends at ; a new line, && || and a lone & (not the & of 2>&1, &>, |&, nor \&)
SEPARATOR = re.compile(r"[;\n]|&&|\|\||(?<![<>|\\])&(?!>)")
SEPARATOR_ALL = re.compile(r"[;\n]|&&|\|\||(?<![<>|])&(?!>)")  # and \&, where the backslash is a path's (cmd, PowerShell)
JOINED = re.compile(r"(?<!\\)(?:\\\\)*\\\r?\n[ \t]*")  # a backslash at the end of a line
HIDE, SHOW = str.maketrans("&;", "\ue000\ue001"), str.maketrans("\ue000\ue001", "&;")  # an & or ; inside a quoted word
GLOB = re.compile(r"[*?\[{]")
MAGIC = re.compile(r":(?:\(([^)]*)\)|([!^/]+))?")  # git pathspec magic: :/ :! :^ :(top) :(exclude)
CD = {"cd", "chdir", "pushd", "set-location", "sl", "push-location"}
REMOVERS = {"rm", "rmdir", "rd", "del", "erase", "unlink", "shred", "mv", "move", "ren", "rename",
            "remove-item", "ri", "move-item", "mi", "rename-item", "rni"}
COPIERS = {"cp", "copy", "copy-item", "cpi", "xcopy", "robocopy", "rsync", "install"}
DEST_OPT = re.compile(r"-(?:dest\w*|t|-target-directory)$", re.I)  # -Destination (-Dest...), cp -t
FILE_WRITERS = {"tee", "truncate", "dd", "patch", "touch", "set-content", "add-content", "clear-content", "out-file",
                "new-item", "sc", "ac", "ni", "sed", "gsed", "perl"}
KNOWN = REMOVERS | COPIERS | CD | FILE_WRITERS | {"git", "find"}  # what command_of looks for where it cannot be sure
IN_PLACE = {"sed", "gsed", "perl"}  # they write only with -i
NAME_WRITERS = (REMOVERS - {"rmdir", "rd"}) | (FILE_WRITERS - IN_PLACE) | {"install"}  # each writes a file it is given
FIND_RUNS = ("-exec", "-execdir", "-ok", "-okdir")
# git verbs that write the working tree from a pathspec. reset is not one: given a path it only unstages
GIT_PATH_VERBS = {"checkout", "restore", "clean", "stash", "rm", "mv", "apply"}
GIT_OPTS_WITH_VALUE = {"-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}  # -C is read for its folder
GIT_VALUE_OPTS = {"-m", "--message", "-s", "--source", "-b", "-B", "--orphan", "-e", "--exclude", "--conflict",
                  "--pathspec-from-file", "-U", "--unified", "--inter-hunk-context"}  # the next word is their value
STASH_READS = {"list", "show", "pop", "apply", "drop", "clear", "branch", "create", "store", "save"}  # no pathspec
INPLACE = re.compile(r"-[A-Za-z0-9]*i|--in-place")  # at the start of an argument of sed or perl
STARS = re.compile(r"\*+")
BRACES = re.compile(r"\{[^{}/]*\}")
# the option whose quoted value is a message: -m, -am, --message (only on a line that says git)
MESSAGE_OPT = re.compile(r"(?:^|\s)(?:-[A-Za-z]*m|--message=?)\s*$")
# a quoted text that is a command handed to a shell: bash -c "...", powershell -NoProfile -Command "...", cmd /c "...".
# The option stands right before the quote, and a shell's name anywhere before it in the same command
PAYLOAD_OPT = re.compile(r"(?:^|\s)(?:-c(?:om\w*)?|-[a-z]{1,3}c|-enc\w*|/c|/k)\s*$", re.I)
SHELL_NAME = re.compile(r"(?:^|[\s;&|(`/\\])(?:bash|sh|zsh|dash|ksh|ash|busybox|pwsh|powershell|cmd)(?:\.exe)?(?=\s)", re.I)
EVAL = re.compile(r"(?:^|[\s;&|(`])(?:eval|iex|invoke-expression)\s*$", re.I)  # eval "...", Invoke-Expression "..."
COMMAND_END = re.compile(r"[;\n|&]")

# set by configure(): the protected files as regexes, and the refusal text
PROTECT = []
PATH = None      # a whole path that is a protected file (or its .tmp)
NAMED = None     # a protected file's name anywhere in a text
REDIRECT = None  # a redirect whose target is a protected file
DIRS = []        # the folders the protected files lie in, as lists of lower-case path parts (none for the top)
TARGETS = []     # (lower-case path parts, whether a file) of every protected file and folder, for wildcards
TOP = False      # whether a protected file lies at the top of the repository
DIR = None       # a whole normalised path that is one of those folders
DIRTAIL = None   # one of those folders named anywhere in a text
HINT = None      # the cheap first check: a text that matches none of it cannot touch a protected file
REASON = ""


def distinctive(name: str) -> bool:
    """A bare file name that can stand for its file in a shell command: two or more dots, or 16 characters or more."""
    return name.count(".") >= 2 or len(name) >= 16


def shell_pattern(path: str) -> str:
    """How a shell command names the protected repo path: its bare name when that is distinctive or the file is at
    the top of the repository, else its last two path parts."""
    parts = path.split("/")
    name = re.escape(parts[-1])
    if len(parts) == 1 or distinctive(parts[-1]):
        return name
    return TAIL_START + re.escape(parts[-2]) + r"[\\/]+" + name


def configure(protect=None, prefix=None, reason=None, flow_tool="flow.py"):
    """Build the regexes and the refusal text for a list of protected repo paths. An empty list protects nothing."""
    global PROTECT, PATH, NAMED, REDIRECT, DIRS, TARGETS, TOP, DIR, DIRTAIL, HINT, REASON
    protect = DEFAULT_PROTECT if protect is None else protect
    clean = []
    for p in protect:
        parts = [seg for seg in re.split(r"[\\/]+", str(p).strip()) if seg and seg != "."]
        if parts and "/".join(parts) not in clean:
            clean.append("/".join(parts))
    PROTECT = clean
    if not clean:
        PATH = NAMED = REDIRECT = DIR = DIRTAIL = HINT = None
        DIRS, TARGETS, TOP = [], [], False
        REASON = ""
        return
    names = []
    for p in clean:
        n = shell_pattern(p)
        if n not in names:
            names.append(n)
    file = "(?:" + "|".join(names) + ")"
    whole = "|".join(r"[\\/]+".join(re.escape(seg) for seg in p.split("/")) for p in clean)
    PATH = re.compile(r"(?:^|[\\/])(?:" + whole + r")(?:\.tmp)?$", re.I)
    NAMED = re.compile(file, re.I)
    # a redirect whose target is the file: > f, >> f, 2> f, >| f, > "f", > "D:/a spaced dir/docs/flow/f";
    # the quoted form is bounded so a long line cannot make it slow
    REDIRECT = re.compile(r">[>|]?[ \t]*(?:\"[^\"\n]{0,4096}?|'[^'\n]{0,4096}?|" + TOKEN + ")" + file, re.I)
    DIRS, TOP = [], any("/" not in p for p in clean)
    for p in clean:
        parts = [seg.lower() for seg in p.split("/")[:-1]]
        if parts and parts not in DIRS:
            DIRS.append(parts)
    TARGETS = [([seg.lower() for seg in p.split("/")], True) for p in clean] + [(d, False) for d in DIRS]
    hints = [re.escape(p.split("/")[-1]) for p in clean] + [r"(?<![A-Za-z0-9])git(?![A-Za-z0-9])"]
    if DIRS:
        DIR = re.compile(r"(?:^|/)(?:" + "|".join("/".join(re.escape(x) for x in d) for d in DIRS) + r")$", re.I)
        DIRTAIL = re.compile(TAIL_START + "(?:" + "|".join(r"[\\/]+".join(re.escape(x) for x in d) for d in DIRS)
                             + r")(?![A-Za-z0-9_-])", re.I)
        hints += [re.escape(x) for d in DIRS for x in d]  # each part: a wildcard may stand for the others (docs/fl*)
    else:
        DIR = DIRTAIL = None
    HINT = re.compile("|".join(dict.fromkeys(hints)), re.I)
    listed = " and ".join(clean) if len(clean) < 3 else ", ".join(clean)
    verb = "is" if len(clean) == 1 else "are"
    REASON = reason or (
        f"Blocked: {listed} {verb} written only by `{flow_tool} graph ...` (link, unlink, confirm, node, undo), "
        f"which takes the manager's badge line (--by \"{prefix or DEFAULT_PREFIX} ID:MGR-...\") or the G.M.'s, "
        f"while on the clock (--by \"{prefix or DEFAULT_PREFIX} ID:GM-...\"), and logs the edit. "
        "The manager and the G.M. use that; anyone else may read the graph (flow.py graph show, graph trace, "
        "the built page) and asks the manager for a change.")


def read_toml(path) -> dict:
    """A toml file as a dict; {} when it is missing or cannot be read. Never raises."""
    try:
        import tomllib
        with open(path, "rb") as f:
            d = tomllib.load(f)
        return d if isinstance(d, dict) else {}
    except BaseException:
        return {}


def table(d: dict, name: str) -> dict:
    v = d.get(name)
    return v if isinstance(v, dict) else {}


def str_list(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def protect_of(file: dict, flow=None) -> list:
    """The protected files: hooks.protect when the project's own profile file sets a list of paths, else the road
    graph and its edit log under paths.flow."""
    own = table(file, "hooks").get("protect")
    if str_list(own):
        return own
    flow = str(flow if isinstance(flow, str) and flow.strip() else DEFAULT_FLOW).replace("\\", "/").rstrip("/")
    return [f"{flow}/{n}" for n in GRAPH_FILES]


def tool_of(tools) -> str:
    tools = tools if isinstance(tools, str) and tools.strip() else DEFAULT_TOOLS
    return (tools.replace("\\", "/").rstrip("/") + "/flow.py").lstrip("/")


def load_profile():
    """Configure from the project's profile: through foundry_profile.py when it is found, else from the toml file
    alone, else the built-in defaults. Never raises, and never asks git for anything."""
    raw = {}
    try:
        here = Path(__file__).resolve().parent
        project = os.environ.get("CLAUDE_PROJECT_DIR")
        raw = read_toml(Path(project) / ".foundry" / "foundry.toml") if project else {}
        tools = table(raw, "paths").get("tools")
        places = []
        if project and isinstance(tools, str) and tools.strip():
            places.append(Path(project) / tools)
        if project:
            places.append(Path(project) / DEFAULT_TOOLS)
        places.append(here.parent / "tools")
        place = next((d for d in places if (d / "foundry_profile.py").is_file()), None)
        if place is None:
            return configure_from(raw)
        sys.path.insert(0, str(place))
        try:
            import foundry_profile as fp
        finally:
            sys.path.pop(0)
        start = project or str(here)
        # the hook runs before every tool call: name the main checkout so the profile does not ask git for it
        had = os.environ.get("FOUNDRY_MAIN")
        if had is None:
            os.environ["FOUNDRY_MAIN"] = str(fp.checkout(start))
        try:
            prof = load_quietly(fp, start)
        finally:
            if had is None:
                os.environ.pop("FOUNDRY_MAIN", None)
        if prof is None:  # the profile file is there and cannot be read: go by what the toml reader alone made of it
            return configure_from(raw)
        # the module fills hooks.protect with its default, so whether the project set it is read from its file
        file = read_toml(prof.file) if prof.file else {}
        env = prof.get("hooks.protect") if "FOUNDRY_HOOKS_PROTECT" in os.environ else None
        protect = env if str_list(env) else protect_of(file, prof.get("paths.flow"))
        reason = prof.get("hooks.protect_reason") or None
        configure(protect, prof.badge_prefix, reason if isinstance(reason, str) else None, tool_of(prof.get("paths.tools")))
    except BaseException:  # a broken profile module may raise anything, SystemExit included
        try:
            configure_from(raw)
        except BaseException:
            configure()


def load_quietly(fp, start):
    """The profile through the module, or None. A module whose load() is strict prints the trouble and raises
    SystemExit(2) on a profile file it cannot read; the hook asks for strict=False, falls back to load(start) on a
    module from before that argument, and lets neither form, nor what it prints, reach the tool call."""
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            try:
                return fp.load(start, strict=False)
            except TypeError:
                return fp.load(start)
    except (SystemExit, Exception):
        return None


def configure_from(file: dict):
    """Configure from the project's toml file alone (no profile module): what it says, defaults for the rest."""
    prefix = file.get("badge_prefix")
    reason = table(file, "hooks").get("protect_reason")
    configure(protect_of(file, table(file, "paths").get("flow")),
              prefix.upper() if isinstance(prefix, str) and prefix.strip() else None,
              reason if isinstance(reason, str) and reason else None, tool_of(table(file, "paths").get("tools")))


@functools.lru_cache(maxsize=4096)  # a long line names the same path many times
def norm_path(path) -> str:
    """A path as the file system would read it, from its text alone: forward slashes, `.` and `..` resolved, and in
    each part the trailing dots and spaces and a `:stream` suffix dropped (Windows opens road.graph.json., and
    road.graph.json::$DATA, as road.graph.json). A drive letter is dropped with its colon. Nothing is asked of the
    disk, so a link or an 8.3 short name stays what it is."""
    parts, first = [], True
    for seg in str(path).strip().replace("\\", "/").split("/"):
        if first and seg not in ("", "?", "."):
            first = False
            if len(seg) >= 2 and seg[1] == ":" and seg[0].isalpha():
                seg = seg[2:]
        cut = seg.find(":")
        if cut != -1:
            seg = seg[:cut]
        if seg not in (".", ".."):
            seg = seg.rstrip(". ")
        parts.append(seg)
    return posixpath.normpath("/".join(parts))


def is_file(path) -> bool:
    """Whether a path, however it is spelled, is a protected file (or its .tmp)."""
    t = str(path).strip()
    return bool(PATH.search(t) or PATH.search(norm_path(t)))


def pathspec(word: str):
    """A shell word as the path it names, normalised: an option's value (--opt=value), and git's pathspec magic
    taken off. None for an empty word and for a pathspec that excludes (:!x, :^x, :(exclude)x)."""
    w = word.strip()
    if w.startswith("--") and "=" in w:
        w = w.split("=", 1)[1]
    if not w:
        return None  # an empty word (a message that was dropped) names nothing
    m = MAGIC.match(w)
    if m:
        if "exclude" in (m.group(1) or "") or any(c in (m.group(2) or "") for c in "!^"):
            return None
        w = w[m.end():] or "."  # :/ alone is the top of the tree
    return norm_path(w)


def glob_hits(n: str, inside: bool, git: bool) -> bool:
    """Whether a normalised path with a wildcard can match a protected file or its folder. Part by part, as a shell
    expands it, against the last parts of each protected path (so any checkout's full path counts); a pattern with
    fewer parts than the path counts only after a `cd` into the folder. For git, whose `*` also crosses `/` and
    whose pathspec takes a folder with all in it, the whole pattern is also tried on the path and each folder
    above it. A wildcard that can match none of the protected names is not a target: `*.py`, `docs/*.md`."""
    if len(n) > 1024:
        return True  # no real pattern is this long: it is not worked out, and counts
    pat = STARS.sub("*", BRACES.sub("*", n.lower()))
    w = [x for x in pat.split("/") if x not in ("", ".")]
    if not w:
        return False
    rel = "/".join(w)
    for parts, is_a_file in TARGETS:
        k = len(parts)
        if len(w) >= k:
            if all(fnmatch.fnmatchcase(parts[i], w[len(w) - k + i]) for i in range(k)):
                return True
        elif inside and is_a_file and all(fnmatch.fnmatchcase(parts[k - len(w) + i], w[i]) for i in range(len(w))):
            return True
        if git and any(fnmatch.fnmatchcase("/".join(parts[:j]), rel) for j in range(1, k + 1)):
            return True
        if git and inside and is_a_file and fnmatch.fnmatchcase(parts[-1], rel):
            return True
    return False


def dir_target(word: str, inside: bool = False, git: bool = False) -> bool:
    """Whether a shell word names a protected file's folder as a whole, however spelled, or is a wildcard that can
    match a protected file or its folder (docs/flow/*, docs/fl*). `inside`: the command has changed into the
    folder, so `.` is it and a bare wildcard is read there. `git`: the word is a git pathspec."""
    n = pathspec(word)
    if n is None:
        return False
    if GLOB.search(n):
        return bool(TARGETS) and glob_hits(n, inside, git)
    return DIR is not None and (bool(DIR.search(n)) or (inside and n == "."))


def names_file(word: str) -> bool:
    """Whether a shell word names a protected file: its path under any spelling, or its name as NAMED reads it."""
    return bool(NAMED.search(word)) or is_file(word)


def covers(word: str) -> bool:
    """Whether a git pathspec without a wildcard takes in a protected file from above: `.`, `:/`, or a folder on
    the way down to it (docs, docs/)."""
    n = pathspec(word)
    if n is None or not (DIRS or TOP) or GLOB.search(n):
        return False
    if n in (".", "/"):
        return True
    parts = n.lower().split("/")
    return any(len(parts) < len(d) and d[:len(parts)] == parts for d in DIRS)


def is_guarded_path(text: str) -> bool:
    """A quoted string that is a protected file's path or its folder's, spaces and all ("D:/my project/docs/flow/...")."""
    t = text.strip()
    return bool(PATHLIKE.match(t) and (is_file(t) or dir_target(t)))


def strip_messages(cmd: str, depth: int = 0) -> str:
    """Drop quoted text that holds a space (a commit message, a note): prose that names the file writes nothing.
    A quoted single word stays: it is a path. A quoted path with spaces into a protected file stays too.

    A quote closes at the next same quote on its line; one left open is kept as a character. Inside double quotes
    `\\"` is a quote character, not the end (when no other end is on the line, or the text up to it is a protected
    path, it is the end after all: a Windows path may close on a backslash); outside quotes it opens nothing. The
    message of git's -m or --message may run over lines and is always dropped. The text handed to a shell (bash
    -c "...", sh -c, powershell -Command, cmd /c, eval, Invoke-Expression) is a command: it is kept, without its
    quotes, as a command of its own, and read the same way. In quoted text that is kept, `&` and `;` are swapped for
    stand-ins (HIDE), since they end no command there.

    One pass: the next quote and newline positions are cached, so each is searched for once: linear in the command."""
    out, i, n = [], 0, len(cmd)
    nxt = {'"': -2, "'": -2, "\n": -2, "u": -2}  # cached next position at or after i (-2: not searched yet)
    shells = [m.end() for m in SHELL_NAME.finditer(cmd)]  # where a shell is named, and where a command ends
    ends = [m.start() for m in COMMAND_END.finditer(cmd)]

    def payload(at: int, before: str) -> bool:
        """Whether the quote at `at` opens a command handed to a shell named earlier in the same command."""
        if EVAL.search(before):
            return True
        if not shells or not PAYLOAD_OPT.search(before):
            return False
        k = bisect.bisect_left(shells, at) - 1  # the last shell name before the quote
        if k < 0:
            return False
        e = bisect.bisect_left(ends, at) - 1  # the last end of a command before the quote
        return e < 0 or ends[e] < shells[k]

    def find(ch: str, start: int) -> int:
        p = nxt[ch]
        if p == -1 or (p >= start):
            return p
        p = cmd.find(ch, start)
        nxt[ch] = p
        return p

    def escaped(p: int) -> bool:
        k = p - 1
        while k >= 0 and cmd[k] == "\\":
            k -= 1
        return (p - 1 - k) % 2 == 1

    def find_plain(start: int) -> int:
        """The next double quote at or after start that no backslash escapes."""
        p = nxt["u"]
        if p == -1 or (p >= start):
            return p
        p = cmd.find('"', start)
        while p != -1 and escaped(p):
            p = cmd.find('"', p + 1)
        nxt["u"] = p
        return p

    while i < n:
        c = cmd[i]
        if c not in "\"'":
            j = min((p for p in (find('"', i), find("'", i)) if p != -1), default=n)
            out.append(cmd[i:j])
            i = j
            continue
        if escaped(i):  # \" or \' outside quotes is the character itself
            out.append(c)
            i += 1
            continue
        before = cmd[max(0, i - 240):i]
        message = bool(MESSAGE_OPT.search(before)) and "git" in before.lower()
        first, nl = find(c, i + 1), find("\n", i + 1)
        close = first
        if c == '"' and first != -1:
            real = find_plain(i + 1)
            if real != -1 and real != first and (message or nl == -1 or real < nl) and not is_guarded_path(cmd[i + 1:first - 1]):
                close = real
        if close == -1 or (not message and nl != -1 and nl < close):
            out.append(c)  # unclosed on its line: keep the quote, go on after it
            i += 1
            continue
        body = cmd[i + 1:close]
        if payload(i, before):
            inner = body.replace('\\"', '"') if c == '"' else body
            out.append(" ; " + (strip_messages(inner, depth + 1) if depth < 3 else "") + " ; ")
        elif is_guarded_path(body):
            out.append(cmd[i:close + 1].translate(HIDE))
        elif message or any(ch.isspace() for ch in body):
            out.append('""')
        else:
            out.append(cmd[i:close + 1].translate(HIDE))
        i = close + 1
    return "".join(out)


def unquote(word: str) -> str:
    """A shell word without its quotes, and without the brackets and separators that stand against it."""
    return word.replace('"', "").replace("'", "").lstrip("({&`$").rstrip(")`;,")


def program_at(raws, words) -> int:
    """Where to start reading a stage: past NAME=$(...), whose inside is read as a command of its own."""
    i = 0
    while i + 1 < len(words) and ASSIGN.fullmatch(words[i]) and words[i + 1] == SUBST:
        i += 2
        while i < len(words) and words[i] != SUBST:
            i += 1
            if raws[i - 1].endswith(")"):
                break
        else:
            i += 1 if i < len(words) else 0  # the closing backtick
    return i


def command_of(raws, words):
    """(the command's name in lower case without its folder and .exe, its arguments, whether that is sure) for one
    pipeline stage. Past VAR=value, a redirect that comes first, and sudo, env, `then` and the like. Where the
    command cannot be told for sure (a block, a loop, a shell, a runner such as ssh, a variable, an option of a
    wrapper that is not known), it is the first word that this hook knows."""
    start = program_at(raws, words)
    at, how = lead(words[start:])
    at += start
    if at >= len(words):
        return "", [], how == "command"
    first = raws[at]
    if (how == "command" and "$" not in first and "}" != first[:1] and "(" not in first.lstrip("({&")
            and not (first.endswith(")") and at + 1 < len(words))  # a label of `case`, or `f()`
            and not any(r.endswith("{") for r in raws[at:]) and ")" not in raws[at:-1]):
        return base_name(words[at]), words[at + 1:], True
    for j in range(start, len(words)):
        b = base_name(words[j])
        if b in KNOWN:
            return b, words[j + 1:], False
    return "", [], False


def git_writes(args, inside: bool) -> bool:
    """A git command line (after `git`) that rewrites or removes a protected file in the working tree: by its
    name, through its folder, or by a pathspec that takes it in."""
    i = 0
    while i < len(args) and args[i].startswith("-"):  # git's own options, before the subcommand
        if args[i] == "-C" and i + 1 < len(args):
            inside = inside or dir_target(args[i + 1])
            i += 1
        elif args[i] in GIT_OPTS_WITH_VALUE:
            i += 1
        i += 1
    if i >= len(args) or args[i].lower() not in GIT_PATH_VERBS:
        return False
    verb, rest = args[i].lower(), args[i + 1:]
    if verb == "apply":  # a patch names what it changes inside itself; only --include=<the file> and the like show here
        return any(names_file(w) for w in rest)
    if verb == "stash" and rest and rest[0].lower() in STASH_READS:
        return False  # list, show, pop and the like take no pathspec; save takes a message
    if verb == "rm" and "--cached" in rest:
        return False  # the index only
    if verb == "clean" and dry_run(rest):
        return False  # it only lists
    if verb == "restore" and ("--staged" in rest or "-S" in rest) and "--worktree" not in rest and "-W" not in rest:
        return False  # the index only
    paths, dashed, skip = [], False, False  # (word, whether it stands after `--`)
    for w in rest:
        if skip:
            skip = False
        elif w == "--" and not dashed:
            dashed = True
        elif w.startswith("-") and not dashed:
            skip = w in GIT_VALUE_OPTS  # its value is the next word: a message, a branch, a tree
        else:
            paths.append((w, dashed))
    # `git checkout <one word>` with no `--` may switch to a branch of that name (docs, docs/flow); a path form
    # of it restores from the index only. It is refused only when the word is the protected file itself, `.`, or
    # a wildcard, none of which is a branch
    one_word = verb == "checkout" and not dashed and len(paths) == 1
    for w, after in paths:
        if verb == "checkout" and dashed and not after:
            continue  # the branch or commit before `--`
        if names_file(w):
            return True
        n = pathspec(w)
        if n is None:
            continue
        if GLOB.search(n):
            if glob_hits(n, inside, True):
                return True
        elif one_word:
            if n == "." and (DIRS or TOP):
                return True
        elif dir_target(w, inside, True) or covers(w):  # `git checkout HEAD~1 docs` restores docs, with no `--`
            return True
    return False


def dry_run(args) -> bool:
    """Whether `git clean` was asked only to list: -n or --dry-run among its options (-fdn too), not a pattern of -e."""
    listed = skip = False
    for w in args:
        if skip:
            skip = False
        elif w == "--":
            break
        elif w.startswith("--no-d"):
            return False
        elif w in GIT_VALUE_OPTS:
            skip = True
        elif w == "--dry-run" or re.fullmatch(r"-[dfiqxX]*n[dfiqxXn]*", w):
            listed = True
        elif re.fullmatch(r"-[dfiqxXn]+e", w):
            skip = True
    return listed


def in_place(words) -> bool:
    """sed or perl editing in place: -i, -i.bak, -pi, -pi.bak, --in-place, --in-place=.bak."""
    for i, w in enumerate(words):
        if base_name(w) in IN_PLACE:
            return any(INPLACE.match(a) for a in words[i + 1:])
    return False


def copy_args(args):
    """(the plain arguments of a copy, the destinations an option names). Options, a redirect with its target, and
    a comment are not arguments."""
    plain, dest, i = [], [], 0
    while i < len(args):
        a = args[i]
        if a.startswith("#"):
            break
        if REDIR_WORD.match(a):
            i += 2
            continue
        if a.lower().startswith("--target-directory="):
            dest.append(a.split("=", 1)[1])
        elif DEST_OPT.match(a) and i + 1 < len(args):
            dest.append(args[i + 1])
            i += 1
        elif not a.startswith("-"):
            plain.append(a)
        i += 1
    return plain, dest


def stage_writes(raws, words, inside: bool, fed_dir: bool, fed_file: bool) -> bool:
    """One pipeline stage: its words as written and without quotes. `fed_dir`, `fed_file`: an earlier stage of the pipe
    named the folder, or the file. A writer writes the protected file only when the file (or its folder) is an
    argument of that writer's own stage, or the writer takes its arguments from the pipe (xargs, or a remover
    with none of its own)."""
    verb, args, sure = command_of(raws, words)
    if verb == "git":
        return git_writes(args, inside)
    named = any(names_file(w) for w in words)
    if sure and not (verb == "find" and any(a in FIND_RUNS for a in args)):
        writer = verb in NAME_WRITERS or (verb in IN_PLACE and in_place([verb] + args))
        copied = args if verb in COPIERS else None
    else:  # which word runs is not known: a writer anywhere in the stage counts
        writer = in_place(words) or bool(WRITERS.search(" ".join(raws)))
        ci = next((k for k, w in enumerate(words) if base_name(w) in COPIERS), None)
        copied = None if ci is None else words[ci + 1:]
    piped = any(base_name(w) == "xargs" for w in words[:len(words) - len(args)])
    if writer and (named or (fed_file and piped)):
        return True
    if copied is not None:  # copying it away is a read; copying onto it, or into its folder, is a write
        plain, dest = copy_args(copied)
        if any(names_file(w) or dir_target(w, inside) for w in (dest if dest else plain[1:])):
            return True
    if verb in REMOVERS:
        if any(dir_target(w, inside) for w in args) or fed_dir:
            return True
        return fed_file and not [w for w in args if not w.startswith("-")]
    if verb == "find" and (named or any(dir_target(w, inside) for w in args)):
        if "-delete" in args:
            return True
        for a, b in zip(args, args[1:]):
            if a in FIND_RUNS and base_name(b) in REMOVERS:
                return True
    return False


def line_writes(seg: str, inside: bool):
    """(whether one command writes a protected file, `inside` after it). The command is cut into the stages of its pipe."""
    pairs = [(r, u) for r, u in ((t, t if t in (SUBST, "{", ")") else unquote(t)) for t in WORD.findall(OPERATOR.sub(lambda m: " " + m.group(0) + " ", seg))) if u]
    for (_, a), (_, b) in zip(pairs, pairs[1:]):
        if REDIR_WORD.match(a) and is_file(b):  # a redirect onto the file under another spelling
            return True, inside
    fed_dir = fed_file = False
    raws, words = [], []
    for r, u in pairs + [("|", "|")]:
        if u != "|":
            raws.append(r)
            words.append(u)
            continue
        verb, args, _ = command_of(raws, words)
        if verb in CD:
            inside = any(dir_target(a, False) for a in args)
        elif stage_writes(raws, words, inside, fed_dir, fed_file):
            return True, inside
        fed_dir = fed_dir or any(dir_target(x, inside) for x in words)
        fed_file = fed_file or any(names_file(x) for x in words)
        raws, words = [], []
    return False, inside


def segment_writes(seg: str, inside: bool):
    """One command of the line, and each command substitution in it ($(...), `...`) as a command of its own."""
    pieces = SUBSHELL.split(seg)
    hit, inside = line_writes(f" {SUBST} ".join(pieces), inside)
    if hit:
        return True, inside
    for piece in pieces[1:]:
        if HINT.search(piece) or inside:
            if line_writes(piece, inside)[0]:
                return True, inside
    return False, inside


def shell_writes(cmd: str) -> bool:
    if HINT is None or not HINT.search(cmd or ""):  # the cheap check first; most commands stop here
        return False
    text = strip_heredoc_bodies(cmd)
    joined = JOINED.sub(" ", text)  # bash reads `rm \` and the next line as one command, PowerShell (and bash in a comment) as two
    return text_writes(text) or (joined != text and text_writes(joined))


def text_writes(text: str) -> bool:
    hidden = strip_messages(text)
    cmd = hidden.translate(SHOW)
    if not HINT.search(cmd):
        return False
    if NAMED.search(cmd) and REDIRECT.search(cmd):
        return True
    for separator in (SEPARATOR, SEPARATOR_ALL) if "\\&" in hidden else (SEPARATOR,):
        inside = False
        for seg in separator.split(hidden):
            seg = seg.translate(SHOW)
            if not HINT.search(seg) and not inside:
                continue
            hit, inside = segment_writes(seg, inside)
            if hit:
                return True
    return False


def blocked(data: dict) -> bool:
    """Whether to refuse a call. A call of an odd shape raises TypeError: decide() then refuses it when it names a
    protected file."""
    if PATH is None:
        return False
    tool = typed(typed(data, dict).get("tool_name") or "", str)
    if tool not in ("Bash", "PowerShell", "Edit", "Write", "NotebookEdit", "MultiEdit"):
        return False  # Read, Grep and the rest only read
    inp = typed(data.get("tool_input") or {}, dict)
    if tool in ("Bash", "PowerShell"):
        return shell_writes(typed(inp.get("command") or "", str))
    return is_file(typed(inp.get("file_path") or inp.get("notebook_path") or "", str))


def typed(value, kind):
    if not isinstance(value, kind):
        raise TypeError(f"{type(value).__name__} where {kind.__name__} belongs")
    return value


def selftest() -> int:
    if not (Path(__file__).resolve().parent / "test_graph_readonly.py").is_file():
        print("graph_readonly selftest: not run, its cases are in hooks/test_graph_readonly.py of the Foundry repository")
        return 2
    from test_graph_readonly import cases
    return cases()


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        return selftest()
    return run(sys.stdin.buffer.read().decode("utf-8", "replace"))


def run(raw: str) -> int:
    """One tool call, as the harness sent it: what pre_tool.py calls too."""
    load_profile()
    return decide(raw)


def decide(raw: str, err=None) -> int:
    """A call that names no protected file runs at once. One that does is decided, and if the hook cannot read it
    (bad JSON, an odd shape) it fails closed: exit 2. A JSON \\u escape could spell the name, so that input is parsed."""
    if HINT is None:
        return 0
    if not HINT.search(raw) and "\\u" not in raw.lower():
        return 0
    err, data = err or sys.stderr, None
    try:
        data = json.loads(raw)
        stop = blocked(data)
    except Exception as e:
        decoded = "" if data is None else json.dumps(data, ensure_ascii=False, default=str)
        if not any(rx.search(t) for rx in (NAMED, DIRTAIL) if rx is not None for t in (raw, decoded)):
            return 0
        print(f"graph_readonly could not read this call ({type(e).__name__}) and it names a protected file or its "
              "folder, so it is refused. " + REASON, file=err)
        return 2
    if stop:
        print(REASON, file=err)
        return 2
    return 0


configure()

if __name__ == "__main__":
    sys.exit(main())
