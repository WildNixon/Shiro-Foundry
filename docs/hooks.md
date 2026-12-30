# Hooks

The Foundry ships two Claude Code `PreToolUse` hooks. Both are optional. Each reads the tool call as JSON on stdin; exit 2 with a reason on stderr refuses the call, exit 0 lets it run. Both are standard library Python, and neither writes a file of its own (python keeps its compiled copies in `__pycache__` beside them).

One script, `pre_tool.py`, runs both. It looks at the call's text first and loads a hook only when the text could matter to it, so most calls cost one short python start. `_shell.py` is the reader of shell commands that both hooks share; it is no hook of its own.

| Hook | Refuses | A project wants it when |
|---|---|---|
| `graph_readonly.py` | A direct write of the road graph's two files, by path or through their folder | It keeps a road graph and more than one agent works in the repository |
| `no_python_stdin.py` | A shell command that feeds python its script on stdin | A stdin-fed python has hung on this host once. Where it runs fine, leave it out |

A hook is a second pair of eyes, not the rule. The rule is in the skills; a refusal from a hook means stop and tell the user or the manager, never try another route.

## Installing

Changing the harness's configuration is your own step. An agent does not edit `.claude/settings.json`, its permissions or its hooks unless you tell it to, in plain words, in its own session.

1. **Copy the files.** `install.py --hooks` copies the four files (`pre_tool.py`, `_shell.py` and the two hooks) to `<project>/.claude/hooks/`, with a `.gitignore` for the `__pycache__` folder python keeps there:
   ```
   python shiro-foundry/install.py --project ~/myproject --hooks
   ```
   Hooks from an earlier version need `--force` as well: without it a file that differs is kept, and an old hook beside the new entry is inactive (it says so). Or copy the files there by hand, and git-ignore `__pycache__/`: an untracked file stops a counted run. Each hook needs `_shell.py` beside it; without it the hook says it is inactive and the call runs.
2. **Add the settings block.** Paste the `hooks` block below into `<project>/.claude/settings.json`. For only one of the hooks, put its name after the last `"$F"` in the command: `\"$P\" \"$F\" graph_readonly`. Put the Python interpreter in place of `<python>`: a full path, or a name the hook shell finds on its PATH. Python 3.11 or newer.
3. **Start a new session.** Hooks are read at session start.

The block, from `hooks/settings.example.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write|NotebookEdit|Bash|PowerShell",
        "hooks": [
          {
            "type": "command",
            "command": "F=\"$CLAUDE_PROJECT_DIR/.claude/hooks/pre_tool.py\"; P=\"<python>\"; [ ! -f \"$F\" ] || { command -v \"$P\" >/dev/null 2>&1 || { echo \"pre_tool hook inactive: interpreter $P is missing\" >&2; exit 1; }; \"$P\" \"$F\"; }",
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

A settings block from an earlier version has one entry for each hook and names `no_python_stdin.py` and `graph_readonly.py` itself. It still works as it is, once `_shell.py` lies beside them (`install.py --hooks --force` replaces the hooks and copies it); the one entry is faster. Do not keep both forms: every call would be checked twice.

The command is guarded two ways. If the hook file is missing (a worktree made before the hook was added), every call runs. If the interpreter is missing, the hook says it is inactive and the call runs. A bare `<python> <file>` command would exit 2 on a missing file and refuse every call.

`founder.py doctor` tells you where you stand:

```
note    hook graph_readonly.py is in .claude/hooks but .claude/settings.json does not run it
```

It reads `.claude/settings.json` and `.claude/settings.local.json`, and runs each hook's command once on a sample call that the hook must refuse (the call itself is never made). `ok      hook graph_readonly.py installed (it refused a sample call)` means the hook works. A PROBLEM line says why it does not: the `<python>` placeholder is still there, the interpreter or a file is missing, the matcher leaves the tool out, the settings file is not valid JSON, or it has `disableAllHooks`.

## `graph_readonly.py`

The road graph is edited only through `flow.py graph ...`, which takes the badge of the manager, the founder or the current G.M. and logs the edit ([charts.md](charts.md#the-road-graph-asset)). This hook refuses a direct write of its two files, in any checkout or worktree. It refuses everyone, the manager too: the manager's way in is the tool.

**What it refuses.**

- `Edit`, `Write` and `NotebookEdit` on a protected file, matched by the whole path.
- A shell command (`Bash`, `PowerShell`) that names a protected file together with a form that writes (the list below).
- A shell command that replaces the files through their folder without naming them (below).

Reading (`Read`, `Grep`, `cat`, `git show`, `git log`, `git diff`) and committing (`git add`, `git commit`) pass.

**How a path is matched** (`Edit`, `Write`, `NotebookEdit`, and a path in a shell command). The path is read as the file system would read it, from its text alone and without regard to case: `\` is `/`, `.` and `..` are resolved, and in each part trailing dots and spaces and an NTFS stream suffix are dropped. So `docs/progress/../flow/road.graph.json`, `docs/flow/./road.graph.json`, `road.graph.json.` and `road.graph.json::$DATA` are all the graph. The hook never touches the disk, so a name only the disk can resolve is not seen (see the list below).

**What counts as a write of a named file.** The line is cut into commands (`;`, `&`, `&&`, `||`, a new line that no backslash joins to the next; not the `&` of `2>&1`, `&>` or `|&`) and each command into the stages of its pipe; a writer counts only in the stage that names the file, and only as the command that runs there. `grep -c move <file>`, `echo rm <file>` and `cat <file> # rm it later` run. The command is the first word, past `VAR=value`, a redirect that comes first, and `sudo`, `env`, `time`, `nice`, `nohup`, `timeout`, `xargs`, `if`, `then`, `do` and the like with their options. Where the hook cannot tell which word runs, a writer anywhere in the stage counts: a block or a loop (`for`, `case`, `{ ... }` after a PowerShell `if`), a shell, a program that runs its arguments (`ssh`, `docker`, `busybox`, `find -exec`), a variable as the command, a wrapper's option it does not know.

