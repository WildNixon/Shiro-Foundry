"""Tests for pre_tool.py, the one entry that runs both hooks.

    <python> test_pre_tool.py

- its cheap check never skips a call that a hook would refuse: every refused case of the two hooks' own tests, and
  every writer graph_readonly knows;
- it refuses what either hook refuses, with that hook's reason, and with both reasons when both do;
- it runs only the hooks that lie beside it, or only those named; one that cannot be loaded is reported, and the
  call runs;
- a call that matters to neither loads neither, and ends in about the time a bare python takes to start.
Everything it writes is in a temp folder.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import graph_readonly  # noqa: E402
import no_python_stdin  # noqa: E402
import pre_tool  # noqa: E402
import test_graph_readonly  # noqa: E402
import test_no_python_stdin  # noqa: E402


def refused_by(module, run_cases) -> list:
    """The commands that `module` refuses while its own test cases run."""
    seen, real = [], module.blocked

    def spy(what, *rest):
        hit = real(what, *rest)
        cmd = what if isinstance(what, str) else (what.get("tool_input") or {}).get("command")
        if hit and cmd and not rest:
            seen.append(cmd)
        return hit

    module.blocked, out, sys.stdout = spy, sys.stdout, io.StringIO()
    try:
        run_cases()
    finally:
        module.blocked, sys.stdout = real, out
    return seen


def main() -> int:
    ok, bad = [], []

    def expect(name, cond, detail=""):
        (ok if cond else bad).append(name)
        print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f": {detail}"))

    for module, run_cases in ((no_python_stdin, test_no_python_stdin.cases), (graph_readonly, test_graph_readonly.cases)):
        name = module.__name__
        cmds = refused_by(module, run_cases)
        skipped = [c[:80] for c in cmds if not pre_tool.matters(name, "Bash", c)]
        expect(f"the cheap check passes on every command {name} refuses in its own tests ({len(cmds)})",
               len(cmds) > 50 and not skipped, skipped[:5])
    known = (graph_readonly.REMOVERS | graph_readonly.COPIERS | graph_readonly.FILE_WRITERS | graph_readonly.NAME_WRITERS
             | graph_readonly.GIT_PATH_VERBS | {"find"})
    expect("its words are every writer graph_readonly knows", known <= pre_tool.WRITING, known - pre_tool.WRITING)
    for cmd in ("ls -la", "git status", "git log --oneline 2>&1 | head", "grep -rn x docs 2>/dev/null", "cat docs/flow/road.graph.json"):
        expect(f"`{cmd}` matters to neither hook", not any(pre_tool.matters(h, "Bash", cmd) for h in pre_tool.HOOKS))
    expect("a redirect to a file beside a harmless one still matters", pre_tool.matters("graph_readonly", "Bash", "a 2>/dev/null >x")
           and pre_tool.matters("graph_readonly", "Bash", "a >/dev/nullx"))

    tmp = Path(tempfile.mkdtemp(prefix="hook-test-")).resolve()
    env = {k: v for k, v in os.environ.items() if not k.startswith("FOUNDRY_")}
    env.update(CLAUDE_PROJECT_DIR=str(tmp), FOUNDRY_ROOT=str(tmp))
    try:
        def install(folder, *files):
            (tmp / folder).mkdir()
            for f in files:
                shutil.copy2(HERE / f, tmp / folder / f)
            return tmp / folder / "pre_tool.py"

        def run(script, payload, *args, options=()):
            text = payload if isinstance(payload, str) else json.dumps(payload)
            r = subprocess.run([sys.executable, *options, str(script), *args], input=text.encode("utf-8"), capture_output=True,
                               env=env, timeout=60)
            return r.returncode, r.stderr.decode("utf-8", "replace")

        def bash(command):
            return {"tool_name": "Bash", "tool_input": {"command": command}}

        g = "docs/flow/road.graph.json"
        both = install("both", "pre_tool.py", "_shell.py", "no_python_stdin.py", "graph_readonly.py")
        stdin_mark, graph_mark = "reads the script from stdin", "flow.py graph"
        for what, call, marks in (("a python fed on stdin", bash("python - <<EOF\nx\nEOF"), (stdin_mark,)),
                                  ("a write of the graph", bash(f"rm {g}"), (graph_mark,)),
                                  ("an Edit of the graph", {"tool_name": "Edit", "tool_input": {"file_path": g}}, (graph_mark,)),
                                  ("both in one command", bash(f"python -; rm {g}"), (stdin_mark, graph_mark)),
                                  ("malformed input that names the graph", "{not json " + g, (graph_mark,)),
                                  ("an odd shape that names the graph", {"tool_name": "Bash", "tool_input": {"command": [f"rm {g}"]}}, (graph_mark,))):
            rc, err = run(both, call)
            expect(f"{what} is refused (exit 2), with the hook's reason", rc == 2 and all(m in err for m in marks), f"{rc} {err}")
        for what, call in (("ls", bash("ls")), ("an ordinary python", bash("python x.py")), ("a write elsewhere", bash("rm x")),
                           ("a read of the graph", bash(f"grep -c move {g}")), ("an Edit elsewhere", {"tool_name": "Edit", "tool_input": {"file_path": "a.md"}}),
                           ("a list", [1]), ("nothing", ""), ("null", None)):
            rc, err = run(both, call)
            expect(f"{what} runs (exit 0), in silence", rc == 0 and not err, f"{rc} {err}")
        rc, err = run(both, bash("python -"), "graph_readonly")
        rc2, err2 = run(both, bash(f"rm {g}"), "graph_readonly.py")
        expect("with a hook named, only that one runs", rc == 0 and not err and rc2 == 2, f"{rc} {err} {rc2} {err2}")
        rc, err = run(both, bash("ls"), "graph_readnly")
        expect("a hook name it does not know is reported (exit 1: the call runs)", rc == 1 and "graph_readnly" in err, f"{rc} {err}")
        one = install("one", "pre_tool.py", "_shell.py", "no_python_stdin.py")
        rc, err = run(one, bash(f"rm {g}"))
        rc2, _ = run(one, bash("python -"))
        expect("a hook that is not beside it does not run, the other does", rc == 0 and not err and rc2 == 2, f"{rc} {err} {rc2}")
        lame = install("lame", "pre_tool.py", "no_python_stdin.py", "graph_readonly.py")
        rc, err = run(lame, bash(f"rm {g}"))
        expect("a hook that cannot be loaded is reported as inactive (exit 1: the call runs), with no traceback",
               rc == 1 and "graph_readonly hook inactive" in err and "_shell" in err and "Traceback" not in err, f"{rc} {err}")

        old = install("old", "pre_tool.py", "_shell.py")
        (old.parent / "graph_readonly.py").write_text("def main():\n    return 0\n", encoding="utf-8")
        rc, err = run(old, bash(f"rm {g}"))
        expect("a hook file from an earlier version is named, with what to do (exit 1)", rc == 1 and "--force" in err and "Traceback" not in err, f"{rc} {err}")

        # an unrelated command: neither hook, nor the profile's reader, is loaded, and it costs little over a bare start
        rc, err = run(both, bash("ls -la"), options=("-X", "importtime"))
        loaded = {line.rsplit("|", 1)[-1].strip() for line in err.splitlines() if "|" in line}
        expect("an unrelated command loads neither hook, nor their reader, nor tomllib", rc == 0 and "json" in loaded
               and not loaded & {"graph_readonly", "no_python_stdin", "_shell", "tomllib", "foundry_profile"}, sorted(loaded))

        def best(*args):
            took = []
            for _ in range(8):
                t0 = time.perf_counter()
                subprocess.run([sys.executable, *args], input=json.dumps(bash("ls -la")).encode("utf-8"), capture_output=True, env=env)
                took.append(time.perf_counter() - t0)
            return min(took)

        bare, entry = best("-c", "pass"), best(str(both))
        expect(f"... and ends within four bare python starts and 0.2 s (bare {bare * 1000:.0f} ms, entry {entry * 1000:.0f} ms)",
               entry < bare * 4 + 0.2)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"test_pre_tool: {len(ok)} ok, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
