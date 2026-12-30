"""Tests for the graph_readonly PreToolUse hook as a project's settings run it.

    <python> test_graph_readonly.py

Takes the hook command from settings.example.json beside this file (or the project's .claude/settings.json when
installed there), fills in this interpreter, and runs it in the harness's hook shell with CLAUDE_PROJECT_DIR set
to a scratch copy that has the hook file and to one that does not:
- a missing hook file lets every call run (exit 0);
- with the file, an Edit or Write of the road graph or its edit log is blocked (exit 2), in a worktree's copy too;
- a shell command that writes either file is blocked; one that reads or commits it runs;
- the same file under another spelling (`..`, a trailing dot, an NTFS stream) is blocked; a command that replaces
  the file through its folder without naming it (rm -rf, cp into it, git checkout of it) is blocked, and one that
  reads the folder runs; lines built to be slow are decided at once;
- the settings entry matches the edit tools and both shells;
- a project whose profile lists other files protects those instead; a profile module that cannot be imported
  leaves the defaults in force and crashes nothing, and so does one whose load() exits (a strict load) or is from
  before load(start, strict=False);
- a project that moves paths.flow moves the protection (with the module found through paths.tools, and with no
  module at all, from the toml file alone); a generic file name in hooks.protect is matched in a shell command by
  its path tail;
then runs the hook's own selftest. Everything it writes is in a temp folder. Each run names its scratch project
in FOUNDRY_ROOT as well as CLAUDE_PROJECT_DIR, so the profile is never looked for in a repository the temp folder
may lie in.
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
import graph_readonly as gr  # noqa: E402
from test_no_python_stdin import hook_entry, hook_shell  # noqa: E402


def cases() -> int:
    """On the default protected files, whatever the project's profile says; then on a list of its own."""
    gr.configure(gr.DEFAULT_PROTECT, gr.DEFAULT_PREFIX)
    g, l = "docs/flow/road.graph.json", "docs/flow/road.edits.jsonl"
    bad_paths = [g, l, "D:\\my project\\docs\\flow\\road.graph.json",
                 "D:/x/.claude/worktrees/w/docs/flow/road.edits.jsonl", "/repo/docs/flow/ROAD.GRAPH.JSON", g + ".tmp"]
    good_paths = ["docs/flow/readme.md", "docs/flow/road.graph.json.md", "tools/flow_graph.py", "out/flow/graph.json",
                  "notes/road.graph.json", "docs/flow2/road.graph.json", ""]
    bad_cmds = [f"echo x > {g}", f"echo x >> \"{l}\"", f"jq . a.json >{g}", f"cat a | tee {g}", f"sed -i 's/a/b/' {g}",
                f"rm {g}", f"rm -f {g} {l}", f"mv {g} /tmp/x", f"cp /tmp/x {g}", f"git checkout -- {g}",
                f"git restore {l}", f"git -C . checkout main -- {g}", f"Set-Content -Path {g} -Value x",
                f"'x' | Out-File {g}", f"Add-Content {l} 'x'", f"Remove-Item {g}", f"Copy-Item x.json {g}",
                "cd docs/flow && rm road.graph.json", f"truncate -s 0 {l}", f"ls; echo x 2> {g}",
                f"git stash push {g}", f"perl -pi -e 's/a/b/' {g}", f"cat <<EOF > {g}\n{{}}\nEOF"]
    good_cmds = [f"cat {g}", f"git show main:{g}", f"git log -- {g} {l}", f"git diff {g}", f"git add {g} {l}",
                 f"git commit -m \"Map: graph edit 12 (M2 after M1)\" {g} {l}", f"grep -n M2 {g}", f"cp {g} /tmp/copy.json",
                 f"python tools/flow.py graph link M1 M2 --by \"{gr.DEFAULT_PREFIX} ID:MGR-1 SIG:X\"",
                 "python tools/flow.py graph verify",
                 f"git commit -m \"do not rm {g} by hand\"", f"wc -l {l}", f"Get-Content {g}", f"head -3 {l} | cut -c1-80",
                 "rm out/flow/graph.json", "echo x > out/flow/brief.json", f"sha256sum {g} > /tmp/sum.txt",
                 f"cat > notes.md <<'EOF'\nnever rm {g}\nEOF", f"Copy-Item {g} C:/tmp/copy.json"]
    # a quoted path with spaces, each writer, bash and PowerShell forms
    mg, ml = "D:/my project/" + g, "D:\\my project\\docs\\flow\\road.edits.jsonl"
    for p in (mg, ml, "/d/my project/" + g):
        for q in ('"', "'"):
            s = q + p + q
            bad_cmds += [f"rm {s}", f"rm -f {s}", f"echo x > {s}", f"echo x >> {s}", f"cp x.json {s}", f"mv x.json {s}",
                         f"sed -i 's/a/b/' {s}", f"cat a | tee {s}", f"git checkout main -- {s}", f"truncate -s 0 {s}",
                         f"Set-Content -Path {s} -Value x", f"Set-Content {s} 'x'", f"Add-Content {s} 'x'",
                         f"'x' | Out-File {s}", f"'x' | Out-File -FilePath {s}", f"Remove-Item {s}",
                         f"Remove-Item -LiteralPath {s} -Force", f"Copy-Item x.json {s}", f"Move-Item x.json {s}",
                         f"Clear-Content {s}", f"New-Item -Force {s}", f"del {s}"]
        good_cmds += [f"cat \"{p}\"", f"Get-Content \"{p}\"", f"cp \"{p}\" /tmp/copy.json",
                      f"Copy-Item \"{p}\" C:/tmp/copy.json", f"git log -- \"{p}\""]
    good_cmds += [f"git commit -m \"never rm {g} by hand\"", f"echo \"don't rm {g}\" > notes.md"]
    # the same file under another spelling: `.` and `..`, trailing dots and spaces, an NTFS stream, any case
    bad_paths += ["docs/progress/../flow/road.graph.json", "docs/flow/./road.graph.json", "docs/flow/road.graph.json.",
                  "docs/flow/road.graph.json::$DATA", "docs\\flow\\road.graph.json . .", "docs/flow/road.graph.json:s",
                  "D:\\repo\\docs\\x\\..\\flow\\ROAD.GRAPH.JSON", "docs/flow./road.edits.jsonl", "docs//flow//road.graph.json",
                  "\\\\?\\D:\\repo\\docs\\flow\\road.graph.json", "docs/flow/road.graph.json.tmp.", "docs/flow/x/../road.graph.json"]
    good_paths += ["docs/flow/../road.graph.json", "docs/flow/road.graph.json/../notes.md", "docs/flow/road.graph.jsonx",
                   "docs/flow/notes.md", "docs/flow", "main:x"]
    # the file replaced through its folder, by a command that never names it
    bad_cmds += ["cp /tmp/road.graph.json docs/flow/", "Copy-Item x docs/flow/", "git checkout main -- docs/flow", "git restore docs/flow",
                 "rm -rf docs/flow", "mv docs/flow elsewhere", "rm -rf ./docs/flow/", "rm -rf docs/flow/*", "rm -rf DOCS\\Flow",
                 "rmdir /s /q docs\\flow", "Remove-Item -Recurse -Force .\\docs\\flow\\", "Move-Item docs/flow C:/tmp/x",
                 "git checkout .", "git checkout -- docs", "git checkout HEAD~1 -- .", "git restore .", "git restore --source=HEAD~2 docs",
                 "git stash push -- docs", "git stash -- docs/flow", "git stash push docs/flow", "git clean -fd docs/flow",
                 "git clean -fdx .", "git rm -r docs/flow", "git mv docs/flow plan", "git reset docs/flow", "git reset -- docs/flow/",
                 "git restore --staged --worktree .", "git checkout main -- :/docs/flow", "git checkout main -- ':(top)docs/flow'",
                 "git checkout main -- 'docs/flow/*.json'", "git -C docs/flow checkout .", "cd docs/flow && rm *",
                 "cd docs/flow && cp /tmp/road.graph.json .", "cd docs/flow && git checkout main -- .", "(cd docs/flow && rm *)",
                 "ls docs/flow | xargs rm", "ls|xargs rm -rf docs/flow", "xargs -n 1 rm -rf docs/flow", "Get-ChildItem docs/flow | Remove-Item",
                 "find docs/flow -delete", "find docs/flow -name '*.json' -exec rm {} +", "sudo rm -rf docs/flow", "env A=1 rm -rf docs/flow",
                 "if true; then rm -rf docs/flow; fi", "x=$(rm -rf docs/flow)", "rm -rf \"D:/my project/docs/flow\"",
                 "Remove-Item -Recurse 'D:\\my project\\docs\\flow'", "robocopy src docs\\flow /E", "rsync -a src/ docs/flow/",
                 "Copy-Item -Destination docs/flow -Path x", "cp -t docs/flow a b", "rm -rf docs/progress/../flow", "rm -rf docs/flow.",
                 # and the file itself under another spelling, in a shell command
                 "echo x > docs/progress/../flow/road.graph.json", "rm docs/flow/./road.graph.json", "rm docs/flow/road.graph.json.",
                 "Set-Content docs/flow/road.graph.json::$DATA x"]
    # reading the folder, committing it, and the everyday git commands that name no path
    good_cmds += ["ls docs/flow", "git status", "git status docs/flow", "git add docs/flow", "git add .", "git diff -- docs/flow",
                  "git diff .", "git log -- docs/flow", "git log -- .", "git show main:docs/flow", "cp -r docs/flow /tmp/backup",
                  "Copy-Item docs/flow/* C:/tmp", "Copy-Item -Recurse docs/flow C:/tmp/b", "robocopy docs\\flow backup /MIR",
                  "git stash", "git stash list", "git stash pop", "git stash show -p", "git stash push -m \"wip on the flow page\"",
                  "git checkout main", "git checkout -b docs", "git checkout docs", "git checkout feature/docs", "git reset --hard",
                  "git reset --hard origin/main", "git reset .", "git restore --staged .", "git restore --staged docs/flow",
                  "git rm --cached -r docs/flow", "git clean -fd", "git checkout main -- docs/ROADMAP.md",
                  "git checkout main -- ':!docs/flow'", "git mv docs/flow/a.md docs/flow/b.md", "grep -r rm docs/flow",
                  "find docs/flow -name '*.json'", "tar czf x.tgz docs/flow", "du -sh docs/flow", "mkdir -p docs/flow",
                  "rm out/flow/x", "rm -rf out/flow", "rm -rf docs/flowers", "rm -rf docs/flow2", "rm docs/flow/notes.md", "rm *",
                  "cd docs/flow && ls", "cd docs/flow && git status", "cd docs/flow && rm notes.md", "cd docs/flow; cd ../..; rm -rf *",
                  "ls docs/flow | grep rm", "cat docs/flow/demo.plan.toml | tee /tmp/x", "git diff --stat docs/flow | cat",
                  "git commit -m \"rm -rf docs/flow is refused now\"", "cp notes.md docs/ROADMAP.md"]
    # --- the second review: forms that got past, and ordinary commands that were refused
    # a copy onto the file is a write wherever the file stands after the source
    bad_cmds += [f"cp /tmp/x {g} 2>/dev/null", f"cp /tmp/x {g} --force", f"cp /tmp/x {g} | cat", f"cp /tmp/x {g} # note",
                 f"Copy-Item x.json {g} -Force", "copy x docs\\flow\\road.graph.json /Y", f"cp -f /tmp/x {g} -v",
                 f"Copy-Item -Destination {g} -Path x.json -Force", f"cp a b {g} 2>&1 | tee log.txt",
                 # sed and perl in place, with a suffix or the long option
                 f"sed -i.bak 's/a/b/' {g}", f"sed --in-place 's/a/b/' {g}", f"sed -i'' 's/a/b/' {g}",
                 f"sed --in-place=.bak s/a/b/ {g}", f"perl -pi.bak -e 's/a/b/' {g}", f"sed -E -i.orig s/a/b/ {g}",
                 # git with its own options before the verb
                 f"git --no-pager checkout main -- {g}", f"git -c core.autocrlf=false checkout -- {g}",
                 f"git --git-dir=.git --work-tree=. checkout -- {g}", f"git --no-pager -C . restore {l}",
                 "git --no-pager restore docs/flow", "git -c a.b=c --no-pager checkout main -- docs/flow",
                 # a shell inside a shell
                 f"bash -c \"rm {g}\"", f"sh -c 'rm {g}'", f"powershell -Command \"Remove-Item {g}\"",
                 "cmd /c \"del docs\\flow\\road.graph.json\"", "powershell -NoProfile -Command \"Remove-Item -Recurse docs/flow\"",
                 "bash -lc \"cd docs/flow && rm *\"", f"eval \"rm {g}\"", f"pwsh -NoLogo -NonInteractive -c \"Set-Content {g} x\"",
                 f"sudo sh -c 'echo x > {g}'", f"bash -c \"sh -c 'rm {g}'\"", "wsl bash -c \"rm -rf docs/flow\"",
                 f"Invoke-Expression \"Remove-Item {g}\"", f"bash --noprofile --norc -e -u -x -v -o pipefail -c \"rm {g}\"",
                 # an escaped quote does not turn the rest of the line into a message
                 f"echo \"5\\\" pipe\"; rm {g}; echo \"x y\"", f"echo 5\\\" pipe; rm {g}; echo \"x y\"",
                 "echo \"a \\\"b\\\" c\" && rm -rf docs/flow && echo \"d e\"",
                 # a wildcard that can match a protected name, or its folder's
                 "git checkout -- '*.json'", "git restore 'docs/*'", "git restore '*'", "git clean -fdx 'docs/fl*'",
                 "rm -rf docs/fl*", "rm docs/*/road.*", "rm docs/flow/road.graph.jso?", "rm docs/flow/*.jsonl",
                 "cd docs/flow && rm *.json", "git rm 'docs/flow/road.*'",
                 # still refused: the file by name, a tree and a path, a writer fed by the pipe
                 f"git checkout {g}", "git checkout main docs/flow", f"ls {g} | xargs rm", f"Get-Item {g} | Remove-Item",
                 "find . -name road.graph.json | xargs sed -i s/a/b/", "find docs/flow -name road.graph.json -delete",
                 f"rm $(echo {g})", f"cat a | tee -a {g}", f"git diff | tee {g}", f"Get-Content a | Set-Content {g}",
                 f"git apply --include={g} fix.patch", f"git stash push -m wip -- {g}"]
    for was in ("git reset docs/flow", "git reset -- docs/flow/"):  # the index only, like the same on the file
        bad_cmds.remove(was)
    good_cmds += [
        # a wildcard that can match no protected name is not the folder
        "git restore '*.py'", "git rm *.pyc", "git checkout -- '*.md'", "git clean -fd '*.o'", "git checkout main -- docs/*.md",
        "rm docs/flow/*.md", "cd docs/flow && rm *.md", "git restore 'tools/*'", "rm -rf out/fl*", "git checkout -- 'docs/*.md'",
        # an option's value is no pathspec; one word after checkout may be a branch
        "git stash push -m docs", "git stash save docs", "git stash push --message docs/flow", "git checkout docs/flow",
        "git checkout docs", "git checkout -b docs/flow", "git restore -s docs tools/x.py", "git checkout -B docs",
        # reading the graph into a pipe whose writer has another target
        f"cat {g} | tee /tmp/copy.json", f"git diff {g} | tee x", f"Get-Content {g} | Set-Content C:/tmp/copy.json",
        f"git log -- {g} | tee /tmp/log.txt", f"jq . {g} | Out-File C:/tmp/pretty.json", f"cat {g} | sed -i s/a/b/ other.txt",
        f"grep -c M1 {g} | xargs echo", f"cat {g} | xargs -n 1 echo",
        # the index only
        f"git restore --staged {g}", f"git reset {g}", f"git rm --cached {g}", "git reset docs/flow", "git reset -- docs/flow/",
        f"git reset -q -- {g} {l}", f"git restore -S {l}",
        # a commit message is never a command, on one line or many
        f"git commit -m \"Map: graph edit 12\n\nnever rm {g} by hand\nsecond line\"",
        "git commit -am 'first line\n\nrm -rf docs/flow would be refused\n' && git status",
        f"git commit --message=\"do not\nrm {g}\" {g}", f"git commit -m \"rm {g}\"", f"git tag -a v1 -m \"cp x {g}\"",
        # a quoted text after -c that is no shell's command
        "grep -c \"rm docs/flow\" notes.md", "bash run.sh | grep -c \"rm docs/flow\"", f"python -c \"print('rm {g}')\"", "git -c \"user.name=rm docs/flow\" status",
        # the copy the other way round, with the same trailing words
        f"cp {g} /tmp/copy.json 2>/dev/null", f"cp {g} /tmp/copy.json --force", f"Copy-Item {g} C:/tmp/copy.json -Force",
        "copy docs\\flow\\road.graph.json C:\\tmp\\copy.json /Y", f"cp {g} /tmp/copy.json # keep a copy",
        f"sed -n 1,5p {g}", f"sed -e s/a/b/ {g} | head", f"perl -ne 'print' {g}", f"git --no-pager diff {g}",
        f"git --no-pager log -- {g}", f"bash -c \"cat {g}\"", f"powershell -Command \"Get-Content {g}\"",
        "bash -c \"ls docs/flow\"", f"echo \"5\\\" pipe\"; cat {g}; echo \"x y\""]
    # --- the third review: a lone &, a tree before a path with no `--`, and a writer's name that is only a word
    bad_cmds += ["git checkout HEAD~1 docs", "git checkout main docs tools", "git checkout HEAD -- docs", "echo hi & rm -rf docs/flow",
                 "cat x & git restore docs", f"sleep 1&rm {g}", f"rm {g} &", f"echo a &> {g}", f"echo a >& {g}", f"ls |& tee {g}",
                 f"rm \"D:/R&D/{g}\"", f"rm a\\&b {g}", f"dir docs\\& del {g}", "cd docs/flow & rm *",
                 # behind a wrapper, with options or without, and after a redirect
                 f"timeout 5 rm {g}", "timeout 5 rm -rf docs/flow", f"stdbuf -o0 tee {g}", f"sudo -u bob rm {g}", f"env -i rm {g}",
                 f"env - rm {g}", f"time -p rm {g}", f"nohup rm {g} &", f"xargs -a l rm {g}", f"ls {g} | sudo xargs -0 rm", f"sudo --user=b rm {g}",
                 "2>/dev/null rm -rf docs/flow", f">/dev/null rm {g}", f"</dev/null rm {g}", f"A=1 rm {g}",
                 # what cannot be told apart counts wherever a writer stands
                 f"if (Test-Path {g}) {{ Remove-Item {g} }}", f"case x in a) rm {g} ;; esac", f"case x in\na ) rm {g};; esac",
                 f"f() {{ rm {g}; }}", f"{{ rm {g}; }}", f"a | {{ tee {g}; }}", f"$RM rm {g}", f"$x = Remove-Item {g}",
                 f"try {{ Remove-Item {g} }} catch {{}}", f"ls x | % {{ rm {g} }}", f"for f in a; do rm {g}; done", f"wsl rm {g}",
                 f"eval rm {g}", f"busybox rm {g}", f"find . -name x -exec tee {g} ;", "} else { rm " + g + " }",
                 # substitutions, before the command and in it
                 f"N=$(rm {g})", f"N=$(date) rm {g}", f"N=`date` rm {g}", f"N=$(a $(b) rm {g})", f"cat a > >(tee {g})", f"diff <(rm {g}) x",
                 "git clean -fd -e -n docs/flow", "git clean -n --no-dry-run docs/flow", "git clean -f docs/flow -- -n"]
    # a command that goes on after a backslash at the end of its line; a PowerShell block with no space in it
    bad_cmds += [f"rm -f \\\n  {g}", "rm -rf \\\r\n  docs/flow", f"sudo \\\nrm \\\n{g}", f"git checkout main -- \\\n  {g}",
                 f"if ($x) {{Remove-Item {g}}}", f"gtimeout 5 rm {g}", f"dir C:\\tmp\\\nrm {g}"]
    good_cmds += [f"rm -f a \\\n && cat {g}", f"cat {g} \\\n  | tee /tmp/copy.json", f"cat > x <<'EOF'\nrm \\\n{g}\nEOF"]
    good_cmds += [f"grep -c move {l}", f"grep -w rm {g}", f"rg move {l}", f"grep -w install README.md {g}", f"echo rm {g}",
                  f"if grep -q move {l}; then echo y; fi", f"! grep -q move {l}", f"time grep -c move {l}", f"sudo grep -w rm {g}",
                  f"timeout 5 grep -c move {l}", f"X=1 grep move {l}", f"(grep -c move {l})", f"{{ grep -c move {l}; }}",
                  f"N=$(grep -c move {l})", f"N=`grep -c move {l}`", f"echo $(grep -c move {l})", f"diff <(grep move {l}) <(grep rm {l})",
                  f"git ls-files {g} | xargs -0 grep -c rm", f"cat {g} # rm it later", f"find . -name move -newer {g}",
                  f"python tools/flow.py graph node M1 --note move {g}", f"while grep -q move {l}; do sleep 1; done",
                  f"rm /tmp/x & cat {g}", f"cp {g} /tmp/a & ls", f"cat \"D:/R&D/{g}\"", f"cat {g} 2>&1 | grep move",
                  "git clean -n docs/flow", "git clean -nfd docs/flow", "git clean -fdn docs/flow", "git clean --dry-run -d docs",
                  "git checkout docs -- tools/x.py", "git checkout docs/flow -- tools/x.py"]
    fails = [("path", p) for p in bad_paths if not gr.blocked({"tool_name": "Edit", "tool_input": {"file_path": p}})]
    fails += [("path", p) for p in good_paths if gr.blocked({"tool_name": "Write", "tool_input": {"file_path": p}})]
    fails += [("cmd", c) for c in bad_cmds if not gr.blocked({"tool_name": "Bash", "tool_input": {"command": c}})]
    fails += [("cmd", c) for c in good_cmds if gr.blocked({"tool_name": "PowerShell", "tool_input": {"command": c}})]
    if not gr.blocked({"tool_name": "NotebookEdit", "tool_input": {"notebook_path": g}}):
        fails.append(("path", "NotebookEdit"))
    # what the hook cannot read is refused only when it names a guarded file
    raws = [(json.dumps([g]), 2), ("[1]", 0), ("null", 0), (json.dumps({"tool_name": ["Bash"], "x": g}), 2),
            (json.dumps({"tool_name": "Edit", "tool_input": {"file_path": [g]}}), 2),
            (json.dumps({"tool_name": "Read", "tool_input": [g]}), 0), ("{not json " + g, 2), ("{not json", 0), ("", 0),
            (json.dumps({"tool_name": "Bash", "tool_input": f"rm {g}"}), 2),  # tool_input a string
            (json.dumps({"tool_name": "Bash", "tool_input": {"command": 7}, "x": g}), 2),  # command a number
            (json.dumps({"tool_name": "Bash", "tool_input": "ls"}), 0),
            (json.dumps({"tool_name": "Bash", "tool_input": "rm -rf docs/flow"}), 2),  # unreadable, and names the folder
            (json.dumps({"tool_name": "Bash", "tool_input": "rm -rf docs/flowers"}), 0),
            (json.dumps({"tool_name": "Bash", "tool_input": {"command": "rm -rf docs/flow"}}).replace("flow", "f\\u006cow"), 2),
            (json.dumps({"tool_name": "Edit", "tool_input": {"file_path": g}}).replace("road", "\\u0072oad"), 2),
            (json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls x"}}), 0)]
    fails += [("raw", r) for r, want in raws if gr.decide(r, io.StringIO()) != want]
    n = len(bad_paths) + len(good_paths) + len(bad_cmds) + len(good_cmds) + 1 + len(raws)

    # a profile's own list: another file is protected, the road graph is not; an empty list protects nothing
    def edit(p):
        return gr.blocked({"tool_name": "Edit", "tool_input": {"file_path": p}})

    def bash(c):
        return gr.blocked({"tool_name": "Bash", "tool_input": {"command": c}})
    gr.configure(["data\\ledger.v1.json", "./LOCKFILE"], "XB2")
    own = [("own list: Edit of the listed file is blocked", edit("C:/repo/data/ledger.v1.json")),
           ("own list: a file at the top of the repo is blocked", edit("LOCKFILE") and edit("/repo/LOCKFILE")),
           ("own list: the road graph is no longer protected", not edit(g) and not bash(f"rm {g}")),
           ("own list: a dot in the name is not a wildcard", not edit("data/ledgerXv1.json")),
           ("own list: a shell write of the listed file is blocked", bash("rm data/ledger.v1.json") and bash("echo x > LOCKFILE")),
           ("own list: a shell read of it runs", not bash("cat data/ledger.v1.json")),
           ("own list: the reason names the files and the profile's badge prefix",
            "data/ledger.v1.json and LOCKFILE are written only" in gr.REASON and "XB2 ID:MGR-" in gr.REASON),
           ("own list: unreadable input naming the file is refused", gr.decide("{not json LOCKFILE", io.StringIO()) == 2)]
    own += [("own list: the folder of a listed file is a target, and reading it runs",
             bash("rm -rf data") and bash("git checkout main -- data") and bash("cp x.json data/") and not bash("ls data")
             and not bash("git add data") and not bash("cp -r data /tmp/copy")),
            ("own list: a file at the top is covered by `git checkout .`, and no folder stands for it",
             bash("git checkout .") and bash("git restore .") and not bash("rm -rf docs/flow") and not bash("git status")),
            ("own list: another spelling of the listed file is blocked",
             edit("data/x/../ledger.v1.json") and edit("data/ledger.v1.json.") and edit("LOCKFILE::$DATA") and not edit("data/../ledger.v1.json"))]
    gr.configure([], "XB2")
    own += [("an empty list protects nothing", not edit(g) and not bash(f"rm {g}") and not bash("rm -rf docs/flow")
             and not bash("git checkout .") and gr.decide("{not json " + g, io.StringIO()) == 0)]
    gr.configure(["docs/flow/road.graph.json"], None, "Ask the manager.")
    own += [("hooks.protect_reason replaces the refusal text", gr.REASON == "Ask the manager." and edit(g) and not edit(l))]
    # a name that is not distinctive is matched in a shell command by its last two path parts
    s = "docs/progress/state.json"
    gr.configure([s, "config.toml"], "XB2")
    own += [("distinctive: two dots or 16 characters; state.json and config.toml are not",
             gr.distinctive("road.graph.json") and gr.distinctive("a-long-ledger.json") and not gr.distinctive("state.json")
             and not gr.distinctive("config.toml")),
            ("generic name: Edit of the file is blocked by path, another state.json is not",
             edit(s) and edit("D:\\repo\\docs\\progress\\state.json") and not edit("out/state.json")),
            ("generic name: a shell write naming its path tail is blocked",
             bash(f"rm {s}") and bash(f"echo x > D:/repo/{s}") and bash("Set-Content docs\\progress\\state.json x")
             and bash("cd docs && sed -i s/a/b/ progress/state.json") and bash(f"rm \"D:/my project/{s}\"")),
            ("generic name: a command that writes some other state.json runs",
             not bash("rm out/state.json") and not bash("echo x > state.json")
             and not bash("rm myprogress/state.json") and not bash("cp a.json build/cache/state.json")),
            ("generic name: reading it runs", not bash(f"cat {s}") and not bash(f"git diff {s}")),
            ("generic name: another spelling of its path is blocked, in Edit and in a shell write",
             edit("docs/progress/./state.json") and edit("docs/x/../progress/state.json.") and bash("rm docs/progress/./state.json")
             and bash("echo x > docs/x/../progress/state.json") and bash("Set-Content docs/progress/state.json::$DATA x")
             and not bash("cat docs/progress/./state.json") and not bash("rm docs/progress/../state.json")),
            ("generic name: its folder is a target too", bash("rm -rf docs/progress") and bash("git restore docs/progress")
             and not bash("ls docs/progress") and not bash("rm -rf out/progress2")),
            ("generic name: unreadable input is refused only when it names the path tail",
             gr.decide("{not json progress/state.json", io.StringIO()) == 2 and gr.decide("{not json state.json", io.StringIO()) == 0
             and gr.decide(json.dumps({"tool_name": "Edit", "tool_input": {"file_path": "D:\\repo\\docs\\progress\\state.json"}}),
                        io.StringIO()) == 2),
            ("a generic name at the top of the repository has only its name, so it is matched at any depth",
             bash("rm config.toml") and bash("echo x > sub/config.toml") and edit("config.toml") and edit("/repo/config.toml"))]
    # what the profile's toml file alone says
    own += [("protect_of: hooks.protect in the file wins", gr.protect_of({"hooks": {"protect": ["a/b.json"]}}, "plan/flow") == ["a/b.json"]),
            ("protect_of: without it, the road graph files under paths.flow",
             gr.protect_of({}, "plan\\flow/") == ["plan/flow/road.graph.json", "plan/flow/road.edits.jsonl"]),
            ("protect_of: a hooks.protect that is no list of paths, or no paths.flow, leaves the defaults",
             gr.protect_of({"hooks": {"protect": "docs"}}, None) == gr.DEFAULT_PROTECT and gr.protect_of({"hooks": 7}, 3) == gr.DEFAULT_PROTECT),
            ("read_toml of a missing file is empty", gr.read_toml("no/such/file.toml") == {})]
    gr.configure_from({"badge_prefix": "kb1", "paths": {"flow": "plan/flow", "tools": "tools/fdy"}})
    own += [("from the toml file alone: paths.flow moves the protection, the reason has the prefix and paths.tools",
             edit("plan/flow/road.graph.json") and not edit(g) and "KB1 ID:MGR-" in gr.REASON and "`tools/fdy/flow.py graph" in gr.REASON)]
    gr.configure_from({"paths": "odd", "hooks": {"protect_reason": 5}, "badge_prefix": 9})
    own += [("from an odd toml file: the defaults", edit(g) and edit(l) and f"{gr.DEFAULT_PREFIX} ID:MGR-" in gr.REASON)]
    # the profile module: a strict load (SystemExit and a line on stderr), one from before `strict`, and one that raises
    class Strict:
        @staticmethod
        def load(start, strict=True):
            if strict:
                print("the profile cannot be read", file=sys.stderr)
                raise SystemExit(2)
            return "lenient"

    class Older:
        @staticmethod
        def load(start):
            return "older"

    class Exits:
        @staticmethod
        def load(start, strict=True):
            print("the profile cannot be read", file=sys.stderr)
            raise SystemExit(2)

    class Raises:
        @staticmethod
        def load(start, strict=True):
            raise RuntimeError("broken")

    was, sys.stderr = sys.stderr, io.StringIO()
    try:
        got = [gr.load_quietly(m, ".") for m in (Strict, Older, Exits, Raises)]
        said = sys.stderr.getvalue()
    finally:
        sys.stderr = was
    own += [("the profile is loaded with strict=False; a module from before it by load(start); a load that exits or "
             "raises gives None and prints nothing into the tool call", got == ["lenient", "older", None, None] and said == "")]
    gr.configure(gr.DEFAULT_PROTECT, gr.DEFAULT_PREFIX)
    # a line built to be slow is still decided at once (each is 100 KB or more)
    import time
    slow = ["git checkout ' " * 20000 + "docs/flow", "rm \"a\" 'b' \" " * 15000 + "docs/flow", "rm -rf " + "a/../" * 30000 + "docs/flow",
            "cp " + "docs/flow " * 20000, "ls docs/flow " + "| x " * 30000 + "| rm", "git status; " * 15000 + "rm -rf docs/flow",
            "rm -rf " + "docs/flow/" * 20000, "git x " + "> a " * 30000 + "docs/flow", "git checkout -- " + ":" * 100000 + "docs/flow",
            "git checkout -- " + ":(" * 50000 + "docs/flow", "rm -rf docs" + "/" * 100000 + "flow", "rm -rf docs/flow" + "." * 100000,
            "$(" * 50000 + "rm -rf docs/flow", "git " + "-C x " * 30000 + "checkout .",
            "echo \"" + "\\\" " * 40000 + f"\"; rm {g}", "echo " + "\\\" " * 40000 + f"; rm {g}", "echo \"" + "\\" * 100001 + f"\" ; rm {g}",
            ("echo \" \\\" \\\" \\\"\n" * 10000) + f"rm {g}", "bash -c \"" * 20000 + f"rm {g}", "bash " + "-x " * 40000 + f"-c \"rm {g}\"",
            "rm docs/flow/" + "*?" * 40000, "git restore " + "'*.py' " * 20000 + "docs", "git commit " + "-m \"a b\" " * 15000 + g,
            "git commit -m \"" + "line\n" * 30000 + f"\" ; rm {g}", "cp " + f"{g} " * 15000, "rm docs/flow/" + "{a,b}" * 20000,
            "x \"a\\\"\" " * 20000 + f"; rm {g}", "git checkout -- '" + "*a" * 300 + "' docs/flow"]
    # each line by itself, in processor time: a line read over and over takes minutes at this length, and a busy host
    # adds nothing to the figure. A whole line takes about half a second.
    worst = (0.0, "")
    for c in (*slow, None):
        t0 = time.process_time()
        bash(c) if c else edit("a/../" * 40000 + g)
        worst = max(worst, (time.process_time() - t0, (c or "an edit of a deep path")[:40]))
    own += [(f"{len(slow) + 1} lines built to be slow are each decided in under 4 s ({worst[0]:.2f} s: {worst[1]!r})", worst[0] < 4.0)]
    own += [("the default reason names both files and the default prefix",
             f"{g} and {l} are written only" in gr.REASON and f"{gr.DEFAULT_PREFIX} ID:MGR-" in gr.REASON)]
    fails += [("profile", name) for name, cond in own if not cond]
    n += len(own)
    for kind, c in fails:
        print("FAIL", kind, repr(c))
    print(f"graph_readonly selftest: {n - len(fails)} ok, {len(fails)} failed")
    return 1 if fails else 0


def main() -> int:
    shell = hook_shell()
    if not shell:
        print("test_graph_readonly: no shell found to run the hook command in; set CLAUDE_CODE_GIT_BASH_PATH")
        return 1
    matcher, cmd = hook_entry("graph_readonly.py")
    tmp = Path(tempfile.mkdtemp(prefix="hook-test-")).resolve()  # its real name (macOS /var, a Windows 8.3 name)
    ok, bad = [], []
    base_env = {k: v for k, v in os.environ.items() if not k.startswith("FOUNDRY_")}

    def expect(name, cond, detail=""):
        (ok if cond else bad).append(name)
        print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else f": {detail}"))

    def install(project):
        (project / ".claude" / "hooks").mkdir(parents=True)
        for f in ("graph_readonly.py", "no_python_stdin.py", "_shell.py", "pre_tool.py"):
            shutil.copy2(HERE / f, project / ".claude" / "hooks" / f)

    try:
        with_dir, without_dir = tmp / "with", tmp / "without"
        install(with_dir)
        without_dir.mkdir()

        def run(project, tool, **inp):
            r = subprocess.run([shell, "-c", cmd], input=json.dumps({"tool_name": tool, "tool_input": inp}), capture_output=True,
                               text=True, env={**base_env, "CLAUDE_PROJECT_DIR": str(project), "FOUNDRY_ROOT": str(project)}, timeout=60)
            return r.returncode, r.stderr

        g = "docs/flow/road.graph.json"
        expect("the settings entry covers the edit tools and both shells",
               set(matcher.split("|")) >= {"Edit", "Write", "NotebookEdit", "Bash", "PowerShell"}, matcher)
        rc, err = run(without_dir, "Edit", file_path=g)
        expect("a missing hook file blocks nothing (exit 0)", rc == 0, f"{rc} {err}")
        rc, err = run(with_dir, "Edit", file_path=str(with_dir / "docs" / "flow" / "road.graph.json"))
        expect("Edit of the graph is blocked (exit 2, the hook's reason)", rc == 2 and "flow.py graph" in err and "manager" in err, f"{rc} {err}")
        rc, err = run(with_dir, "Write", file_path="D:\\repo\\.claude\\worktrees\\emp-1\\docs\\flow\\road.edits.jsonl")
        expect("Write of the edit log in a worktree is blocked", rc == 2, f"{rc} {err}")
        rc, err = run(with_dir, "Edit", file_path="docs/ROADMAP.md")
        expect("Edit of another file runs (exit 0)", rc == 0, f"{rc} {err}")
        rc, err = run(with_dir, "Write", file_path="out/flow/graph.json")
        expect("Write of the built graph.json under out/ runs", rc == 0, f"{rc} {err}")
        rc, err = run(with_dir, "Bash", command=f"echo '{{}}' > {g}")
        expect("a redirect onto the graph is blocked", rc == 2, f"{rc} {err}")
        rc, err = run(with_dir, "PowerShell", command=f"Set-Content {g} '{{}}'")
        expect("Set-Content on the graph is blocked", rc == 2, f"{rc} {err}")
        rc, err = run(with_dir, "Bash", command=f"git checkout main -- {g}")
        expect("git checkout of the graph is blocked", rc == 2, f"{rc} {err}")
        rc, err = run(with_dir, "Bash", command=f"cat {g} && git log --oneline -- {g}")
        expect("reading the graph runs", rc == 0, f"{rc} {err}")
        rc, err = run(with_dir, "Bash", command=f"git add {g} docs/flow/road.edits.jsonl && git commit -m \"Map: graph edit 3\"")
        expect("committing the graph runs", rc == 0, f"{rc} {err}")
        rc, err = run(with_dir, "Bash", command="python tools/flow.py graph link M1 M2 --by \"FB1 ID:MGR-1 SIG:X\"")
        expect("the script that edits the graph runs", rc == 0, f"{rc} {err}")
        rc, err = run(with_dir, "Read", file_path=g)
        expect("Read of the graph runs even if the matcher were widened to it", rc == 0, f"{rc} {err}")
        # a checkout whose path has a space, quoted
        rc, err = run(with_dir, "Bash", command=f"rm \"D:/my project/{g}\"")
        expect("rm of the quoted spaced path is blocked", rc == 2, f"{rc} {err}")
        rc, err = run(with_dir, "PowerShell", command="Remove-Item \"D:\\my project\\docs\\flow\\road.edits.jsonl\"")
        expect("Remove-Item of the quoted spaced path is blocked", rc == 2, f"{rc} {err}")
        # the same file under another spelling
        for what, spelled in (("a path through ..", "docs/progress/../flow/road.graph.json"), ("a path through .", "docs/flow/./road.graph.json"),
                              ("a trailing dot", g + "."), ("an NTFS stream suffix", g + "::$DATA"), ("another case", "DOCS/Flow/Road.Graph.JSON")):
            rc, err = run(with_dir, "Edit", file_path=spelled)
            expect(f"Edit of the graph spelled with {what} is blocked", rc == 2, f"{rc} {err}")
            rc, err = run(with_dir, "Write", file_path=str(with_dir) + "\\" + spelled.replace("/", "\\"))
            expect(f"Write of it under the checkout's full path with {what} is blocked", rc == 2, f"{rc} {err}")
        rc, err = run(with_dir, "Edit", file_path="docs/flow/../road.graph.json")
        expect("a path that only passes through the folder is another file and runs", rc == 0, f"{rc} {err}")
        # the file replaced through its folder, by a command that never names it
        for tool, command in (("Bash", "cp /tmp/road.graph.json docs/flow/"), ("PowerShell", "Copy-Item x docs/flow/"),
                              ("Bash", "git checkout main -- docs/flow"), ("Bash", "git restore docs/flow"), ("Bash", "rm -rf docs/flow"),
                              ("Bash", "mv docs/flow elsewhere"), ("PowerShell", "Remove-Item -Recurse -Force .\\docs\\flow"),
                              ("Bash", "git checkout ."), ("Bash", "cd docs/flow && git checkout main -- ."),
                              ("Bash", "rm -rf \"D:/my project/docs/flow\""), ("Bash", "ls docs/flow | xargs rm")):
            rc, err = run(with_dir, tool, command=command)
            expect(f"`{command}` is blocked (exit 2, the hook's reason)", rc == 2 and "flow.py graph" in err, f"{rc} {err}")
        for command in ("ls docs/flow", "git status", "git add docs/flow", "git diff -- docs/flow", "git log -- docs/flow",
                        "cp -r docs/flow /tmp/backup", "git stash", "git reset --hard", "git checkout main", "rm -rf out/flow"):
            rc, err = run(with_dir, "Bash", command=command)
            expect(f"`{command}` runs (exit 0)", rc == 0, f"{rc} {err}")
        # the second review: forms that got past, and ordinary commands that were refused
        bs = "docs\\flow\\road.graph.json"
        for tool, command in (
                ("Bash", f"cp /tmp/x {g} 2>/dev/null"), ("Bash", f"cp /tmp/x {g} --force"), ("Bash", f"cp /tmp/x {g} | cat"),
                ("Bash", f"cp /tmp/x {g} # note"), ("PowerShell", f"Copy-Item x.json {g} -Force"), ("PowerShell", f"copy x {bs} /Y"),
                ("Bash", f"sed -i.bak 's/a/b/' {g}"), ("Bash", f"sed --in-place 's/a/b/' {g}"), ("Bash", f"sed -i'' 's/a/b/' {g}"),
                ("Bash", f"perl -pi.bak -e 's/a/b/' {g}"), ("Bash", f"git --no-pager checkout main -- {g}"),
                ("Bash", f"git -c core.autocrlf=false --git-dir=.git --work-tree=. checkout -- {g}"),
                ("Bash", f"bash -c \"rm {g}\""), ("Bash", f"sh -c 'rm {g}'"), ("PowerShell", f"powershell -Command \"Remove-Item {g}\""),
                ("PowerShell", f"cmd /c \"del {bs}\""), ("Bash", f"bash --noprofile --norc -e -u -x -v -o pipefail -c \"rm {g}\""),
                ("Bash", f"echo \"5\\\" pipe\"; rm {g}; echo \"x y\""), ("Bash", "git checkout -- '*.json'"),
                ("Bash", f"git checkout {g}"), ("Bash", f"ls {g} | xargs rm"), ("Bash", "rm -rf docs/fl*")):
            rc, err = run(with_dir, tool, command=command)
            expect(f"`{command}` is blocked (exit 2)", rc == 2 and "flow.py graph" in err, f"{rc} {err}")
        for tool, command in (
                ("Bash", "git restore '*.py'"), ("Bash", "git rm *.pyc"), ("Bash", "git checkout -- '*.md'"), ("Bash", "git clean -fd '*.o'"),
                ("Bash", "git checkout main -- docs/*.md"), ("Bash", "git stash push -m docs"), ("Bash", "git stash save docs"),
                ("Bash", "git checkout docs/flow"), ("Bash", f"cat {g} | tee /tmp/copy.json"), ("Bash", f"git diff {g} | tee x"),
                ("PowerShell", f"Get-Content {g} | Set-Content C:/tmp/copy.json"), ("Bash", f"git restore --staged {g}"),
                ("Bash", f"git reset {g}"), ("Bash", f"git rm --cached {g}"), ("Bash", "git reset docs/flow"),
                ("Bash", f"git commit -m \"Map: graph edit 12\n\nnever rm {g} by hand\nsecond line\""),
                ("Bash", f"cp {g} /tmp/copy.json 2>/dev/null"), ("Bash", f"bash -c \"cat {g}\""),
                ("Bash", "grep -c \"rm docs/flow\" notes.md"), ("Bash", f"sed -n 1,5p {g}"), ("Bash", f"git --no-pager diff {g}")):
            rc, err = run(with_dir, tool, command=command)
            expect(f"`{command}` runs (exit 0)", rc == 0, f"{rc} {err}")
        # a long line is decided fast, and what the hook cannot read is refused when it names the file
        hook = with_dir / ".claude" / "hooks" / "graph_readonly.py"

        def timed(payload: str):
            t = time.monotonic()
            r = subprocess.run([sys.executable, str(hook)], input=payload.encode("utf-8"), capture_output=True, timeout=60,
                               env={**base_env, "CLAUDE_PROJECT_DIR": str(with_dir), "FOUNDRY_ROOT": str(with_dir)})
            return r.returncode, time.monotonic() - t

        long_prose = "echo it's " + "a b " * 25000  # 100 KB, one line, an unclosed quote
        rc, dt = timed(json.dumps({"tool_name": "Bash", "tool_input": {"command": long_prose}}))
        expect("a 100 KB line without the file name runs in under 1 s", rc == 0 and dt < 1.0, f"{rc} {dt:.2f}s")
        rc, dt = timed(json.dumps({"tool_name": "Bash", "tool_input": {"command": long_prose + f" ; rm {g}"}}))
        expect("a 100 KB line with an unclosed quote that rm's the graph is blocked in under 2 s",
               rc == 2 and dt < 2.0, f"{rc} {dt:.2f}s")
        rc, dt = timed(json.dumps({"tool_name": "Bash", "tool_input": {"command": long_prose + f" ; cat {g}"}}))
        expect("a 100 KB line with an unclosed quote that reads the graph runs in under 2 s",
               rc == 0 and dt < 2.0, f"{rc} {dt:.2f}s")
        # lines built to be slow for the folder forms: quotes left open, a deep path, many pipes, many colons
        for what, line, want in (
                ("a quote opened 20000 times", "git checkout ' " * 20000 + "docs/flow", 2),
                ("a path through 30000 `..`", "rm -rf " + "a/../" * 30000 + "docs/flow", 2),
                ("30000 pipes", "ls docs/flow " + "| x " * 30000 + "| rm", 2),
                ("15000 commands", "git status; " * 15000 + "rm -rf docs/flow", 2),
                ("100000 colons", "git checkout -- " + ":" * 100000 + "docs/flow", 0),
                ("50000 substitutions", "$(" * 50000 + "ls docs/flow", 0),
                ("40000 escaped quotes", "echo \"" + "\\\" " * 40000 + f"\"; rm {g}", 2),
                ("a shell in a shell 20000 deep", "bash -c \"" * 20000 + f"rm {g}", 2),
                ("40000 options before -c", "bash " + "-x " * 40000 + f"-c \"rm {g}\"", 2),
                ("a message of 30000 lines", "git commit -m \"" + "line\n" * 30000 + f"\" ; rm {g}", 2),
                ("a wildcard of 80000 characters", "rm docs/flow/" + "*?" * 40000, 2),
                ("20000 wildcard pathspecs", "git restore " + "'*.py' " * 20000 + "tools", 0)):
            rc, dt = timed(json.dumps({"tool_name": "Bash", "tool_input": {"command": line}}))
            expect(f"a line of {len(line) // 1000} KB with {what} is decided in under 2 s (exit {want})", rc == want and dt < 2.0, f"{rc} {dt:.2f}s")
        rc, dt = timed(json.dumps({"tool_name": "Edit", "tool_input": {"file_path": "a/../" * 40000 + g}}))
        expect("an Edit path of 200 KB through `..` is blocked in under 2 s", rc == 2 and dt < 2.0, f"{rc} {dt:.2f}s")
        rc, _ = timed("{\"tool_name\": \"Bash\", \"tool_input\": {\"command\": \"rm " + g + "\"")  # cut short
        expect("malformed input naming the graph is blocked (exit 2)", rc == 2, str(rc))
        rc, _ = timed("{\"tool_name\": \"Bash\", \"tool_input\": {\"command\": \"ls\"")
        expect("malformed input not naming the graph runs (exit 0)", rc == 0, str(rc))

        # the profile: a project that lists its own files, and one whose profile module cannot be imported
        module = HERE.parent / "tools" / "foundry_profile.py"
        if not module.is_file():
            print("  skip the profile cases: no ../tools/foundry_profile.py beside the hooks")
        else:
            own = tmp / "own list"
            install(own)
            (own / "scripts" / "foundry").mkdir(parents=True)
            shutil.copy2(module, own / "scripts" / "foundry" / "foundry_profile.py")
            (own / ".foundry").mkdir()
            (own / ".foundry" / "foundry.toml").write_text(
                'badge_prefix = "xb2"\n[hooks]\nprotect = ["data/ledger.json"]\n', encoding="utf-8")
            rc, err = run(own, "Edit", file_path=str(own / "data" / "ledger.json"))
            expect("with hooks.protect in the profile, the listed file is blocked and the reason carries the badge prefix",
                   rc == 2 and "data/ledger.json" in err and "XB2 ID:MGR-" in err and "scripts/foundry/flow.py" in err, f"{rc} {err}")
            rc, err = run(own, "Bash", command="echo x > data/ledger.json")
            expect("a shell write of the listed file is blocked", rc == 2, f"{rc} {err}")
            rc, err = run(own, "Edit", file_path=g)
            expect("a file the profile's list leaves out is not protected", rc == 0, f"{rc} {err}")
            (own / ".foundry" / "foundry.toml").write_text("[hooks\nprotect = 7", encoding="utf-8")
            rc, err = run(own, "Edit", file_path=g)
            expect("a profile file that cannot be read leaves the defaults in force, and the module's own complaint "
                   "about it does not reach the tool call", rc == 2 and "FB1 ID:MGR-" in err and "Traceback" not in err
                   and "foundry:" not in err, f"{rc} {err}")
            rc, err = run(own, "Edit", file_path="docs/ROADMAP.md")
            expect("... and with that profile file another file still runs, in silence", rc == 0 and not err.strip(), f"{rc} {err}")
            rc, err = run(own, "Bash", command="ls docs/flow")
            expect("... and so does a command that only reads the folder", rc == 0 and not err.strip(), f"{rc} {err}")
            (own / ".foundry" / "foundry.toml").write_text('[hooks]\nprotect = "docs"\n', encoding="utf-8")
            rc, err = run(own, "Edit", file_path=g)
            expect("a hooks.protect that is not a list leaves the defaults in force", rc == 2, f"{rc} {err}")
            # the protection follows paths.flow; the module is found through paths.tools
            moved = tmp / "moved flow"
            install(moved)
            (moved / "tools" / "fdy").mkdir(parents=True)
            shutil.copy2(module, moved / "tools" / "fdy" / "foundry_profile.py")
            (moved / ".foundry").mkdir()
            (moved / ".foundry" / "foundry.toml").write_text(
                'badge_prefix = "kb1"\n[paths]\ntools = "tools/fdy"\nflow = "plan/flow"\n', encoding="utf-8")
            rc, err = run(moved, "Edit", file_path=str(moved / "plan" / "flow" / "road.graph.json"))
            expect("with paths.flow moved and no hooks.protect, the graph under the new folder is blocked; the module "
                   "is found through paths.tools (the reason names it and the badge prefix)",
                   rc == 2 and "plan/flow/road.graph.json" in err and "KB1 ID:MGR-" in err and "tools/fdy/flow.py" in err,
                   f"{rc} {err}")
            rc, err = run(moved, "Bash", command="echo x >> plan/flow/road.edits.jsonl")
            expect("... and a shell write of its edit log is blocked", rc == 2, f"{rc} {err}")
            rc, err = run(moved, "Edit", file_path=g)
            expect("... and the old default path is no longer protected", rc == 0, f"{rc} {err}")
            (moved / ".foundry" / "foundry.toml").write_text(
                '[paths]\ntools = "tools/fdy"\nflow = "plan/flow"\n[hooks]\nprotect = ["docs/progress/state.json"]\n',
                encoding="utf-8")
            rc, err = run(moved, "Edit", file_path="plan/flow/road.graph.json")
            expect("hooks.protect set in the project's file wins over paths.flow", rc == 0, f"{rc} {err}")
            rc, err = run(moved, "Bash", command="rm docs/progress/state.json")
            expect("a generic name in hooks.protect: a shell write naming its path tail is blocked", rc == 2, f"{rc} {err}")
            rc, err = run(moved, "Bash", command="rm out/cache/state.json && echo x > state.json")
            expect("... and a command that writes another state.json runs", rc == 0, f"{rc} {err}")
            # no profile module anywhere the hook looks: it goes by the toml file alone
            alone = tmp / "alone"
            install(alone)
            (alone / ".foundry").mkdir()
            (alone / ".foundry" / "foundry.toml").write_text('badge_prefix = "zb3"\n[paths]\nflow = "plan/flow"\n', encoding="utf-8")
            rc, err = run(alone, "Write", file_path="plan/flow/road.graph.json")
            rc2, err2 = run(alone, "Write", file_path=g)
            expect("with no profile module, the toml file alone moves the protection and names the prefix",
                   rc == 2 and "ZB3 ID:MGR-" in err and rc2 == 0 and "Traceback" not in err + err2, f"{rc} {err} {rc2} {err2}")
            (alone / ".foundry" / "foundry.toml").write_text('[paths\nflow = 7', encoding="utf-8")
            rc, err = run(alone, "Write", file_path=g)
            expect("... and a toml file that cannot be read leaves the built-in defaults", rc == 2 and "Traceback" not in err, f"{rc} {err}")
            rc, dt = timed(json.dumps({"tool_name": "Bash", "tool_input": {"command": "ls"}}))
            expect("a call that names no protected file is decided in under 1 s", rc == 0 and dt < 1.0, f"{rc} {dt:.2f}s")
            broken = tmp / "broken"
            install(broken)
            (broken / "scripts" / "foundry").mkdir(parents=True)
            (broken / "scripts" / "foundry" / "foundry_profile.py").write_text("import sys\nsys.exit(3)\ndef (:\n", encoding="utf-8")
            rc, err = run(broken, "Edit", file_path=g)
            expect("a profile module that cannot be imported: the hook does not crash, the defaults block the graph",
                   rc == 2 and "Traceback" not in err, f"{rc} {err}")
            rc, err = run(broken, "Edit", file_path="docs/ROADMAP.md")
            expect("and another file still runs (exit 0)", rc == 0 and "Traceback" not in err, f"{rc} {err}")
            (broken / "scripts" / "foundry" / "foundry_profile.py").write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
            rc, err = run(broken, "Bash", command=f"rm {g}")
            expect("a profile module that exits on import does not take the hook with it", rc == 2, f"{rc} {err}")
            # a module whose load() is strict whatever it is asked (it prints and exits 2), and one from before `strict`
            head = "import sys\nfrom pathlib import Path\n\n\ndef checkout(start=None):\n    return Path(start)\n\n\n"
            for what, load in (("exits 2 whatever it is asked", "def load(start=None, strict=True):\n    print('foundry: the profile cannot be read', file=sys.stderr)\n    raise SystemExit(2)\n"),
                               ("takes no strict argument and exits 2", "def load(start=None):\n    print('foundry: the profile cannot be read', file=sys.stderr)\n    raise SystemExit(2)\n"),
                               ("takes no strict argument and raises", "def load(start=None):\n    raise ValueError('no profile')\n")):
                (broken / "scripts" / "foundry" / "foundry_profile.py").write_text(head + load, encoding="utf-8")
                rc, err = run(broken, "Edit", file_path=g)
                rc2, err2 = run(broken, "Edit", file_path="docs/ROADMAP.md")
                rc3, err3 = run(broken, "Bash", command="git status")
                expect(f"a profile module whose load() {what}: the graph is blocked by the defaults, other calls run, nothing else is printed",
                       rc == 2 and "FB1 ID:MGR-" in err and rc2 == 0 and rc3 == 0 and "Traceback" not in err + err2 + err3
                       and "foundry:" not in err + err2 + err3, f"{rc} {err} | {rc2} {err2} | {rc3} {err3}")
        # settings from before pre_tool.py name the hook itself; the hook and _shell.py are all it needs
        lone = tmp / "lone"
        lone.mkdir()
        for f in ("graph_readonly.py", "_shell.py"):
            shutil.copy2(HERE / f, lone / f)

        def direct(command):
            return subprocess.run([sys.executable, str(lone / "graph_readonly.py")], capture_output=True, text=True, timeout=60,
                                  input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}),
                                  env={**base_env, "CLAUDE_PROJECT_DIR": str(without_dir), "FOUNDRY_ROOT": str(without_dir)})

        a, b = direct(f"echo hi & rm {g}"), direct(f"cat > x <<EOF\nrm {g}\nEOF\ngrep -c move {g}")
        expect("run by its own name with only _shell.py beside it, the hook blocks a write and lets heredoc data and a read run",
               a.returncode == 2 and "flow.py graph" in a.stderr and b.returncode == 0 and not b.stderr, f"{a} {b}")
        (lone / "_shell.py").unlink()
        a = direct(f"rm {g}")
        expect("without _shell.py the hook says it is inactive (exit 1: the call runs)",
               a.returncode == 1 and "inactive" in a.stderr and "Traceback" not in a.stderr, f"{a}")
        st = subprocess.run([sys.executable, str(HERE / "graph_readonly.py"), "selftest"], capture_output=True, text=True)
        print(st.stdout.strip())
        expect("the hook's own selftest passes", st.returncode == 0, st.stdout)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"test_graph_readonly: {len(ok)} ok, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