- A redirect onto the file, anywhere on the line.
- One of these commands in the same stage as the file: `tee`, `rm`, `mv`, `del`, `erase`, `ren`, `rename`, `move`, `truncate`, `shred`, `unlink`, `dd`, `install`, `patch`, `touch`, `Set-Content`, `Add-Content`, `Clear-Content`, `Out-File`, `Remove-Item`, `Move-Item`, `Rename-Item`, `New-Item` and their aliases; `sed` or `perl` in place (`-i`, `-i.bak`, `-pi.bak`, `--in-place`). So `cat a | tee <file>` is refused and `cat <file> | tee /tmp/copy.json`, `git diff <file> | tee x` and `Get-Content <file> | Set-Content C:/tmp/copy.json` run. A stage that takes its arguments from the pipe is a write when an earlier stage named the file: `ls <file> | xargs rm`, `Get-Item <file> | Remove-Item`.
- A copy with the file as any plain argument but the first, or after `-Destination` or `-t`, whatever follows it (`cp x <file> 2>/dev/null`, `Copy-Item x <file> -Force`, `copy x <file> /Y`). Copying the file away runs.
- `git checkout`, `restore`, `clean`, `stash`, `rm`, `mv` and `apply` with the file as an argument, behind any of git's own options (`--no-pager`, `-c k=v`, `--git-dir=`, `--work-tree=`, `-C x`). The forms that touch the index alone run: `git reset <file>`, `git restore --staged <file>`, `git rm --cached <file>`. So do `git add`, `commit`, `diff`, `log`, `show`, and `git clean` with `-n` or `--dry-run`, which only lists.
- A quoted text with a space is prose, not a command, and is dropped before all of this: a commit message, on one line or many (`git commit -m "..."`), an `echo`. `\"` inside double quotes does not end them. Two kinds of quoted text are kept and read: a path with a space into a protected file or folder, and the command handed to a shell (`bash -c "..."`, `sh -c '...'`, `powershell -Command "..."`, `cmd /c "..."`, `eval "..."`, `Invoke-Expression "..."`), which is read as a command line of its own.

**The folder.** The folder a protected file lies in (`docs/flow`; a file at the top of the repository has none) is a target of its own, because a command can replace the file through it without naming the file. These forms are refused when an argument is the folder, however spelled, or a wildcard that can match a protected file or its folder (`docs/flow/*`, `docs/flow/*.json`, `docs/fl*`). A wildcard that can match none of the protected names is not a target: `docs/flow/*.md`, and for git `'*.py'`, `'*.md'`, `docs/*.md`.

