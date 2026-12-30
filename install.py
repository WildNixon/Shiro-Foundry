#!/usr/bin/env python3
"""Install Shiro Foundry into a project, upgrade it, compare it, or take it out again.

    python install.py --project DIR [--skills project|user|none] [--tools-dir scripts/foundry]
                      [--hooks|--no-hooks] [--force] [--dry-run]
    python install.py --check --project DIR      what an install would change; writes nothing (same as --dry-run).
                                                 Exit 1 when it would change or leave anything different, or when the
                                                 project holds a file this version no longer ships
    python install.py --uninstall --project DIR [--skills user] [--dry-run]
    python install.py --version

Copies:
  tools/*.py and the templates      -> DIR/<tools-dir>/           (default scripts/foundry; templates/ beside them)
  skills/*                          -> DIR/.claude/skills/        (--skills project, the default)
                                       or ~/.claude/skills/       (--skills user: one copy for every project)
  hooks/*.py                        -> DIR/.claude/hooks/         (only with --hooks; it never edits settings.json:
                                                                   hooks/settings.example.json shows the block to add,
                                                                   and adding it is the user's own step)

It writes down what it installed in DIR/.foundry/installed.json: the version, and a hash of each file. A later run
reads it: --skills, --tools-dir and --hooks then default to what was installed, and a file nobody changed since is
replaced by the new version. Any other file that exists and differs is kept and listed, unless --force (then the old
one is saved beside it as <name>.bak-<date>). An install from before the manifest (0.3.0 and older) has files of
unknown origin: those that differ are kept until --force.

Nothing outside DIR (or ~/.claude/skills with --skills user) is touched: a --tools-dir that leads out of DIR and a
destination that is a symbolic link are refused before anything is written. An install deletes nothing. --uninstall
removes only the files of the manifest that are still as they were installed, never the profile, the rules, the
office or the state; the skills in ~/.claude/skills stay unless --skills user is given with it. git is never run.
Afterwards: `python DIR/<tools-dir>/founder.py init`, then `founder.py doctor`.
Exit codes: 0 done; 1 --check found a difference, or a file could not be written; 2 refused, nothing was changed.
Standard library only; Python 3.11 or newer.
"""

import argparse
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
fp = None  # tools/foundry_profile.py, loaded in main() once the interpreter is known to be new enough for it


class Refused(Exception):
    """The install will not start; the message says why. Nothing has been written."""


def plan(project, skills, tools_rel, hooks):
    """[(source, its name in this repository, destination, its name in the manifest, the folder it must stay in)].
    What is copied is what the folders hold: a new tool, skill, reference or hook needs no line here."""
    steps = []

    def add(folder, files, dest_key):
        for f in files:
            rel = f.relative_to(HERE / folder).as_posix()
            key = f"{dest_key}/{rel}".removeprefix("./")
            if key.startswith(fp.USER_SKILLS + "/"):
                base = fp.user_skills()
                dst = base / rel
            else:
                base, dst = project, project / key
            steps.append((f, f"{folder}/{rel}", dst, key, base))

    def under(folder):
        return [f for f in sorted((HERE / folder).rglob("*")) if f.is_file() and "__pycache__" not in f.parts]

    add("tools", sorted((HERE / "tools").glob("*.py")), tools_rel)
    add("profile", under("profile"), f"{tools_rel}/templates")
    if skills != "none":
        add("skills", under("skills"), ".claude/skills" if skills == "project" else fp.USER_SKILLS)
    if hooks:
        add("hooks", [f for f in sorted((HERE / "hooks").glob("*.py")) if not f.name.startswith("test_")], ".claude/hooks")
        # python keeps its compiled copies beside the hooks: untracked, they would stop a counted run
        src, dst = HERE / "hooks" / ".gitignore", project / ".claude" / "hooks" / ".gitignore"
        if src.is_file() and (not dst.exists() or fp.file_digest(dst) == fp.file_digest(src)):  # your own is left alone
            add("hooks", [src], ".claude/hooks")
    return steps


def tools_folder(project, text):
    """--tools-dir as a path relative to the project, links followed. Refused when it leaves the project."""
    try:
        full = (project / text).resolve()
    except (OSError, RuntimeError, ValueError) as e:
        raise Refused(f"--tools-dir {text!r} cannot be followed ({e})") from None
    if not full.is_relative_to(project):
        raise Refused(f"--tools-dir {text} leads outside the project ({full})")
    if full.is_relative_to(HERE):
        raise Refused(f"--tools-dir {text} is inside the Shiro Foundry repository itself")
    rel = full.relative_to(project).as_posix()
    # a ~ the shell left as it is would name the user's own folder in the manifest; a backslash is a name on Linux
    if rel.startswith("~") or fp.installed_path(project, f"{rel}/x".removeprefix("./")) is None:
        raise Refused(f"--tools-dir {text!r} has a ~, a colon, a backslash or a character that is not text in its name; "
                      f"{fp.MANIFEST} could not name the files in it")
    return rel


