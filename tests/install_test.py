#!/usr/bin/env python3
"""The installer, on scratch projects: `python tests/install_test.py`.

A fresh install and its manifest, a second install, an upgrade, a file someone changed, --force and its .bak, an
install from before the manifest, line ends, a file no longer shipped, links and paths that lead out of the project,
--uninstall, and what `founder.py doctor` says of the installed files.

The installer runs from a copy of this repository in the temp folder, so an "upstream" change can be made. The user's
skills folder is a temp folder too (FOUNDRY_HOME). Nothing is written outside the temp folder.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable
FAILS, OK = [], 0


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


def snapshot(folder):
    """Every file under `folder` with its bytes, and every link with where it points."""
    out = {}
    for p in sorted(folder.rglob("*")):
        if p.is_symlink():
            out[p.relative_to(folder).as_posix()] = "-> " + os.readlink(p)
        elif p.is_file():
            out[p.relative_to(folder).as_posix()] = p.read_bytes()
    return out


def link(path, target, folder=False):
    """A symbolic link, or False where this account may not make one (Windows without the right)."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(target, path, target_is_directory=folder)
        return True
    except (OSError, NotImplementedError):
        print(f"skip: no symbolic link can be made here ({path.name})")
        return False


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-install-", ignore_cleanup_errors=True) as td:
        base = Path(td).resolve()
        src, home, outside = base / "foundry", base / "home", base / "outside"
        home.mkdir()
        outside.mkdir()
        for d in ("tools", "profile", "skills", "hooks"):
            shutil.copytree(REPO / d, src / d, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(REPO / "install.py", src / "install.py")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FOUNDRY_", "GIT_"))}
        # HOME as well as FOUNDRY_HOME: the installer of an older base reads only that, and must not reach the real one
        env.update(FOUNDRY_HOME=str(home), HOME=str(home), USERPROFILE=str(home), PYTHONDONTWRITEBYTECODE="1",
                   PYTHONIOENCODING="utf-8", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

        def run(*args, cwd=base):
            r = subprocess.run([PY, *map(str, args)], cwd=str(cwd), env=env, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=300)
            return r.returncode, (r.stdout or "") + (r.stderr or "")

        def inst(project, *args):
            return run(src / "install.py", "--project", project, *args)

        def project(name):
            p = base / name
            p.mkdir()
            return p

        def manifest(p):
            f = p / ".foundry" / "installed.json"
            return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {"files": {}}

        def edit(f, extra="\n# changed\n"):
            f.write_bytes(f.read_bytes() + extra.encode())

        version = re.search(r'^VERSION = "([^"]+)"', (REPO / "tools" / "foundry_profile.py").read_text(encoding="utf-8"), re.M)[1]

        # --- a fresh install
        a = project("a")
        rc, out = inst(a, "--check", "--hooks")
        check("--check on a new project exits 1, writes nothing and does not say that hooks were copied",
              rc == 1 and not list(a.iterdir()) and "would write" in out and "Hooks copied" not in out, (rc, out))
        rc, out = inst(a, "--hooks")
        T = a / "scripts" / "foundry"
        man = manifest(a)
        check("a fresh install exits 0 and copies tools, templates, skills and hooks",
              rc == 0 and all((a / p).is_file() for p in (
                  "scripts/foundry/office.py", "scripts/foundry/templates/foundry.example.toml",
                  ".claude/skills/foundry-manager/references/commands.md", ".claude/hooks/graph_readonly.py")), (rc, out))
        on_disk = set(snapshot(a)) - {".foundry/installed.json"}
        check("the manifest holds the version and every file installed, no more", man.get("version") == version
              and set(man["files"]) == on_disk and len(on_disk) > 40, on_disk ^ set(man["files"]))
        check("no temporary file is left", not [p for p in on_disk if p.endswith(".tmp")])
        want = {f"scripts/foundry/{f.name}" for f in (src / "tools").glob("*.py")}
        want |= {f".claude/skills/{f.relative_to(src / 'skills').as_posix()}" for f in (src / "skills").rglob("*") if f.is_file()}
        check("every tool, skill and reference in the folders is installed", want <= on_disk, want - on_disk)
        check("the tests of the hooks are not", not any("/test_" in p for p in on_disk))

        # --- again, and --check when all is current
        before = snapshot(a)
        rc, out = inst(a)
        check("a second install changes nothing", rc == 0 and snapshot(a) == before and "0 new, 0 replaced" in out, (rc, out))
        rc, out = inst(a, "--check")
        check("--check exits 0 when everything is current, and remembers that hooks are installed",
              rc == 0 and f"{len(on_disk)} already current" in out, (rc, out))

        # --- line ends are not a difference
        crlf = T / "journal.py"
        crlf.write_bytes(crlf.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        rc, out = inst(a, "--check")
        check("a CRLF checkout of an installed file is not drift", rc == 0, (rc, out))

        # --- drift: a file someone changed
        edit(T / "rq.py")
        mine = (T / "rq.py").read_bytes()
        rc, out = inst(a, "--check")
        check("--check exits 1 on a changed file and names it", rc == 1 and "rq.py" in out and "1 kept" in out, (rc, out))
        rc, out = inst(a)
        check("an install keeps a changed file", rc == 0 and (T / "rq.py").read_bytes() == mine and "1 kept" in out, (rc, out))
        check("and does not take the change for its own", inst(a, "--check")[0] == 1)

        # --- an upgrade: upstream changes a file nobody touched, and one somebody did
        for n in ("rq.py", "sweep.py"):
            edit(src / "tools" / n, "\n# upstream\n")
        (src / "tools" / "brand_new.py").write_text("# new\n", encoding="utf-8")
        (src / "skills" / "gym" / "references" / "brand_new.md").write_text("new\n", encoding="utf-8")
        rc, out = inst(a)
        check("an upgrade replaces a file nobody changed, without --force and without a .bak, and keeps the other",
              rc == 0 and b"# upstream" in (T / "sweep.py").read_bytes() and (T / "rq.py").read_bytes() == mine
              and not list(a.rglob("*.bak-*")), (rc, out))
        check("and warns that a kept tool now stands beside newer ones", "warning: rq.py stayed as found" in out, out)
        check("an upgrade brings a new tool and a new reference", (T / "brand_new.py").is_file()
              and (a / ".claude/skills/gym/references/brand_new.md").is_file())
        rc, out = inst(a, "--force", "--check")
        check("--force with --check writes nothing", rc == 1 and (T / "rq.py").read_bytes() == mine, (rc, out))
        rc, out = inst(a, "--force")
        baks = list(T.glob("rq.py.bak-*"))
        check("--force replaces the changed file and keeps the old one beside it",
              rc == 0 and b"# upstream" in (T / "rq.py").read_bytes() and len(baks) == 1 and baks[0].read_bytes() == mine, (rc, out))
        inst(a, "--force")
        check("a second --force makes no second .bak", len(list(a.rglob("*.bak-*"))) == 1)
        for i in range(2):
            edit(T / "rq.py", f"\n# mine {i}\n")
            inst(a, "--force")
        texts = {f.read_bytes() for f in T.glob("rq.py.bak-*")}
        check("two --force runs in one second keep both old files", len(texts) == 3, len(texts))

        # --- a file this version no longer ships
        (src / "tools" / "brand_new.py").unlink()
        rc, out = inst(a, "--check")
        check("--check lists a file upstream no longer ships, and exits 1",
              rc == 1 and re.search(r"not shipped\s+.*brand_new\.py", out) and "1 no longer shipped" in out, (rc, out))
        rc, out = inst(a)
        check("an install lists it, leaves it, and keeps it in the manifest",
              rc == 0 and (T / "brand_new.py").is_file() and "scripts/foundry/brand_new.py" in manifest(a)["files"], (rc, out))
        (T / "brand_new.py").unlink()
        check("once it is removed by hand nothing is left to say", inst(a, "--check")[0] == 0)

        # --- doctor reads the manifest
        rc, out = run(T / "founder.py", "doctor", cwd=a)
        check("doctor: a whole install is one ok line with the version",
              re.search(rf"^ok +installed: version {re.escape(version)}, all \d+ files", out, re.M), out)
        edit(T / "rq.py")
        (T / "sweep.py").unlink()
        rc, out = run(T / "founder.py", "doctor", cwd=a)
        check("doctor: names the changed file (a note) and the missing tool (a PROBLEM)",
              re.search(r"^note +1 file\(s\) differ .*: scripts/foundry/rq\.py$", out, re.M)
              and re.search(r"^PROBLEM +installed file is gone: scripts/foundry/sweep\.py", out, re.M), out)
        prof = T / "foundry_profile.py"
        text = prof.read_text(encoding="utf-8")
        prof.write_text(text.replace(f'VERSION = "{version}"', 'VERSION = "0.0.1"'), encoding="utf-8", newline="\n")
        rc, out = run(T / "founder.py", "doctor", cwd=a)
        check("doctor: two versions mixed is a PROBLEM", re.search(r"^PROBLEM .*0\.0\.1.*two versions are mixed", out, re.M), out)
        (a / ".foundry" / "installed.json").write_text("[1, 2", encoding="utf-8")
        rc, out = run(T / "founder.py", "doctor", cwd=a)
        check("doctor: a damaged manifest is a PROBLEM, not a traceback",
              re.search(r"^PROBLEM +\.foundry/installed\.json cannot be read", out, re.M) and "Traceback" not in out, out)
        rc, out = inst(a)
        check("an install over a damaged manifest says so and writes a good one",
              rc == 0 and "cannot be read" in out and manifest(a).get("version") == version
              and "0.0.1" in prof.read_text(encoding="utf-8"), (rc, out))
        for text in ("null", "[]", '{"version": 4, "files": {}}', '{"version": "1", "files": {"x": 5}}',
                     '{"version": "1", "files": [], "kept": []}', '{"version": "1", "files": {}, "kept": 3}'):
            (a / ".foundry" / "installed.json").write_text(text, encoding="utf-8")
            rc, out = inst(a, "--check")
            rc2, out2 = inst(a, "--uninstall")
            check(f"a manifest of the wrong shape ({text}) is said, and nothing is uninstalled by it",
                  "does not have the shape" in out and rc2 == 2 and "Traceback" not in out + out2 and T.is_dir(), (rc, out, rc2, out2))

        # --- an install from before the manifest
        b = project("b")
        inst(b)
        TB = b / "scripts" / "foundry"
        (b / ".foundry" / "installed.json").unlink(missing_ok=True)
        edit(TB / "gm.py")
        old = (TB / "gm.py").read_bytes()
        rc, out = inst(b, "--uninstall")
        check("--uninstall without a manifest is refused and removes nothing", rc == 2 and "refused" in out and (TB / "rq.py").is_file(), (rc, out))
        rc, out = run(TB / "founder.py", "doctor", cwd=b)
        check("doctor: no manifest is a note", re.search(r"^note +no \.foundry/installed\.json", out, re.M), out)
        rc, out = inst(b)
        check("an upgrade with no manifest says so and keeps what differs", rc == 0 and "no .foundry/installed.json here" in out
              and (TB / "gm.py").read_bytes() == old, (rc, out))
        check("the kept file is listed as kept, not as installed", manifest(b).get("kept") == ["scripts/foundry/gm.py"]
              and "scripts/foundry/gm.py" not in manifest(b)["files"], manifest(b).get("kept"))
        rc, out = inst(b, "--force")
        check("--force then replaces it and keeps a .bak", rc == 0 and [f.read_bytes() for f in TB.glob("gm.py.bak-*")] == [old]
              and manifest(b).get("kept") == [], (rc, out))

        # --- paths and links that lead out of the project
        c = project("c")
        for bad in ("../outside/t", str(outside / "t")):
            rc, out = inst(c, "--tools-dir", bad)
            check(f"--tools-dir {'absolute' if os.path.isabs(bad) else bad} outside the project is refused, nothing is written",
                  rc == 2 and "refused" in out and not list(c.iterdir()) and not list(outside.iterdir()), (rc, out))
        if link(c / "scripts" / "foundry" / "office.py", outside / "planted.py"):
            rc, out = inst(c)
            check("a dangling link at a destination is refused, and nothing is written on either side",
                  rc == 2 and "symbolic link" in out and not list(outside.iterdir()) and set(snapshot(c)) == {"scripts/foundry/office.py"}, (rc, out))
            check("--force does not get past it", inst(c, "--force")[0] == 2 and not list(outside.iterdir()))
        d = project("d")
        if link(d / ".claude", outside, folder=True):
            rc, out = inst(d)
            check("a folder that is a link out of the project is refused",
                  rc == 2 and "leads outside" in out and not list(outside.iterdir()) and not (d / "scripts").exists(), (rc, out))
        e = project("e")
        (e / "scripts").write_text("a file\n", encoding="utf-8")
        rc, out = inst(e)
        check("a file where a folder is needed is a refusal, not a traceback", rc == 2 and "Traceback" not in out, (rc, out))
        rc, out = inst(base / "nowhere")
        check("a project that is no folder is refused", rc == 2 and "not a folder" in out, (rc, out))
        check("the repository itself is refused", inst(src)[0] == 2)

        # --- another tools folder is remembered
        f = project("f")
        rc, out = inst(f, "--tools-dir", "dev/crew", "--skills", "none")
        check("--tools-dir inside the project works", rc == 0 and (f / "dev/crew/office.py").is_file() and 'tools = "dev/crew"' in out, (rc, out))
        rc, out = inst(f)
        check("a later install keeps to the same folder and choice of skills",
              rc == 0 and not (f / "scripts").exists() and not (f / ".claude").exists(), (rc, out))

        rc, out = inst(f, "--hooks", "--skills", "none")
        (f / ".claude" / "hooks" / "graph_readonly.py").unlink(missing_ok=True)
        rc, out = inst(f, "--no-hooks")
        check("--no-hooks takes back an earlier --hooks", rc == 0 and not (f / ".claude/hooks/graph_readonly.py").exists()
              and manifest(f).get("hooks") is False and inst(f, "--check")[0] == 0, (rc, out))

        # --- a tools folder the manifest could not name: ~ would mean the user's own folder
        t = project("t")
        for bad in ("~/.claude/skills", "~/crew", *(["dev\\crew"] if os.name != "nt" else [])):
            rc, out = inst(t, "--tools-dir", bad)
            check(f"--tools-dir {bad} left as it is by the shell is refused, nothing is written",
                  rc == 2 and "refused" in out and not list(t.iterdir()) and not list(home.iterdir()), (rc, out))

        # --- a file that cannot be written, as one in use on Windows
        k = project("k")
        inst(k)
        for n in ("rq.py", "gm.py"):
            edit(src / "tools" / n, "\n# later\n")
        broken = base / "broken.py"
        broken.write_text(f"import sys\nsys.path.insert(0, {str(src)!r})\nsys.dont_write_bytecode = True\nimport install\n"
                          "put = install.put\n\n\ndef refuse(src, dst):\n    if dst.name == 'rq.py':\n"
                          "        raise PermissionError(13, 'in use')\n    put(src, dst)\n\n\ninstall.put = refuse\n"
                          "sys.exit(install.main(sys.argv))\n", encoding="utf-8")
        rc, out = run(broken, "--project", k)
        check("a file that cannot be written: exit 1, and the others are upgraded", rc == 1 and "1 FAILED" in out
              and b"# later" in (k / "scripts/foundry/gm.py").read_bytes(), (rc, out))
        rc, out = run(k / "scripts/foundry/founder.py", "doctor", cwd=k)
        check("doctor: that install is not whole", re.search(r"^PROBLEM +the last install could not write 1 .*rq\.py", out, re.M)
              and "as install.py wrote them" not in out, out)
        rc, out = inst(k)
        check("the next install mends it", rc == 0 and "failed" not in manifest(k) and inst(k, "--check")[0] == 0, (rc, out))

        # --- names in the manifest that no file can have
        good = manifest(k)
        for what, doc in (("half a surrogate pair", {**good, "files": {**good["files"], "a\ud800/x": {"sha256": "0", "from": "tools/x"}}}),
                          ("a NUL in tools_dir", {**good, "tools_dir": "a\0b"})):
            (k / ".foundry" / "installed.json").write_text(json.dumps(doc), encoding="utf-8")
            outs = [inst(k, "--check"), inst(k, "--uninstall", "--check"), run(k / "scripts/foundry/founder.py", "doctor", cwd=k)]
            check(f"a manifest with {what} is no traceback", not any("Traceback" in o for _, o in outs), outs)

        # --- uninstall
        g = project("g")
        inst(g, "--hooks")
        TG = g / "scripts" / "foundry"
        run(TG / "founder.py", "init", "--project", "g", cwd=g)
        (g / "out" / "foundry").mkdir(parents=True, exist_ok=True)
        (g / "out" / "foundry" / "roster.json").write_text("{}\n", encoding="utf-8")
        (g / "scripts" / "own.py").write_text("mine\n", encoding="utf-8")
        edit(TG / "board.py")
        (TG / "__pycache__").mkdir(exist_ok=True)
        (TG / "__pycache__" / "office.cpython-311.pyc").write_bytes(b"x")
        settings = g / ".claude" / "settings.json"
        settings.write_text('{"hooks": "python .claude/hooks/graph_readonly.py"}\n', encoding="utf-8")
        own = {k: v for k, v in snapshot(g).items() if k not in manifest(g)["files"]
               and not k.startswith("scripts/foundry/") and k != ".foundry/installed.json"}
        before = snapshot(g)
        rc, out = inst(g, "--uninstall", "--check")
        check("--uninstall --check removes nothing", rc == 0 and snapshot(g) == before and "would remove" in out, (rc, out))
        # a manifest that names the project's own record or a place outside, with the right hash
        man, prof = manifest(g), g / ".foundry" / "foundry.toml"

        victim = outside / "victim.txt"
        victim.write_bytes(b"keep\n")
        sha = lambda p: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()  # noqa: E731
        for key, path in ((".foundry/foundry.toml", prof), (".foundry/rules.md", g / ".foundry/rules.md"),
                          ("out/foundry/roster.json", g / "out/foundry/roster.json"),
                          ("docs/progress/state.json", g / "docs/progress/state.json"),
                          ("../outside/victim.txt", victim), (victim.as_posix(), victim)):
            man["files"][key] = {"sha256": sha(path), "from": "tools/office.py"}
        (g / ".foundry" / "installed.json").write_text(json.dumps(man), encoding="utf-8")
        rc, out = inst(g, "--uninstall")
        after = snapshot(g)
        check("--uninstall removes the unchanged files and leaves the changed one and the project's own",
              rc == 0 and not (TG / "office.py").exists() and not (g / ".claude" / "skills").exists() and (TG / "board.py").is_file()
              and all(after.get(k) == v for k, v in own.items()), (rc, out, sorted(set(own) - set(after))))
        check("it never removes the profile, the rules, the office or the state, whatever the manifest says, nor a file outside",
              victim.is_file() and all((g / p).is_file() for p in (
                  ".foundry/foundry.toml", ".foundry/rules.md", "out/foundry/roster.json", "docs/progress/state.json")), out)
        check("hooks that a settings file still runs are left", (g / ".claude/hooks/graph_readonly.py").is_file()
              and "settings file still runs" in out, out)
        check("the bytecode of a removed tool goes with it", not (TG / "__pycache__" / "office.cpython-311.pyc").exists())
        man = manifest(g)
        check("the manifest keeps only what is left", "scripts/foundry/board.py" in man["files"]
              and "scripts/foundry/office.py" not in man["files"], list(man["files"]))
        h = project("h")
        inst(h, "--hooks")
        mine = home / ".claude" / "settings.json"
        mine.parent.mkdir(exist_ok=True)
        mine.write_text('{"hooks": "graph_readonly.py"}\n', encoding="utf-8")
        rc, out = inst(h, "--uninstall", "--check")
        check("hooks that the user's own settings run are left too", "settings file still runs" in out, out)
        mine.unlink()
        mine.parent.rmdir()
        rc, out = inst(h, "--uninstall")
        check("a whole uninstall leaves no file and no folder behind", rc == 0 and not list(h.iterdir()), (rc, out, list(snapshot(h))))
        rc, out = inst(h, "--uninstall", "--force")
        check("--uninstall takes no --force", rc == 2, (rc, out))

        # --- the user's own skills folder, shared by every project
        i, skill = project("i"), home / ".claude" / "skills" / "foundry-manager" / "SKILL.md"
        rc, out = inst(i, "--skills", "user")
        check("--skills user installs into the user's folder", rc == 0 and skill.is_file() and not (i / ".claude").exists(), (rc, out))
        check("a later --check remembers it", inst(i, "--check")[0] == 0)
        rc, out = inst(i, "--uninstall")
        check("--uninstall leaves the skills every project shares", rc == 0 and skill.is_file() and not (i / "scripts").exists(), (rc, out))
        rc, out = inst(i, "--uninstall", "--skills", "user")
        check("--uninstall --skills user removes them, and the manifest with them",
              rc == 0 and not skill.exists() and not (i / ".foundry" / "installed.json").exists(), (rc, out))

        rc, out = run(src / "install.py", "--version")
        check("--version", rc == 0 and out.split()[:2] == ["install.py", version], (rc, out))
        rc, out = run(src / "install.py", "--help")
        check("--help", rc == 0 and "--uninstall" in out, (rc, out))
        check("the repository it runs from is not written to", not list(src.rglob("__pycache__")) and not list(src.rglob("*.tmp")))
    print(f"install_test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