- `rm`, `rmdir`, `rd`, `del`, `erase`, `unlink`, `shred`, `mv`, `move`, `ren`, `rename`, `Remove-Item`, `Move-Item`, `Rename-Item` and their aliases, also behind `sudo`, `env`, `xargs` or `then`, and also when an earlier command of the same pipe named the folder (`ls docs/flow | xargs rm`).
- A copy whose destination is the folder: `cp`, `copy`, `Copy-Item`, `xcopy`, `robocopy`, `rsync`, `install` with the folder as any plain argument but the first, or after `-Destination` or `-t`. Any file copied into the folder is refused, not only one named like the graph. Copying the folder away passes.
- `find` on the folder with `-delete`, or with `-exec` of one of the removers.
- `git checkout`, `restore`, `clean`, `stash`, `rm` and `mv` with a pathspec that is the folder, or that covers it from above (`.`, `:/`, `docs`), or a wildcard that can match a protected file as git reads it (`'*'`, `'*.json'`, `'docs/*'`). So `git checkout .`, `git restore .`, `git clean -fdx .` and `git stash push -- docs` are refused in a project that has this hook, in every checkout. An option's value is not a pathspec (`git stash push -m docs`, `git restore -s docs x`), and `git stash save` takes only a message. `git checkout <one word>` with no `--` runs when the word is the folder or a folder above it, since it may be a branch of that name (see below); with `.`, a wildcard or the file's own name it is refused. With two or more words and no `--` (`git checkout HEAD~1 docs`) each is read as a path; before a `--`, the word is a branch or a commit. The forms that touch the index alone run: `git reset` with any pathspec, `git restore --staged`, `git rm --cached`. So do `git stash list`, `show`, `pop`, `apply` and `drop`.
- After `cd`, `pushd` or `Set-Location` into the folder in the same command, or `git -C` on it, `.` is the folder and a bare wildcard is read there: `cd docs/flow && rm *`, `cd docs/flow && rm *.json`, `cd docs/flow && cp /tmp/road.graph.json .`. `cd docs/flow && rm *.md` runs.

`ls docs/flow`, `git status`, `git add docs/flow`, `git diff -- docs/flow`, `git log -- docs/flow`, `cp -r docs/flow /tmp/x`, `grep -r rm docs/flow` and `tar czf x.tgz docs/flow` pass.

The refusal:

```
Blocked: docs/flow/road.graph.json and docs/flow/road.edits.jsonl are written only by `scripts/foundry/flow.py graph ...` (link, unlink, confirm, node, undo), which takes the manager's badge line (--by "FB1 ID:MGR-...") and logs the edit. The manager uses that; anyone else may read the graph (flow.py graph show, graph trace, the built page) and asks the manager for a change.
```

**Which files.** When `.foundry/foundry.toml` sets `hooks.protect`, the protected files are that list. When it does not, they are `road.graph.json` and `road.edits.jsonl` under `paths.flow` (default `docs/flow`), so a project that moves `paths.flow` moves the protection with it. The starter profile that `founder.py init` writes leaves `hooks.protect` commented out. Once you set it, it is the whole list and no longer follows the flow folder. `hooks.protect_reason` replaces the whole refusal text. The refusal names the badge prefix from the profile.

You can add other files to `hooks.protect`. How a shell command is matched to a protected file then matters:

- A bare name that is distinctive is matched wherever it stands. Distinctive means two or more dots (`road.graph.json`) or 16 characters or more. So `cd docs/flow && rm road.graph.json` is refused.
- Any other name (`state.json`, `config.toml`) is matched by its path tail, the last two path parts (`progress/state.json`). A command that writes some other `state.json` runs. The price: `cd docs/progress && rm state.json` is not seen. Prefer a distinctive name for a file that matters.
- A file at the top of the repository has only its name, and is matched by it.

`Edit`, `Write` and `NotebookEdit` are always matched by the whole path.

**What it cannot see.** The hook reads the text of one tool call and nothing else. It does not see:

- A Windows 8.3 short name (`ROADGR~1.JSO`, `docs\FLOW~1`), a symbolic link, a junction, a hard link, a `subst` or mapped drive, or any other second name of the file or its folder. Only the disk can say what such a name is, and the hook never asks it. This cannot be closed here.
- `git checkout docs/flow` (one word, no `--`) when no branch has that name: git then restores the folder from the index, which discards changes that are not staged. Only the disk can say whether it is a branch.
- A name the shell builds: a variable (`f=road.graph.json; rm docs/flow/$f`), a command substitution that prints the name, a backslash escape inside the name (`road\.graph.json`), an encoded command (`powershell -EncodedCommand`, `base64 -d | sh`).
- A wildcard or a name broken up by quotes (`rm -rf docs/fl*`, `road.gra"ph".json`) in a command that writes out neither the file's name, nor a part of its folder's path (`docs`, `flow`), nor `git`: `rm -rf d*/f*`, or `cd docs/flow` in an earlier call and then `rm road.gra"ph".json`. With one of those words on the line both are seen.
- A command inside a quoted text that is not handed to a shell by name: a substitution in a message or an echo (`git commit -m "$(rm docs/flow/road.graph.json)"`, `echo "$(rm -rf docs/flow) done"`), a text piped to a shell (`echo 'rm -rf docs/flow' | bash`), a text given to `trap`, `su -c` or `env -S`, a shell named through a variable (`$SHELL -c "..."`), a command run on another host or in another program (`ssh host "..."`, `python -c "..."`, `node -e "..."`).
- A folder above the protected one in a command other than git: `rm -rf docs`, `mv docs elsewhere`, `Remove-Item -Recurse .`, `rm -rf *` at the top of the checkout.
- A folder reached step by step or in an earlier tool call: `cd docs && rm -rf flow`, or `cd docs/flow` in one call and `rm *` in the next (the shell keeps its working directory; the hook keeps nothing). For a generic file name this also holds for the file: `cd docs/progress && rm state.json`.
- A git command that names no path and moves the whole tree: `git stash`, `git stash pop`, `git reset --hard`, `git checkout <branch>`, `git switch`, `git merge`, `git pull`, `git rebase`, `git cherry-pick`, `git revert`, `git clean -fd`, `git apply <patch>`, `git am`, `git worktree remove`. Refusing those would stop ordinary work in every worktree. Apart from `apply` and `am`, they move committed or stashed content, which is the manager's own or shows at hand-in.
- A program that opens the file itself: a script (`python fix.py`, `bash fix.sh`), an editor, an archive unpacked into the folder (`tar -x -C docs/flow`, `unzip -d`, `Expand-Archive`), a link made over the file (`ln -sf`), and any other command that is not one of the writers named above.
- A writer behind a program the hook does not know as one that runs its arguments (`mywrap rm docs/flow/road.graph.json`): the hook takes `mywrap` for the command.
- A tool the settings entry does not match: an MCP file tool, or a subagent in a harness that does not run hooks for it.

