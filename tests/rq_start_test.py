#!/usr/bin/env python3
"""rq.py and the moment a job's shell starts: `python tests/rq_start_test.py`.

  - a stop signal that arrives when the shell is up and before Popen has returned ends the job; it is not left running
    in a seat that is then released;
  - a shell that cannot be started leaves later stops working at once;
  - the line that says the job started is written with its newline in one piece: the job prints to the same place.

The signal is raised inside Popen itself, so nothing here rests on how fast the machine is.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FAILS, OK = [], 0

INSIDE = r'''
import os, signal, subprocess, sys
sys.path.insert(0, sys.argv[1])
import rq
mode, made, real = sys.argv[2], [], subprocess.Popen

class Popen(real):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        made.append(self)
        if mode == "stop" and len(made) == 1:  # the shell is up, and run_line does not have it yet
            signal.raise_signal(signal.SIGTERM)

subprocess.Popen = Popen
rq.on_stop_signals()
job = "import time; time.sleep(60)" if mode == "stop" else "pass"

class Out:
    said = []
    def write(self, text):
        self.said.append(text)
    def flush(self):
        pass

out, sys.stdout = sys.stdout, Out()
end = "none"
try:
    if mode == "missing":
        try:
            rq.run_line("no-such-shell-here", job, dict(os.environ))
        except OSError:
            signal.raise_signal(signal.SIGTERM)
    else:
        rq.run_line(sys.executable, job, dict(os.environ), said="rq: started [t]")
except SystemExit as e:
    end = e.code
said, sys.stdout = Out.said, out
gone = True
if made:
    try:
        made[0].wait(timeout=20)
    except subprocess.TimeoutExpired:
        gone = False
        made[0].kill()
print("END", end, "GONE", gone, "WHOLE", "rq: started [t]\n" in said)
'''


def check(name, cond, got=None):
    global OK
    if cond:
        OK += 1
    else:
        FAILS.append(name)
        print(f"FAIL {name}" + (f": {str(got)[-1500:]}" if got is not None else ""))


def main():
    with tempfile.TemporaryDirectory(prefix="foundry-rq-start-") as td:
        env = {k: v for k, v in os.environ.items() if not k.startswith("FOUNDRY_")}

        def inside(mode):
            r = subprocess.run([sys.executable, "-B", "-c", INSIDE, str(REPO / "tools"), mode], cwd=td, env=env,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            return r.stdout + r.stderr

        out = inside("stop")
        check("a stop signal while the shell is being started ends the job and the run (143)", "END 143 GONE True" in out, out)
        out = inside("missing")
        check("a shell that cannot be started: a stop after it is raised at once", "END 143" in out, out)
        out = inside("plain")
        check("the `started` line and its newline are one write", "END none GONE True WHOLE True" in out, out)
    print(f"rq start test: {OK} ok, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
