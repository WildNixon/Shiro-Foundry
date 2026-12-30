"""PreToolUse hook entry for both hooks: one python start for a tool call instead of one for each hook.

    <python> pre_tool.py                    every hook that lies beside this file
    <python> pre_tool.py graph_readonly     only the hooks named (graph_readonly, no_python_stdin)

It reads the call, looks at its text, and loads a hook only when the text could matter to it: no_python_stdin when
the command has the letters `py`, graph_readonly when a command has a word or a redirect that can write a file, or
the call edits a file. Most calls match neither and end there. This check only skips work: a hook it loads decides
by itself, and what cannot be read here goes to the hook as it came.

Exit 2 with the reasons on stderr when a hook refuses the call; 1 when one could not be loaded (it is inactive and
says so; the call runs); else 0. The scripts no_python_stdin.py and graph_readonly.py still run on their own, for
settings that name them. Keep this file small: python compiles it anew at every call, the others only once.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = ("no_python_stdin", "graph_readonly")
# every word graph_readonly counts as a writer, and the git verbs that write (test_pre_tool.py compares the two lists)
WRITING = frozenset(
    "rm rmdir rd del erase unlink shred mv move ren rename remove-item ri move-item mi rename-item rni cp copy copy-item "
    "cpi xcopy robocopy rsync install tee truncate dd patch touch set-content add-content clear-content out-file new-item "
    "sc ac ni sed gsed perl find checkout restore clean stash apply".split())
# a redirect that writes no file: 2>&1, >/dev/null
HARMLESS = re.compile(r">>?[ \t]*(?:&[0-9-]|/dev/null)(?=[\s;|&)]|$)")


def matters(name: str, tool, command) -> bool:
    """Whether the hook has to look at this call. command is None for a call that is no readable shell command."""
    if tool in ("Read", "Grep", "Glob"):
        return False
    if name == "no_python_stdin":
        if command is None:
            return False
        return "py" in re.sub(r"\\\r?\n|[\"'\\]", "", command).lower()
    if command is None:
        return True
    text = re.sub("[\"']", "", command).lower()
    return ">" in HARMLESS.sub(" ", text) or not WRITING.isdisjoint(re.split(r"[^a-z0-9_-]+", text))


def main(argv) -> int:
    raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    tool = command = None
    try:
        call = json.loads(raw)
        tool = call["tool_name"]
        if tool in ("Bash", "PowerShell") and isinstance(call["tool_input"]["command"], str):
            command = call["tool_input"]["command"]
    except Exception:
        pass
    code = 0
    for name in [a[:-3] if a.endswith(".py") else a for a in argv[1:]] or HOOKS:
        if name not in HOOKS:
            print(f"pre_tool hook: no hook is called {name}", file=sys.stderr)
            code = code or 1
        elif matters(name, tool, command) and os.path.isfile(os.path.join(HERE, name + ".py")):
            try:
                if HERE not in sys.path:
                    sys.path.insert(0, HERE)
                hook = __import__(name)
                if not hasattr(hook, "run"):
                    raise RuntimeError(f"{name}.py is from an earlier version; copy it again (install.py --hooks --force)")
                code = max(code, hook.run(raw))
            except Exception as e:
                print(f"{name} hook inactive: {type(e).__name__}: {e}", file=sys.stderr)
                code = code or 1
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
