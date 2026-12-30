#!/usr/bin/env python3
"""flow.py's own cases, with no project read: `python tests/flow_selftest.py`, or `python tools/flow.py selftest --logic`."""
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # nothing is written outside the temp folder, a .pyc included
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import flow_graph  # noqa: E402
import foundry_profile as fp  # noqa: E402
import flow  # noqa: E402
from flow import (  # noqa: E402
    LANE, LATE, P, ROADMAP, brief, build_model, findings, flow_numbers, id_segments, ids_in, parse_roadmap,
    render, stage_order
)

FIXTURE = """
| **R0 Starts** | it starts | APP-01, 02 | M1 | x |
| **1.0** | the goal | every P0 PASS | none | x |

- **M1 start (lane G1):** done. → APP-01, 02; the base for DATA-01.

**Lanes** (each milestone's gym lane): M1 G1, M2 G2, M3 none yet.

| M1 | Start | APP-01–02 | First |
| M2 | Data | DATA-01 (the store) | Needs M1 and D2 |
| M3 | Ship | DATA-02 | Last. After M2 |

| APP-01 | P0 | PASS | M1 | n |
| APP-02 | P0 | Part | M1 | n |
| DATA-01 | P0→P1* | Planned | M2 | n |
| DATA-02 | P0 | Open | M3 | n |

| **P0** | 1 | 1 | 0 | 0 | 1 | 3 |
| **P1** | 0 | 0 | 1 | 0 | 0 | 1 |

| D1 | One | **Decided:** yes | the user | M1 |
| D2 | Two | Open: which store | the user | M2 (DATA-01); R0's exit |
"""