def unsafe(base, dst):
    """Why `dst` must not be written, or ''. A copy follows links, so one that leads out would write out there."""
    try:
        if dst.is_symlink():
            return "is a symbolic link"
        if dst.exists() and not dst.is_file():
            return "is not a file"
        if not dst.parent.resolve().is_relative_to(base.resolve()):
            return f"leads outside {base} through a link"
        for d in dst.parents:
            if d == base:
                break
            if d.exists() and not d.is_dir():
                return f"cannot be written: {d} is a file"
    except (OSError, RuntimeError) as e:
        return f"cannot be followed ({e})"
    return ""


def put(src, dst):
    """Copy one file whole or not at all: a temporary file beside it, then a replace."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=dst.name + ".", suffix=".tmp", dir=dst.parent)
    os.close(fd)
    try:
        shutil.copy2(src, tmp)
        fp.replace_file(tmp, dst)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def save_old(dst):
    """Keep `dst` as <name>.bak-<date>; an older copy of the same second is never written over."""
    name = f"{dst.name}.bak-{dt.datetime.now():%Y%m%d-%H%M%S}"
    bak, n = dst.with_name(name), 1
    while os.path.lexists(bak):
        n += 1
        bak = dst.with_name(f"{name}-{n}")
    shutil.copy2(dst, bak)


def write_manifest(project, doc):
    """False when it could not be written; the reason is printed."""
    path = project / fp.MANIFEST
    text = json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
    try:
        if path.read_text(encoding="utf-8") == text:
            return True
    except (OSError, ValueError):
        pass
    try:
        fp.atomic_write(path, text)
    except OSError as e:
        print(f"{'FAILED':<14}{path}: {e}\nwhat was done above is not written down; run this again once the file can be written")
        return False
    return True


def install(args, project, man, trouble):
    old = man or {}
    files = old.get("files", {})
    skills = args.skills or (old.get("skills") if old.get("skills") in ("project", "user", "none") else "project")
    typed = args.tools_dir or (old.get("tools_dir") if isinstance(old.get("tools_dir"), str) else "") or "scripts/foundry"
    hooks = old.get("hooks") is True if args.hooks is None else args.hooks
    tools_rel = tools_folder(project, typed)
    steps = plan(project, skills, tools_rel, hooks)
    bad = [f"{dst} {why}" for _, _, dst, _, base in steps if (why := unsafe(base, dst))]
    why = unsafe(project, project / fp.MANIFEST)
    if why:
        bad.append(f"{project / fp.MANIFEST} {why}")
    if bad:
        raise Refused("\n         ".join(bad))

    if man:
        print(f"installed: version {man['version']}; this Foundry is {fp.VERSION}")
    elif trouble:
        print(f"{trouble}: the files already there are treated as of unknown origin")
    elif any(dst.exists() for _, _, dst, _, _ in steps):
        print(f"no {fp.MANIFEST} here, and some of the files are: an install from before 0.4.0, or files of another "
              "origin. One that differs is kept until --force")
    now, kept_names, failed, old_tools = {}, [], [], []
    new = same = kept = replaced = 0
    for src, name, dst, key, _ in steps:
        have, want = fp.file_digest(dst), fp.file_digest(src)
        entry = {k: v for k, v in files[key].items() if k != "left"} if key in files else None
        ours = entry is not None and have == entry["sha256"]  # as it was installed: nobody's work is in it
        note = ""
        if dst.exists() and have is not None and have == want:
            same += 1
        elif dst.exists() and not ours and not args.force:
            kept += 1
            if name.startswith("tools/"):
                old_tools.append(dst.name)
            print(f"{'kept':<14}{dst} (it differs; --force replaces it and keeps a .bak)")
            if entry is not None:
                now[key] = entry
            else:
                kept_names.append(key)
            continue
        else:
            fresh = not dst.exists()
            try:
                if not args.dry:
                    if not fresh and not ours:
                        save_old(dst)
                    put(src, dst)
            except OSError as e:
                failed.append(key)
                print(f"{'FAILED':<14}{dst}: {e}")
                if entry is not None:
                    now[key] = entry
                continue
            if fresh:
                new += 1
                verb = "would write" if args.dry else "wrote"
            else:
                replaced += 1
                verb = "would replace" if args.dry else "replaced"
                note = " (unchanged since it was installed)" if ours else ""
            print(f"{verb:<14}{dst}{note}")
        now[key] = {"sha256": want, "from": name}

    # what an earlier install wrote and this one does not
    gone = 0
    for key, entry in files.items():
        path = fp.installed_path(project, key)
        if key in now or path is None or not path.exists():
            continue
        now[key] = {**entry, "left": True}  # still --uninstall's to remove; no fault when it is gone (doctor)
        if (HERE / entry["from"]).is_file():
            print(f"{'left':<14}{path} (installed earlier; not part of this install)")
        else:
            gone += 1
            print(f"{'not shipped':<14}{path} (this version no longer has it; it is left for you to remove)")

    print(f"\n{'dry run: ' if args.dry else ''}{new} new, {replaced} replaced, {same} already current, {kept} kept as they were"
          + (f", {gone} no longer shipped" if gone else "") + (f", {len(failed)} FAILED" if failed else ""))
    if old_tools and (new or replaced or (man and man["version"] != fp.VERSION)):  # the tools import each other
        print(f"warning: {', '.join(old_tools)} {'would stay' if args.dry else 'stayed'} as found beside tools of version "
              f"{fp.VERSION}: they may not run together. Bring your change into the new file, or use --force (it keeps a .bak)")
    if not args.dry:
        doc = {"version": fp.VERSION, "tools_dir": tools_rel, "skills": skills, "hooks": hooks,
               "files": dict(sorted(now.items())), "kept": sorted(kept_names)}
        if failed:
            doc["failed"] = sorted(failed)  # still the old file, or none: doctor must not call this install whole
        if not write_manifest(project, doc):
            return 1
    if tools_rel != "scripts/foundry":
        print(f'Set `tools = "{tools_rel}"` under [paths] in {project / ".foundry" / "foundry.toml"}: briefs print that path.')
    if hooks and not args.dry:
        print(f"Hooks copied. To switch them on, add the block from {HERE / 'hooks' / 'settings.example.json'} to "
              f"{project / '.claude' / 'settings.json'} yourself.")
    if args.dry:
        return 1 if new + replaced + kept + gone else 0
    t = project / tools_rel / "founder.py"
    print("\nNext:" + ("" if (project / ".foundry" / "foundry.toml").is_file() else f'\n  python "{t}" init --project "<name>"')
          + f'\n  python "{t}" doctor')
    return 1 if failed else 0


def project_record(project):
    """What --uninstall never removes, whatever the manifest says: the profile, the rules, the office, the state."""
    paths = {k: fp.DEFAULTS["paths"][k] for k in ("rules", "office", "state")}
    try:
        import tomllib
        doc = tomllib.loads((project / ".foundry" / "foundry.toml").read_text(encoding="utf-8"))
        have = doc.get("paths")
        paths.update({k: v for k, v in (have if isinstance(have, dict) else {}).items() if k in paths and isinstance(v, str) and v.strip()})
    except (OSError, ValueError):
        pass
    return [project / ".foundry" / "foundry.toml", project / ".foundry" / "gm.toml", *(project / v for v in paths.values())]


def remove(path, stop):
    """Delete one installed file, the bytecode Python made of it, and the folders that leaves empty, up to `stop`."""
    path.unlink()
    cache = path.parent / "__pycache__"
    if path.suffix == ".py" and cache.is_dir() and not cache.is_symlink():
        for c in cache.glob(f"{path.stem}.*.pyc"):
            c.unlink(missing_ok=True)
    for d in (cache, *path.parents):
        if d == stop:
            break
        try:
            d.rmdir()  # refuses a folder that holds anything
        except FileNotFoundError:
            continue
        except OSError:
            if d != cache:
                break


def uninstall(args, project, man, trouble):
    if man is None:
        raise Refused(f"{trouble or 'no ' + fp.MANIFEST + ' in this project'}: which files were installed is not known. "
                      "Run the installer once to write it, or remove the files by hand (docs/troubleshooting.md)")
    why = unsafe(project, project / fp.MANIFEST)
    if why:
        raise Refused(f"{project / fp.MANIFEST} {why}")
    record = [p.resolve() for p in project_record(project)]
    settings = ""
    for folder, name in ((project / ".claude", "settings.json"), (project / ".claude", "settings.local.json"),
                         (fp.user_skills().parent, "settings.json")):  # the last is the user's own, for every project
        f = folder / name
        settings += f.read_text(encoding="utf-8", errors="replace") if f.is_file() else ""
    hooks_on = any(e["from"].startswith("hooks/") and Path(e["from"]).name in settings for e in man["files"].values())
    left, removed, shared, failed = {}, 0, 0, 0
    for key, entry in man["files"].items():
        path, user = fp.installed_path(project, key), key.startswith(fp.USER_SKILLS + "/")
        if user and args.skills != "user":
            left[key] = entry
            shared += 1
            continue
        if path is None:
            left[key] = entry
            print(f"{'left':<14}{key} (the manifest names a place outside the project)")
            continue
        if not os.path.lexists(path):
            continue
        real = path.resolve()
        why = ("it is the project's own record" if any(real == r or real.is_relative_to(r) for r in record)
               else "it is a symbolic link" if path.is_symlink()
               else "it was changed since it was installed" if fp.file_digest(path) != entry["sha256"]
               else "a settings file still runs the hooks: take their block out, then run this again"
               if hooks_on and entry["from"].startswith("hooks/") else "")
        if not why and not args.dry:
            try:
                remove(path, fp.user_skills() if user else project)
            except OSError as e:
                why = f"it could not be removed: {e}"
                failed += 1
        if why:
            left[key] = entry
            print(f"{'left':<14}{path} ({why})")
            continue
        removed += 1
        print(f"{'would remove' if args.dry else 'removed':<14}{path}")
    if shared:
        print(f"{'left':<14}{shared} skill file(s) in {fp.user_skills()}: every project of yours shares them "
              "(--uninstall --skills user removes them)")
    if not args.dry:
        if left:
            failed += not write_manifest(project, {**man, "files": left})
        else:
            (project / fp.MANIFEST).unlink(missing_ok=True)
            try:
                (project / fp.MANIFEST).parent.rmdir()  # refuses a folder that holds anything: the profile, the rules
            except OSError:
                pass
    print(f"\n{'dry run: ' if args.dry else ''}{removed} removed, {len(left)} left")
    print("The project's own record is as it was: the profile and the rules (.foundry/), the office, the state, the roadmap, "
          "the gym.")
    return 1 if failed else 0


def main(argv):
    global fp
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Install Shiro Foundry into a project, upgrade it, compare it, or take it out again.")
    ap.add_argument("--version", action="store_true", help="print the version this repository installs")
    ap.add_argument("--project", help="the project's main checkout (required)")
    ap.add_argument("--skills", choices=("project", "user", "none"),
                    help="where the skills go (default: as installed before, else project)")
    ap.add_argument("--tools-dir", help="where the tools go inside the project (default: as installed before, else scripts/foundry)")
    ap.add_argument("--hooks", action=argparse.BooleanOptionalAction, default=None,
                    help="also copy the hooks into .claude/hooks; settings.json is yours to edit (default: as installed before, else no)")
    ap.add_argument("--force", action="store_true", help="replace files that differ (the old one is kept as .bak-<date>)")
    ap.add_argument("--uninstall", action="store_true", help="remove the installed files that nobody changed")
    ap.add_argument("--dry-run", "--check", dest="dry", action="store_true",
                    help="write nothing; say what would change, and exit 1 when an install would find a difference")
    args = ap.parse_args(argv[1:])
    if sys.version_info < (3, 11):
        print("refused: Python 3.11 or newer is needed (the tools read TOML with tomllib)")
        return 2
    sys.dont_write_bytecode = True  # this repository is read, not written
    sys.path.insert(0, str(HERE / "tools"))
    import foundry_profile
    fp = foundry_profile
    if args.version:
        print(f"install.py {fp.VERSION} (Shiro Foundry)")
        return 0
    if not args.project:
        ap.error("the following arguments are required: --project")
    if args.uninstall and (args.force or args.hooks is not None or args.tools_dir or args.skills in ("project", "none")):
        ap.error("--uninstall goes by the manifest: only --skills user and --dry-run go with it")
    project = Path(args.project).resolve()
    try:
        if not project.is_dir():
            raise Refused(f"{project} is not a folder")
        if project == HERE:
            raise Refused("--project is the Shiro Foundry repository itself")
        man, trouble = fp.read_manifest(project)
        return (uninstall if args.uninstall else install)(args, project, man, trouble)
    except Refused as e:
        print(f"refused: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
