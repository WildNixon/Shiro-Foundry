"""How the hooks beside this file read a shell command: where a heredoc's data lies, the simple commands of a text,
and which word of a command is the program it runs. Both hooks import it, so it is copied with either of them.

It is no hook of its own and decides nothing. Standard library only.
"""
import re

ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")  # VAR=value before a command
ARRAY = re.compile(r"\([^()$`]*\)")  # what follows NAME= in NAME=(a b)
REDIR_WORD = re.compile(r"[0-9&]*>[>|]?$")  # a redirect that stands as a word of its own: its target is the next word

# words that stand before a command and run it, with their options: (letters that take no value, letters that do)
WRAPPERS = {
    **dict.fromkeys(("if", "then", "else", "elif", "do", "while", "until", "!", "{", "builtin", "nohup", "winpty"), ("", "")),
    "command": ("p", ""), "exec": ("cl", "a"), "time": ("pvaq", "fo"), "env": ("i0v", "uC"), "nice": ("", "n"),
    "sudo": ("AbEHikKnPSs", "ugCDhprtTR"), "doas": ("Lns", "aCu"), "setsid": ("cfw", ""), "stdbuf": ("", "ioe"),
    "ionice": ("t", "cn"), "timeout": ("v", "ks"), "gtimeout": ("v", "ks"), "xargs": ("0rtpxo", "nPILdsEa")}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "ash", "fish", "pwsh", "powershell", "cmd"}
EVALS = {"eval", "iex", "invoke-expression"}
# words after which any later word may be a command: shells, blocks, and programs that run their arguments
RUNNERS = SHELLS | EVALS | {
    "}", "for", "case", "select", "switch", "function", "try", "catch", "finally", "trap", "coproc", "%", "foreach",
    "foreach-object", "call", "start", "invoke-command", "icm", "start-process", "saps", "start-job", "busybox", "toybox",
    "wsl", "ssh", "su", "runuser", "chroot", "flock", "watch", "parallel", "strace", "ltrace", "script", "unbuffer",
    "chrt", "taskset", "numactl", "docker", "podman", "kubectl", "nsenter", "unshare", "systemd-run", "npx", "uv",
    "poetry", "pipenv", "conda", "direnv", "chronic", "caffeinate", "fakeroot", "entr"}


def base_name(word: str) -> str:
    """A command word in lower case, without its folder and .exe."""
    base = re.split(r"[\\/]", word)[-1].lower()
    return base[:-4] if base.endswith(".exe") else base


def lead(words):
    """(where the program's own word stands in a simple command, how sure that is). The words are without quotes.
    Past VAR=value, a redirect that comes first, and the WRAPPERS with their options:
    "command": that word is the program. "runner": it is one of RUNNERS, and any later word may be a command.
    "unsure": a wrapper has an option this table does not know, so any later word may be the command.
    The place is len(words) when there is no program at all."""
    i, n = 0, len(words)
    while i < n:
        w = words[i]
        if ASSIGN.match(w):
            i += 1
            continue
        if REDIR_WORD.match(w) or w in ("<", "<<", "<<-", "<<<"):
            i += 2
            continue
        if w.startswith("<"):
            i += 1
            continue
        name = base_name(w)
        if name in RUNNERS:
            return i, "runner"
        if w.startswith("-"):
            return i, "unsure"
        if name not in WRAPPERS:
            return i, "command"
        flags, valued = WRAPPERS[name]
        i += 1
        while i < n and len(words[i]) > 1 and words[i].startswith("-"):
            opt = words[i][1:]
            i += 1
            if opt == "-":
                break
            k = next((k for k, c in enumerate(opt) if c not in flags), None)
            if k is None:
                continue
            if opt[k] not in valued:
                return i, "unsure"
            if k == len(opt) - 1:
                i += 1  # its value is the next word
        if name in ("timeout", "gtimeout") and i < n and words[i][:1] in tuple("0123456789.$"):
            i += 1  # how long
    return n, "command"


# a heredoc start (<<EOF, <<-EOF, <<'EOF', << "EOF"); not a here-string (<<<). The word must end where the shell
# word ends, so `<<E"OF"`, `<<EOF-1`, `<<E$x` or `<<EOF.x` give no match and fail closed
HEREDOC = re.compile(r"(?<!<)<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2(?=[\s;&|<>()]|$)")
# a run of characters that mean nothing to read_commands, by the quote they stand in: taken in one step, so a long
# word (a file's data on the command line) costs no more than its length
PLAIN = {"sq": re.compile(r"[^']+"), "dq": re.compile(r"[^\\\"`$]+"), None: re.compile(r"[^\s\\\"'`$#;|&()<>]+")}
# characters after which a `#` starts a comment (a word start)
WORD_BREAK = " \t;&|()<>"


def heredoc_openers(line: str, stack: list):
    """The `<<` that bash reads as heredoc openers on one command line, skipping any inside quotes or after an
    unquoted comment `#`. `stack` carries the quote and `$(` state across lines and is updated in place. Returns a
    list of (tabs, word), or None for a `<<` in code that HEREDOC cannot read whole (fail closed)."""
    found, i, n = [], 0, len(line)
    while i < n:
        top = stack[-1] if stack else None
        c = line[i]
        if top == "sq":
            if c == "'":
                stack.pop()
            i += 1
            continue
        if c == "\\":
            i += 2
            continue
        if top == "dq":
            if c == '"':
                stack.pop()
            elif line.startswith("$(", i):
                stack.append(0)
                i += 2
                continue
            elif c == "`":
                stack.append("bt")
            i += 1
            continue
        # code: the top level, inside $( ) (an int: its open-paren depth) or inside backticks
        if c == "'":
            stack.append("sq")
        elif c == '"':
            stack.append("dq")
        elif c == "`":
            if top == "bt":
                stack.pop()
            else:
                stack.append("bt")
        elif line.startswith("$(", i):
            stack.append(0)
            i += 2
            continue
        elif c == "(" and isinstance(top, int):
            stack[-1] += 1
        elif c == ")" and isinstance(top, int):
            if top:
                stack[-1] -= 1
            else:
                stack.pop()
        elif c == "#" and (i == 0 or line[i - 1] in WORD_BREAK):
            break  # a comment runs to the end of the line
        elif line.startswith("<<<", i):
            i += 3
            continue
        elif line.startswith("<<", i):
            m = HEREDOC.match(line, i)
            if not m:
                return None
            found.append((bool(m.group(1)), m.group(3)))
            i = m.end()
            continue
        i += 1
    return found