def logic_checks():
    """The checks that need no project: the ID lists, a small roadmap, and a build for a project that has nothing
    yet. Returns the lines that failed. It writes nothing outside a temp folder."""
    import tempfile
    bad = []

    def check(name, cond, got=None):
        if not cond:
            bad.append(f"logic: {name}" + (f" (got {got!r})" if got is not None else ""))

    if all(P.get(f"roadmap.{k}") == fp.DEFAULTS["roadmap"][k] for k in ("requirement_id", "tiers", "stage_id", "milestone_id", "decision_id")) \
            and "1.0" in LATE and re.fullmatch(LANE, "G1"):
        check("a short list", ids_in("SHELL-01, 03, 04, 06; GFX-05") == ["SHELL-01", "SHELL-03", "SHELL-04", "SHELL-06", "GFX-05"])
        check("a run and a remark", ids_in("SET-01–03, SEC-01 (rest); also FS-02") == ["SET-01", "SET-02", "SET-03", "SEC-01", "FS-02"])
        check("a date is not an ID", ids_in("FS-02 (2026-01-05); 2026-01-05") == ["FS-02"], ids_in("FS-02 (2026-01-05); 2026-01-05"))
        check("a bullet's closing remark", id_segments(" BUNDLE-01, GFX-01 (more), SEC-07; the foundation for APP-01 and GFX-02.") == ["BUNDLE-01", "GFX-01", "SEC-07"])
        check("a bullet's short list", id_segments(" SHELL-01, 03; GFX-05.") == ["SHELL-01", "SHELL-03", "GFX-05"])
        reqs, stages, ms, lanes, decisions, warns = parse_roadmap(FIXTURE)
        check("requirement rows", {k: (q["p"], q["status"]) for k, q in reqs.items()} == {
            "APP-01": ("P0", "PASS"), "APP-02": ("P0", "Part"), "DATA-01": ("P1", "Planned"), "DATA-02": ("P0", "Open")}, reqs)
        check("stage rows", stage_order(stages) == ["R0", "1.0"] and stages["R0"]["ids"] == ["APP-01", "APP-02"]
              and stages["1.0"]["ids"] == ["APP-01", "APP-02", "DATA-02"], stages)
        check("milestone rows", ms["M1"]["closes"] == ["APP-01", "APP-02"] and ms["M2"]["deps"] == ["M1"] and ms["M2"]["dgates"] == ["D2"]
              and ms["M3"]["last"] and ms["M3"]["deps"] == ["M2"], ms)
        check("lanes", lanes == {"M1": "G1", "M2": "G2"}, lanes)
        check("decisions", decisions["D1"]["state"] == "decided" and decisions["D2"]["state"] == "open"
              and decisions["D2"]["targets"] == {"M2": ["DATA-01"], "R0": None}, decisions)
        check("the Count table agrees", warns == [], warns)
        check("a wrong Count is told", any("Count table" in w for w in parse_roadmap(FIXTURE.replace("| 1 | 1 | 0 | 0 | 1 | 3 |", "| 2 | 1 | 0 | 0 | 1 | 4 |"))[5]))
        check("an unknown status word is told", any("did not parse" in w for w in parse_roadmap(FIXTURE.replace("| Open | M3 |", "| Later | M3 |"))[5]))
        # a pipe inside a cell, escaped: the row keeps its five cells, each with its own text
        piped = parse_roadmap(FIXTURE.replace("| D2 | Two | Open: which store |", "| D2 | Two \\| or three | Open: a \\| b |"))
        d2 = piped[4].get("D2", {})
        check("a decision row with an escaped pipe parses, cell by cell", piped[5] == [] and d2.get("what") == "Two | or three"
              and d2.get("stands") == "Open: a | b" and d2.get("owner") == "the user" and d2.get("targets") == {"M2": ["DATA-01"], "R0": None}, (d2, piped[5]))
        piped = parse_roadmap(FIXTURE.replace("| M2 | Data |", "| M2 | Data \\| more |"))
        check("a milestone row with an escaped pipe parses", piped[5] == [] and piped[2]["M2"]["theme"] == "Data | more"
              and piped[2]["M2"]["deps"] == ["M1"], (piped[2].get("M2"), piped[5]))
        # a row that starts like one and does not parse is a problem that names its line
        n2 = FIXTURE.split("\n").index("| D2 | Two | Open: which store | the user | M2 (DATA-01); R0's exit |") + 1
        for what, text in (("a decision row with a cell missing", FIXTURE.replace("| D2 | Two | Open: which store | the user |", "| D2 | Two | Open: which store |")),
                           ("a decision row with no closing pipe", FIXTURE.replace("R0's exit |", "R0's exit")),
                           ("a decision row with a pipe that is not escaped", FIXTURE.replace("| D2 | Two |", "| D2 | Two | or three | x | y |"))):
            got = parse_roadmap(text)
            told = [w for w in got[5] if f"line {n2}:" in w and "decision row" in w]
            check(f"{what} is told with its line" if "not escaped" not in what else f"{what} is read as the cells it makes (nothing can tell)",
                  bool(told) if "not escaped" not in what else got[4]["D2"]["what"] == "Two", got[5])
        n3 = FIXTURE.split("\n").index("| M3 | Ship | DATA-02 | Last. After M2 |") + 1
        got = parse_roadmap(FIXTURE.replace("| M3 | Ship | DATA-02 | Last. After M2 |", "| M3 | Ship | DATA-02 |"))
        check("a milestone row with a cell missing is told with its line", any(f"line {n3}:" in w and "milestone row" in w for w in got[5])
              and "M3" not in got[2], got[5])
        # the same id in two rows
        got = parse_roadmap(FIXTURE.replace("| D2 | Two |", "| D1 | Again | Open: no | the user | M2 |\n| D2 | Two |"))
        check("a decision id in two rows is told, and the first row stands",
              any("decision D1 already has a row" in w for w in got[5]) and got[4]["D1"]["state"] == "decided", got[5])
        got = parse_roadmap(FIXTURE.replace("| M3 | Ship |", "| M1 | Again | DATA-02 | Later |\n| M3 | Ship |"))
        check("a milestone id in two rows is told, and the first row stands",
              any("milestone M1 already has a row" in w for w in got[5]) and got[2]["M1"]["theme"] == "Start", got[5])
    else:
        print("NOTE the profile names its own roadmap shapes, so the fixture checks (written in the default shapes) were skipped")
    # who edits the road graph (flow_graph.may_edit): the roster's manager, a founder, and the roster's current G.M.
    roster = {"manager": "MGR-2", "gm": "GM-2"}
    for what, rec, want, *on in (("the roster's manager edits", {"id": "MGR-2", "role": "MANAGER"}, True),
                            ("a manager that is not the roster's does not", {"id": "MGR-1", "role": "MANAGER"}, False),
                            ("a founder edits", {"id": "FDR-1", "role": "FOUNDER"}, True),
                            ("the roster's current G.M. edits", {"id": "GM-2", "role": "GM"}, True),
                            ("an earlier G.M.'s badge does not", {"id": "GM-1", "role": "GM"}, False),
                            ("a crew badge does not", {"id": "EMP-01", "role": "BUILDER"}, False),
                            ("a crew badge with the G.M.'s id does not", {"id": "GM-2", "role": "BUILDER"}, False),
                            ("an off-clock G.M. does not", {"id": "GM-2", "role": "GM"}, False, False)):
        check(f"graph edits: {what}", flow_graph.may_edit(rec, roster, on=(on or [True])[0]) is want)
    check("graph edits: a G.M. with no clock fact (on=None) does not", flow_graph.may_edit({"id": "GM-2", "role": "GM"}, roster) is False)
    check("graph edits: no G.M. on the roster, no G.M. edits", flow_graph.may_edit({"id": "GM-1", "role": "GM"}, {"manager": "MGR-2"}) is False)
    with tempfile.TemporaryDirectory(prefix="foundry-flow-selftest-") as td:
        empty = Path(td) / "empty"
        empty.mkdir()
        # every input under the temp root, whatever the profile says: an absolute paths.office (or any other) in
        # the profile would otherwise point this "empty project" at the real one
        real_at, real_graph_at = flow.at, flow_graph.at

        def under(root, name):
            p = Path(str(P.get(f"paths.{name}")))
            return Path(root) / (name if p.is_absolute() else p)

        flow.at = flow_graph.at = under
        try:
            M = build_model(empty, dt.datetime.now().timestamp())
            F = flow_numbers(M)
            finds = findings(M, F)
            page = render(M, F, finds)
            json.dumps(brief(M, F, finds))
            check("an empty project builds a page", 'id="gdata"' in page and "</html>" in page)
            first = finds[0] if finds else {}
            check("an empty project's missing inputs are a finding", first.get("head", "").startswith("Input not read")
                  and all(w in first.get("text", "") for w in (ROADMAP, "state.json", "roster.json", "timeclock.jsonl", "series")), first)
            check("an empty project reads no graph and says so", M["graph"] is None and M["graph_ok"])
        except Exception as e:  # a traceback here is the failure this case is for
            check(f"an empty project builds without an error ({type(e).__name__}: {e})", False)
        finally:
            flow.at, flow_graph.at = real_at, real_graph_at
    return bad


def selftest():
    bad = logic_checks()
    for b in bad:
        print("FAIL", b)
    print(f"flow selftest (the tool's own checks, no project read): {len(bad)} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a console may default to a legacy code page
    sys.exit(selftest())
