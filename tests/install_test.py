#!/usr/bin/env python3
"""install.py: a first install, a second, an upgrade, and files the project changed. `python tests/install_test.py`.

Works in a temp folder only. Standard library only.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import install  # noqa: E402

ok, bad = 0, []


def check(name, cond, detail=""):
    global ok
    if cond:
        ok += 1
    else:
        bad.append(name)
        print(f"FAIL {name}\n     {str(detail)[-900:]}")


def main():
    with tempfile.TemporaryDirectory() as td:
        proj = Path(td)
        tools = proj / "scripts" / "foundry"

        def run(*args):
            r = subprocess.run([sys.executable, str(HERE / "install.py"), "--project", str(proj), "--hooks", *args],
                               capture_output=True, text=True, encoding="utf-8", timeout=60)
            return r.returncode, r.stdout + r.stderr

        code, out = run("--check")
        check("--check writes nothing", code == 0 and not list(proj.iterdir()), out)
        code, out = run()
        n = json.loads((tools / install.RECORD).read_text(encoding="utf-8"))
        check("a first install records what it wrote", code == 0 and n["version"] == install.version() and "office.py" in n["files"], out)
        code, out = run()
        check("a second changes nothing", " 0 new, 0 updated, 0 replaced" in out and " 0 kept" in out, out)

        # an earlier version's file, as its own install left it
        rec = tools / install.RECORD
        old = tools / "rq.py"
        old.write_text("# an older rq.py\n", encoding="utf-8")
        n["files"]["rq.py"] = install.sha(old)
        rec.write_text(json.dumps(n), encoding="utf-8")
        mine = tools / "journal.py"
        mine.write_text("# changed by the project\n", encoding="utf-8")
        code, out = run()
        check("an upgrade replaces what an install wrote", old.read_bytes() == (HERE / "tools" / "rq.py").read_bytes() and "1 updated" in out, out)
        check("and keeps what the project changed", mine.read_text(encoding="utf-8").startswith("# changed") and "1 kept" in out, out)
        code, out = run()
        check("it is kept the next time too", "1 kept" in out and mine.read_text(encoding="utf-8").startswith("# changed"), out)
        crlf = tools / "sweep.py"
        crlf.write_bytes(crlf.read_bytes().replace(b"\n", b"\r\n"))
        code, out = run()
        check("line ends alone are not a change", "1 kept" in out and "0 updated" in out, out)
        code, out = run("--force")
        check("--force replaces it and keeps a copy", "1 replaced" in out and list(tools.glob("journal.py.bak-*")), out)
    released = json.loads((HERE / "released.json").read_text(encoding="utf-8"))["sha256"]
    check("0.2.1's files are known", len(released) > 40 and all(len(x) == 64 for x in released), len(released))
    v = install.version()
    check("the version is the same in the profile tool, the changelog and the README",
          f"\n## {v} (" in (HERE / "CHANGELOG.md").read_text(encoding="utf-8")
          and f"Version {v}," in (HERE / "README.md").read_text(encoding="utf-8"), v)
    print(f"install test: {ok} ok, {len(bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