What gets past the hook is caught afterwards: `flow.py graph verify` fails when the graph is not what the signed edit log left, `flow.py selftest` and the page flag it (`TAMPERED`), and `office.py handin` makes a crew branch that changes either file a PROBLEM.

**How it finds the profile.** It reads `paths.tools` out of `$CLAUDE_PROJECT_DIR/.foundry/foundry.toml` itself and looks for `foundry_profile.py` there, then in `$CLAUDE_PROJECT_DIR/scripts/foundry`, then in `../tools` beside itself. With the module it reads the profile in force. Without it, it goes by the TOML file alone. If neither can be read, the built-in defaults stand. It never asks git for anything and never crashes a tool call. A profile that does not parse stops the tools, but not the hook: it loads the profile without the strict check, and a load that exits or raises is dropped in favour of the TOML file alone, then the defaults.

## `no_python_stdin.py`

Refuses a shell command that feeds python its script on stdin: `python -`, `python3 - <<EOF`, `... | py -`; a python with no script, `-c` or `-m` (`python <<EOF`, `python < file`, `... | python`, `python` alone); and the same when the interpreter is a quoted full path or a shell variable (`"$PY" -`). A wrapper before the interpreter, with its options, changes nothing (`env -i`, `sudo -u x`, `time -p`, `nice -n 5`, `timeout 5`), and the text handed to a shell (`bash -c "python -"`, `eval`) is read too. It looks at every command of a text of several lines. In some harness shells such a python never sees the end of its input, and the call hangs until it times out. It was also the slip one crew logged most: about fifteen journal entries for the same stray probe, after the rule had been written down.

The refusal tells the agent what to do instead:

```
Blocked: `python -` reads the script from stdin, which can hang the call in this shell. Write the script to a file (a scratch folder is fine) and run it by path: `<python> <file>`. If it was a stray probe, delete it and run the rest of the command. (The same holds for a python with no script: `python <<EOF`, `python < file`, `... | python`.)
```

Heredoc data is not a command: a `python -` line inside the body of `cat > f <<EOF` passes. Neither is quoted text: a commit message or a note that says `python -` passes.

**What it cannot see.** It reads the command line of a `Bash` or `PowerShell` call. A python started some other way (from inside a script, through `xargs`, `uv run` or `poetry run`, in the data of `bash <<EOF`, by another tool) is not checked. Behind `ssh`, `docker` and the like only a plain `python -` after a separator in their quoted text is seen (`ssh h "cd x; python -"`). A variable counts as an interpreter when its name says python (`$PY`, `$PYTHON`, `$py_exe`) or the same command sets it to one; any other name is not known. `python -c` code that reads stdin itself is not looked into.

One side effect to know: a note or a failure report that holds a blocked command outside quotes, or in quotes the hook cannot pair (a quote left open, a `\"` that ends a word), is refused too. So are two harmless forms with the bare word in the command's place: a `python)` label on a line of its own or after a `|` in a shell `case`, and a shell function called `python`. Describe a blocked command in words ("the interpreter reading a script from standard input").

## Tests

Run from the Foundry repository, with your interpreter in place of `<python>`:

```
<python> hooks/test_no_python_stdin.py
<python> hooks/test_graph_readonly.py
<python> hooks/test_pre_tool.py
```

`<python> hooks/<hook>.py selftest` runs only that hook's table of cases, which lies in its `test_` file; where that file is not installed it says so and exits 2. The first two files run the command from `settings.example.json` (or from the project's own `.claude/settings.json` when they lie in `.claude/hooks`) in the hook shell, on scratch folders in the temp directory. The installer does not copy the `test_` files.