def strip_heredoc_bodies(cmd: str) -> str:
    """The lines of a heredoc are data, not commands: a test file written with `cat > f <<EOF` whose data has a line
    starting `python -` must not be blocked. Drop each body (up to its delimiter line) and keep every command line,
    so `python - <<EOF` itself is still matched.

    A `<<word` with no delimiter line is not a heredoc we can trust (a shift in `$((x<<y))`, a `<<EOF` inside quotes
    or a comment), so the hook fails closed: if any heredoc is left open at the end, the whole command is checked
    as it came. A CRLF delimiter line (`EOF\\r`) still ends its body: a trailing \\r is ignored.

    A `<<` inside quotes or a comment opens nothing (heredoc_openers), so it cannot swallow the lines up to a later
    real heredoc's end. A `<<word` that HEREDOC cannot read whole keeps every line. An opener line ending in a
    backslash joins the next line in bash, so it keeps every line too."""
    lines, out, ends, stack = (cmd or "").split("\n"), [], [], []
    for line in lines:
        if ends:
            tabs, word = ends[0]
            end = line.rstrip("\r")
            if (end.lstrip("\t") if tabs else end) == word:
                ends.pop(0)
            continue
        out.append(line)
        ends = heredoc_openers(line, stack)
        if ends is None or (ends and line.rstrip("\r").endswith("\\")):
            return cmd or ""
    if ends:  # an unterminated <<word: keep every line (fail closed)
        return cmd or ""
    return "\n".join(out)


def simple_commands(text: str) -> list:
    """The simple commands of a shell text, each a list of its words with the quotes taken off. Redirections and
    their targets are left out. Text inside quotes is one word and never a command, but a `$( )` inside double
    quotes is read as code, as the shell does."""
    return read_commands(text)[0]


def read_commands(text: str):
    """(simple_commands(text), whether every quote in it was closed). A text that leaves one open was not read as
    its shell will read it."""
    done, words, word, target, stack, i, n = [], [], None, False, [], 0, len(text)
    kept = []  # the words of the commands that wait outside a `$( )` or backticks

    def end_word():
        nonlocal word, target
        if word is not None and not target:
            words.append(word)
        if word is not None:
            target = False
        word = None

    def end_command():
        nonlocal words, target
        end_word()
        target = False
        if words:
            done.append(words)
        words = []

    def enter(mark):
        nonlocal words, word, target
        kept.append((words, (word or "") + "$()", target))
        words, word, target = [], None, False
        stack.append(mark)

    def leave():
        nonlocal words, word, target
        end_command()
        stack.pop()
        words, word, target = kept.pop()

    while i < n:
        c, top = text[i], stack[-1] if stack else None
        run = PLAIN[top if top in ("sq", "dq") else None].match(text, i)
        if run:
            word = (word or "") + run.group()
            i = run.end()
            continue
        if top == "sq":
            stack.pop()
        elif c == "\\" and i + 1 < n:
            i += 1
            if text[i] == "\r" and text[i + 1:i + 2] == "\n":
                i += 1
            if text[i] != "\n":  # a backslash-newline joins two lines
                word = (word or "") + ("" if text[i] in " \"'$`" else "\\") + text[i]
        elif text.startswith("$(", i):
            enter(0)
            i += 1
        elif c == "`":
            leave() if top == "bt" else enter("bt")
        elif top == "dq":
            if c == '"':
                stack.pop()
            else:
                word += c
        elif c in "\"'":
            word = word or ""
            stack.append("dq" if c == '"' else "sq")
        elif c == "#" and word is None:
            while i < n and text[i] != "\n":
                i += 1
            continue
        elif c in " \t\r":
            end_word()
        elif c == "(" and isinstance(top, int):
            stack[-1] += 1
            end_command()
        elif c == ")" and isinstance(top, int):
            if top:
                stack[-1] -= 1
                end_command()
            else:
                leave()
        elif c == "(" and word and ASSIGN.fullmatch(word) and ARRAY.match(text, i):
            i = ARRAY.match(text, i).end() - 1  # NAME=(a b): a list of words, not a command
            word += "()"
        elif c in "\n;|&()":
            end_command()
        elif c in "<>" and text[i + 1:i + 2] == "(":  # <(...) is a file name to the command: `python <(...)` has a script
            enter(0)
            i += 1
        elif c in "<>":
            if word is not None and word.isdigit():
                word = None  # `2>`: a file descriptor, not an argument
            end_word()
            while i + 1 < n and text[i + 1] in "<>&":
                i += 1
            if text[i - 1:i + 2] == "<<-":
                i += 1
            if text[i] == ">" and text[i + 1:i + 2] == "|":  # >| writes over a file, it is no pipe
                i += 1
            target = True
        else:
            word = (word or "") + c
        i += 1
    closed = not any(s in ("sq", "dq") for s in stack)
    while kept and stack:
        if stack[-1] in ("sq", "dq"):
            stack.pop()
        else:
            leave()
    end_command()
    return done, closed
