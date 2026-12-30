#!/usr/bin/env python3
"""A part of board.py: the map as a page, drawn from what the other parts read.

build reads everything and writes the map (paths.map) and the page of older entries beside it; render is the page, and
each *_html or *_svg function one section of it. No network, no script on the page. board.py is the command.
"""
import datetime as dt
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

import foundry_profile as fp
import office
from board_state import (
    BOARD, chip, CREW, default_slots, esc, file_text, git_facts, GOAL, GYM_REL, has_resource, lane_key, local_dt,
    MAP_REL, NOT_PASSING, number, OFFICE, OLDER_SUFFIX, OUT, out_name, P, PAGE_ENTRIES, parse_or_none, PHASES_TITLE,
    PROJECT, read_state, reading_once, REQ_MET, REQ_STATUSES, RES, ROADMAP, ROADMAP_REL, ROOT, STATE_REL, STATUS,
    TIERS, TOP, TOP_ROLES, usage_points, VERDICT, verdict_chip, write_whole)
from board_facts import (
    attention, check_item, consistency, crew_intervals, failure_for, loop_open, loop_series, loop_values,
    loop_verdict, loops_of, open_decisions, pass_lanes, read_crew, read_lanes, read_resource, read_roadmap,
    recent_runs, stale_text, untriaged, usage_stop)


CSS = """
:root{
  --bg:#f7f7f5; --surface:#ffffff; --surface-2:#f0efeb; --text:#1d1d1b; --text-2:#55554f; --text-3:#85847d;
  --border:rgba(0,0,0,.12); --border-2:rgba(0,0,0,.22);
  --good:#0f6e56; --good-bg:#e1f5ee; --good-bd:#5dcaa5;
  --danger:#a32d2d; --danger-bg:#fcebeb; --danger-bd:#e39a9a;
  --warn:#854f0b; --warn-bg:#faeeda; --warn-bd:#e2bb7a;
  --accent:#185fa5; --accent-bg:#e6f1fb; --accent-bd:#8fbce8;
  --radius:8px;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --bg:#161615; --surface:#1f1f1d; --surface-2:#2a2a28; --text:#ecebe6; --text-2:#b9b8b1; --text-3:#8d8c86;
    --border:rgba(255,255,255,.12); --border-2:rgba(255,255,255,.24);
    --good:#9fe1cb; --good-bg:#08392f; --good-bd:#1d9e75;
    --danger:#f09595; --danger-bg:#4a1717; --danger-bd:#9b3b3b;
    --warn:#fac775; --warn-bg:#412402; --warn-bd:#8a5a16;
    --accent:#85b7eb; --accent-bg:#0c2c4f; --accent-bd:#2f6ca8;
  }
}
:root[data-theme="dark"]{
  --bg:#161615; --surface:#1f1f1d; --surface-2:#2a2a28; --text:#ecebe6; --text-2:#b9b8b1; --text-3:#8d8c86;
  --border:rgba(255,255,255,.12); --border-2:rgba(255,255,255,.24);
  --good:#9fe1cb; --good-bg:#08392f; --good-bd:#1d9e75;
  --danger:#f09595; --danger-bg:#4a1717; --danger-bd:#9b3b3b;
  --warn:#fac775; --warn-bg:#412402; --warn-bd:#8a5a16;
  --accent:#85b7eb; --accent-bg:#0c2c4f; --accent-bd:#2f6ca8;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1040px;margin:0 auto;padding:32px 16px 64px}
h1{font-size:28px;font-weight:600;margin:0 0 4px;letter-spacing:-.01em}
h2{font-size:20px;font-weight:600;margin:44px 0 6px}
h3{font-size:15px;font-weight:600;margin:0 0 4px}
p{margin:0 0 12px}
.lede{color:var(--text-2);margin:0 0 4px;max-width:72ch}
.meta{color:var(--text-3);font-size:13px}
.sub{color:var(--text-2);font-size:14px;margin:0 0 16px;max-width:76ch}
code{font:13px/1.5 ui-monospace,Consolas,"Cascadia Mono",monospace;background:var(--surface-2);padding:1px 5px;border-radius:5px}
pre{font:13px/1.5 ui-monospace,Consolas,"Cascadia Mono",monospace;background:var(--surface-2);padding:10px 12px;border-radius:var(--radius);overflow-x:auto;margin:6px 0 10px}
pre code{background:none;padding:0}
a{color:var(--accent)}
.chip{display:inline-block;font-size:12px;line-height:1.5;padding:1px 8px;border-radius:var(--radius);white-space:nowrap;vertical-align:1px;border:1px solid transparent}
.s-done{background:var(--good-bg);color:var(--good);border-color:var(--good-bd)}
.s-now{background:var(--accent);color:#fff;border-color:var(--accent)}
.s-next{background:var(--accent-bg);color:var(--accent);border-color:var(--accent-bd)}
.s-plan{background:var(--surface-2);color:var(--text-2);border-color:var(--border)}
.s-bad{background:var(--danger-bg);color:var(--danger);border-color:var(--danger-bd)}
.s-warn{background:var(--warn-bg);color:var(--warn);border-color:var(--warn-bd)}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));gap:12px;margin:20px 0 16px}
.stat{background:var(--surface-2);border-radius:var(--radius);padding:12px 14px}
.stat .k{font-size:13px;color:var(--text-2)} .stat .v{font-size:26px;font-weight:600;line-height:1.2} .stat .d{font-size:13px;color:var(--text-3)}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:14px 16px;min-width:0}
.card p{font-size:14px;color:var(--text-2);margin:0 0 6px}
.card ul,.card ol{margin:6px 0 0;padding-left:20px;font-size:14px;color:var(--text-2)}
.card li{margin:0 0 4px}
.band{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px}
.alert{border:1px solid var(--warn-bd);background:var(--warn-bg);color:var(--warn);border-radius:12px;padding:12px 16px;margin:16px 0}
.alert ul{margin:4px 0 0;padding-left:20px;font-size:14px}
.ok{border:1px solid var(--good-bd);background:var(--good-bg);color:var(--good);border-radius:12px;padding:10px 16px;margin:16px 0;font-size:14px}
.check{list-style:none;padding:0;margin:0}
.check li{display:grid;grid-template-columns:22px minmax(0,1fr);gap:8px;padding:7px 0;border-top:1px solid var(--border);font-size:14px;color:var(--text-2)}
.check li:first-child{border-top:0}
.check .box{display:inline-block;width:16px;height:16px;border:1.5px solid var(--border-2);border-radius:4px;margin-top:4px;font-size:11px;line-height:13px;text-align:center}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,150px),1fr));gap:10px}
.node{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:10px 12px;min-width:0;border-top-width:4px}
.node.s-done{border-top-color:var(--good-bd);background:var(--surface);color:var(--text)}
.node.s-now{border-top-color:var(--accent);background:var(--surface);color:var(--text)}
.node.s-next{border-top-color:var(--accent-bd);background:var(--surface);color:var(--text)}
.node.s-plan{border-top-color:var(--border-2);background:var(--surface);color:var(--text)}
.node.s-bad{border-top-color:var(--danger-bd);background:var(--surface);color:var(--text)}
.node.s-warn{border-top-color:var(--warn-bd);background:var(--surface);color:var(--text)}
.node .id{font-weight:600;font-size:15px}
.node .t{font-size:13px;color:var(--text-2);margin:2px 0 6px;line-height:1.35}
.node .f{font-size:12px;color:var(--text-3);margin-top:6px;line-height:1.4}
.tablewrap{overflow-x:auto;border:1px solid var(--border);border-radius:12px;background:var(--surface)}
table{border-collapse:collapse;width:100%;font-size:14px;min-width:640px}
th,td{text-align:left;padding:8px 12px;border-top:1px solid var(--border);vertical-align:top}
thead th{border-top:0;font-weight:600;background:var(--surface-2)}
td{color:var(--text-2)} td:first-child{color:var(--text);white-space:nowrap}
tr.up td{background:var(--accent-bg)}
.num{text-align:right;white-space:nowrap}
.log{border-top:1px solid var(--border);padding:14px 0;overflow-wrap:anywhere}
.log h3{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline}
.log .when{color:var(--text-3);font-weight:400;font-size:13px}
.log .cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:4px 20px}
.log ul{margin:4px 0 6px;padding-left:20px;font-size:14px;color:var(--text-2)}
.log .k{font-size:12px;color:var(--text-3);text-transform:uppercase;letter-spacing:.04em}
.log p{font-size:14px;color:var(--text-2);margin:4px 0 0}
.note{font-size:13px;color:var(--text-3);margin-top:10px}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:12px}
.cvwrap{overflow-x:auto}
.cv{display:block;width:100%;min-width:720px;height:auto}
.cv .gl{stroke:var(--border);stroke-width:1}
.cv .ax{fill:var(--text-3);font-size:13px}
.cv .lbl{fill:var(--text-2);font-size:14px;font-weight:600}
.cv .ln{fill:none;stroke:var(--accent);stroke-width:2;stroke-linejoin:round}
.cv .dot{fill:var(--accent);stroke:var(--surface);stroke-width:2}
.cv .hit{fill:transparent}
.cv g:hover .dot{stroke:var(--text)}
.seg{display:flex;gap:2px;height:26px;margin:8px 0}
.seg .sg{display:flex;align-items:center;justify-content:center;min-width:8px;font-size:12px;border:1px solid;overflow:hidden}
.seg .sg:first-child{border-radius:4px 0 0 4px} .seg .sg:last-child{border-radius:0 4px 4px 0}
.hist{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,230px),1fr));gap:4px 16px;margin-top:8px}
.hrow{display:flex;gap:8px;align-items:center;font-size:13px;min-width:0}
.hrow .hl{flex:0 0 44px;color:var(--text);font-weight:600}
.hsq{display:flex;gap:2px;flex-wrap:wrap}
.sq{display:inline-flex;width:16px;height:16px;align-items:center;justify-content:center;font-size:10px;border:1px solid;border-radius:4px}
.rota{position:relative;height:30px;margin:10px 0 2px;background:var(--surface-2);border-radius:6px}
.rs{position:absolute;top:0;bottom:0;display:flex;align-items:center;justify-content:center;font-size:12px;border:1px solid var(--border-2);border-radius:6px;overflow:hidden;color:var(--text-2);background:var(--surface);white-space:nowrap}
.rs.cur{background:var(--accent-bg);border-color:var(--accent);color:var(--accent);font-weight:600}
.rs.past{background:var(--surface-2);border-color:var(--border)}
.rs.next{border-style:dashed}
.rnow{position:absolute;top:-5px;bottom:-5px;width:2px;margin-left:-1px;background:var(--text);border-radius:1px}
.raxis{position:relative;height:18px;font-size:11px;color:var(--text-3);margin-bottom:6px}
.raxis span{position:absolute;transform:translateX(-50%)}
.raxis span:first-child{transform:none} .raxis span:last-child{transform:translateX(-100%)}
.badges{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:12px}
.badge{display:grid;grid-template-columns:88px minmax(0,1fr);gap:12px;background:var(--surface);border:1px solid var(--border);border-left-width:4px;border-radius:12px;padding:12px;min-width:0}
.badge.mgr{border-left-color:var(--accent)}
.badge h3{margin:0 0 4px;overflow-wrap:anywhere}
.badge p{font-size:14px;color:var(--text-2);margin:4px 0 0;overflow-wrap:anywhere}
.plate svg{display:block;width:88px;height:88px;border-radius:4px}
.bar{height:8px;background:var(--surface-2);border-radius:4px;overflow:hidden;margin:8px 0 2px}
.bar span{display:block;height:100%;background:var(--accent);border-radius:4px}
.card .notes{list-style:none;padding:0;margin:0}
.card .notes li{margin:0;padding:8px 0;border-top:1px solid var(--border);font-size:14px;color:var(--text-2)}
.card .notes li:first-child{border-top:0}
td ul.tl{margin:0;padding-left:18px} td ul.tl li{margin:0 0 4px}
.wide{margin-top:12px}
.toc{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:13px;margin:12px 0 0;padding:8px 0;border-top:1px solid var(--border);border-bottom:1px solid var(--border)}
.toc a{text-decoration:none} .toc a:hover{text-decoration:underline}
.attn{border-left:4px solid var(--accent);margin:0 0 16px}
.card .attnl{list-style:none;padding:0;margin:6px 0 0}
.card .attnl li{padding:5px 0;border-top:1px solid var(--border);overflow-wrap:anywhere}
.card .attnl li:first-child{border-top:0}
.attnl a{color:var(--text-2);text-decoration:none} .attnl a:hover{text-decoration:underline}
.card .vml{list-style:none;padding:0;margin:6px 0 0} .card .vml li{margin:0 0 10px;overflow-wrap:anywhere}
details.fold{margin-top:10px}
details.fold>summary{cursor:pointer;font-size:14px;color:var(--accent);padding:6px 0}
details.fold[open]>summary{margin-bottom:8px}
.cv.usg{min-width:0}
.cv .stopl{stroke:var(--danger-bd);stroke-width:1.5;stroke-dasharray:5 4}
@media (max-width:640px){ h1{font-size:24px} }
"""


def block_minutes(b):
    m = re.match(r"\s*(\d{1,2}):(\d{2})\s*[–-]\s*(\d{1,2}):(\d{2})", b.get("time", ""))
    if not m:
        return 60
    return (int(m[3]) * 60 + int(m[4]) - int(m[1]) * 60 - int(m[2])) % 1440 or 60


def shift_bar(blocks):
    """This shift's blocks as one bar, each segment as long as its planned time, filled by its status."""
    if not blocks:
        return '<p class="meta">No shift plan.</p>'
    segs, mins = [], Counter()
    for b in blocks:
        st = b.get("status", "pending")
        cls, glyph, label = STATUS.get(st, STATUS["pending"])
        m = block_minutes(b)
        mins[st] += m
        segs.append(f'<span class="sg {cls}" style="flex:{m}" title="{esc(b.get("time", ""))} · {esc(label)} · '
                    f'{esc(b.get("title", "")[:140])}"><span aria-hidden="true">{glyph}</span></span>')
    done = sum(1 for b in blocks if b.get("status") in ("done", "skipped"))
    total = sum(mins.values())
    legend = " ".join(f"{chip(st)} {m / 60:.1f} h" for st, m in mins.items())
    return (f'<div class="seg" role="img" aria-label="{done} of {len(blocks)} blocks done or skipped">{"".join(segs)}</div>'
            f'<p class="meta">{done} of {len(blocks)} blocks done or skipped · {(mins["done"] + mins["skipped"]) / 60:.1f} of {total / 60:.1f} planned hours</p>'
            f'<p class="meta">{legend}</p>')


def svg_passes(lanes, now):
    """Gym lanes with a first PASS, cumulative over time: one step line, a dot per lane carrying its tooltip."""
    pts = sorted((l["first_pass"], l["lane"], l) for l in lanes.values() if l["first_pass"])
    if not pts:
        return '<p class="meta">No lane has a PASS yet.</p>'
    W, H, L, R, T, B = 960, 240, 40, 84, 12, 28
    day0 = local_dt(pts[0][0]).replace(hour=0, minute=0, second=0, microsecond=0)
    days = max(1, (now.date() - day0.date()).days + 1)  # a run stamped tomorrow still gets an axis
    t0, t1 = day0.timestamp(), (day0 + dt.timedelta(days=days)).timestamp()
    ymax = max(5, -(-len(pts) // 5) * 5)

    def x(t):
        return L + (t - t0) / (t1 - t0) * (W - L - R)

    def y(v):
        return T + (1 - v / ymax) * (H - T - B)

    g = [f'<line class="gl" x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
         f'<text class="ax" x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{v}</text>' for v in range(0, ymax + 1, 5)]
    for i in range(0, days + 1, max(1, -(-days // 8))):
        t = day0 + dt.timedelta(days=i)
        g.append(f'<text class="ax" x="{x(t.timestamp()):.1f}" y="{H - 8}" text-anchor="middle">{t:%m-%d}</text>')
    path, dots = [f"M{x(t0):.1f},{y(0):.1f}"], []
    for i, (ts, name, l) in enumerate(pts, 1):
        path.append(f"H{x(ts):.1f}V{y(i):.1f}")
        tip = f"{name} first PASS {local_dt(ts):%Y-%m-%d %H:%M}" + (f" · {l['checkpoint']}" if l["checkpoint"] else "")
        dots.append(f'<g><title>{esc(tip)}</title><circle class="hit" cx="{x(ts):.1f}" cy="{y(i):.1f}" r="9"/>'
                    f'<circle class="dot" cx="{x(ts):.1f}" cy="{y(i):.1f}" r="4"/></g>')
    nx = x(now.timestamp())
    path.append(f"H{nx:.1f}")
    return (f'<div class="cvwrap"><svg class="cv" viewBox="0 0 {W} {H}" role="img" '
            f'aria-label="{len(pts)} lanes have passed, the first on {local_dt(pts[0][0]):%Y-%m-%d}">'
            + "".join(g) + f'<path class="ln" d="{"".join(path)}"/>' + "".join(dots)
            + f'<text class="lbl" x="{nx + 6:.1f}" y="{y(len(pts)) + 4:.1f}">{len(pts)} lanes</text></svg></div>')


def lane_history(lanes):
    """The last twelve verdicts of every lane, oldest first, each a square with its glyph and a tooltip."""
    rows = []
    for l in lanes.values():
        sq = []
        for v, run_id, n, ts in l["history"]:
            cls, glyph = VERDICT.get(v, ("s-warn", "?"))
            when = f" · {local_dt(ts):%Y-%m-%d %H:%M}" if ts else ""
            sq.append(f'<span class="sq {cls}" title="{esc(l["lane"])} {esc(v)}{f" n={esc(n)}" if n is not None else ""} · '
                      f'{esc(run_id or "")}{when}"><span aria-hidden="true">{glyph}</span></span>')
        rows.append(f'<div class="hrow"><span class="hl">{esc(l["lane"])}</span>'
                    f'<span class="hsq">{"".join(sq) or "<span class=meta>no run</span>"}</span></div>')
    key = " ".join(f'<span class="sq {VERDICT[v][0]}" aria-hidden="true">{VERDICT[v][1]}</span> {v.lower()}'
                   for v in ("PASS", "MARGINAL", "FAIL", "VOID"))
    return f'<div class="hist">{"".join(rows)}</div><p class="meta" style="margin-top:8px">{key}</p>'


def rota_today(state, crew, now):
    """Today's 24 hours as the rota's slots: which shift each ran, its manager, crew-hours, and a now marker."""
    rota = state.get("rota") or {}
    slots = sorted(rota.get("slots") or default_slots(), key=lambda s: s["start"])
    days = {e.get("date"): e for e in rota.get("days", []) if isinstance(e, dict)}
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    day1 = day0 + dt.timedelta(days=1)

    def at(s):
        h, m = map(int, s["start"].split(":"))
        return day0 + dt.timedelta(hours=h, minutes=m)

    # before the first start, the last slot of yesterday is still running
    segs = [(day0, at(slots[0]), slots[-1]["id"], (day0 - dt.timedelta(days=1)).date())]
    segs += [(at(s), at(slots[i + 1]) if i + 1 < len(slots) else day1, s["id"], day0.date()) for i, s in enumerate(slots)]
    ivals = crew_intervals(crew, now)
    bar, items = [], []
    for s, e, sid, date in segs:
        if e <= s:
            continue
        entry = (days.get(date.isoformat()) or {}).get(sid) or {}
        hours = sum(max(0.0, min(e.timestamp(), b) - max(s.timestamp(), a)) for _, a, b in ivals) / 3600
        state_ = "cur" if s <= now < e else "past" if e <= now else "next"
        span = f"{s:%H:%M}–{'24:00' if e == day1 else f'{e:%H:%M}'}"
        what = entry.get("shift") or "no shift on the rota"
        rr = next((x.get("rr") for x in slots if x["id"] == sid), None)
        left, width = (s - day0).total_seconds() / 864, (e - s).total_seconds() / 864
        bar.append(f'<div class="rs {state_}" style="left:calc({left:.3f}% + 1px);width:calc({width:.3f}% - 2px)" '
                   f'title="{esc(sid)} {span} · {esc(what)}"><span>{esc(sid)}</span></div>')
        since = f" (from {date:%m-%d})" if date != day0.date() else ""
        items.append(f'<li><strong>{esc(sid)}</strong> {span}{since}{" · <strong>now</strong>" if state_ == "cur" else ""} · '
                     f'{esc(what)} · manager {esc(entry.get("manager") or "—")} · crew {hours:.1f} h'
                     + (f' · research and review {esc(rr)}' if rr else "")
                     + (f' · <span class="meta">{esc(entry["note"])}</span>' if entry.get("note") else "") + "</li>")
    nowp = (now - day0).total_seconds() / 864
    axis = "".join(f'<span style="left:{h / 24 * 100:.3f}%">{h:02d}</span>' for h in (0, 6, 12, 18, 24))
    return (f'<div class="rota" role="img" aria-label="today\'s rota; now {now:%H:%M}">{"".join(bar)}'
            f'<div class="rnow" style="left:{nowp:.3f}%" title="now {now:%H:%M}"></div></div>'
            f'<div class="raxis">{axis}</div><ul>{"".join(items)}</ul>')


def crew_chip(status):
    cls, glyph, label = CREW.get(status, ("s-plan", "?", status.lower()))
    return f'<span class="chip {cls}"><span aria-hidden="true">{glyph}</span> {esc(label)}</span>'


def hhmm_rel(ts, now):
    d = local_dt(ts)
    when = f"{d:%H:%M}" if d.date() == now.date() else f"{d:%m-%d %H:%M}"
    m = round((ts - now.timestamp()) / 60)
    rel = f"in {m} min" if 0 <= m < 90 else f"in {m / 60:.1f} h" if m >= 90 else f"{-m} min late" if m > -90 else f"{-m / 60:.1f} h late"
    return f"{when} ({rel})"


def crew_html(state, crew, now):
    """A badge tile per agent on the clock (the manager first), then who clocked out in this slot."""
    if not crew["badges"]:
        return (f'<div class="card"><p>No badge has been issued yet. The manager (<code>/{esc(P.skill("manager"))}</code>) appoints '
                f'itself and hires the crew with <code>{esc(OFFICE)}</code>; each employee clocks in with its badge line.</p>'
                f'<p class="meta">Crew office: {esc(crew["dir"] or P.rel("office"))}</p></div>')
    slot, s0, _ = crew["slot"]
    live = sorted((b for b in crew["badges"] if b["on"] or b["status"] == "HIRED"),
                  key=lambda b: (b["role"] not in TOP_ROLES, b["id"]))
    tiles = []
    for b in live:
        facts_ = []
        if b["in_at"] and b["on"]:
            facts_.append(f"in {local_dt(b['in_at']):%H:%M}")
        if b["heard"]:
            facts_.append(f"heard {local_dt(b['heard']):%H:%M}")
        if b.get("session"):
            facts_.append(f"session {b['session']}")
        if b.get("kind") == "WORKFLOW":
            facts_ += [office.workflow_text(b), f"runs in {office.host_words(b)}"]
        for k, label in (("lane", "lane"), ("vmdir", "seat")):
            if b.get(k):
                facts_.append(f"{label} {b[k]}")
        finish = (f"finish ~{hhmm_rel(b['eta'], now)}" if b["eta"] else
                  f"issued {local_dt(b['issued']):%H:%M}, not clocked in")
        bar = (f'<div class="bar" role="img" aria-label="{b["pct"]}% done"><span style="width:{b["pct"]}%"></span></div>'
               f'<p class="meta">{b["pct"]}% · {esc(finish)}</p>') if b["role"] not in TOP_ROLES else \
              f'<p class="meta">{esc(b.get("shift", ""))} · {esc(b.get("slot", ""))} slot</p>'
        tiles.append(
            f'<div class="badge{" mgr" if b["role"] in TOP_ROLES else ""}"><div class="plate">{b["svg"]}</div><div>'
            f'<h3>{esc(b["id"])} · {esc(b["name"])}</h3>'
            f'<div>{crew_chip(b["status"])} <span class="meta">{esc(b["role"].lower())} · {esc(b["kind"].lower())}</span></div>'
            f'<p>{esc(b.get("job", ""))}</p>{bar}'
            f'<p class="meta">{esc(" · ".join(facts_))}</p>'
            + (f'<p class="meta">“{esc(b["note"])}”</p>' if b["note"] else "") + "</div></div>")
    gone = [b for b in crew["badges"] if b["status"] == "OUT" and (b["out_at"] or 0) >= s0]
    rows = "".join(f"<tr><td>{esc(b['id'])}</td><td>{esc(b['name'])}</td><td>{esc(b['role'].lower())}</td>"
                   f"<td>{esc(b['result'] or '')}</td><td>{local_dt(b['out_at']):%H:%M}</td><td class=\"num\">{b['hours']:.1f}</td>"
                   f"<td>{esc(b['note'])}</td></tr>" for b in gone)
    out_tbl = ('<h3 style="margin-top:16px">Clocked out this slot</h3><div class="tablewrap"><table><thead><tr><th>Badge</th>'
               '<th>Name</th><th>Role</th><th>Result</th><th>Out</th><th class="num">Hours</th><th>Note</th></tr></thead>'
               f'<tbody>{rows}</tbody></table></div>') if gone else ""
    return (f'<div class="badges">{"".join(tiles) or "<div class=card><p>Nobody is on the clock.</p></div>"}</div>{out_tbl}'
            f'<p class="note">Crew office {esc(crew["dir"])}; {slot} slot. A badge is its QR plate; the line it holds is the punch card.</p>')


def fold(items, keep, more):
    """The first `keep` items as they are, the rest inside a closed <details> whose summary is `more` (with the count)."""
    if len(items) <= keep:
        return "".join(items), ""
    return "".join(items[:keep]), (f'<details class="fold"><summary>{esc(more.format(n=len(items) - keep))}</summary>'
                                   f'{"".join(items[keep:])}</details>')


def attention_html(items):
    if not items:
        return '<div class="ok">✓ Nothing is waiting on the manager or the user.</div>'
    rows = "".join(f'<li><span class="chip {cls}">{esc(group)}</span> <a href="#{anchor}">{esc(text)}</a></li>'
                   for cls, group, text, anchor in items)
    return f'<div class="card attn"><h3>Needs attention ({len(items)})</h3><ul class="attnl">{rows}</ul></div>'


def resource_html(res, now):
    """One line per seat of the shared resource: free, or who holds it, for how long of its limit; then the waiters."""
    if not res["seats"]:
        return '<p class="meta">No resource queue in the crew office.</p>'
    rows = []
    for rec in res["seats"]:
        h = rec["hold"]
        if not h:
            rows.append(f'<li><strong>{esc(rec["seat"])}</strong> <span class="chip s-done">free</span>'
                        + (f'<br><span class="meta">last: {esc(rec["last"][:200])}</span>' if rec["last"] else "") + "</li>")
            continue
        age = max(0, now.timestamp() - h["since"])
        pct = min(100, round(age / h["max"] * 100))
        rows.append(f'<li><strong>{esc(rec["seat"])}</strong> '
                    f'<span class="chip {"s-bad" if h["overdue"] else "s-now"}">{"overdue" if h["overdue"] else "held"}</span> '
                    f'{esc(h["id"])}{" · every seat" if h["all"] else ""} · since {local_dt(h["since"]):%H:%M} · '
                    f'{int(age) // 60} of {h["max"] // 60} min'
                    f'<div class="bar" role="img" aria-label="{pct}% of the hold used"><span style="width:{pct}%"></span></div>'
                    f'<span class="meta">{esc(h["job"][:220])}</span></li>')
    q = "".join(f'<li>{esc(e.get("id", "?"))} · prio {esc(e.get("prio", "?"))} · {esc(str(e.get("job", ""))[:160])}</li>'
                for e in res["queue"])
    return (f'<ul class="vml">{"".join(rows)}</ul>'
            f'<p class="meta">{len(res["queue"])} waiting in the queue</p>' + (f"<ul>{q}</ul>" if q else ""))


def decisions_html(state):
    """The decisions register as a table: the open ones (they wait on the user) first, the rest folded."""
    decs = [d for d in state.get("decisions") or [] if isinstance(d, dict)]
    head = ('<thead><tr><th>Id</th><th>Status</th><th>Asked</th><th>Question</th><th>Options</th><th>Needed before</th>'
            '<th>Answer</th><th>Brief</th></tr></thead>')

    def row(d):
        opts = "".join(f"<li>{esc(o)}</li>" for o in d.get("options") or [])
        rec = f'<br><span class="meta">Recommended: {esc(d["recommend"])}</span>' if d.get("recommend") else ""
        answer = esc(d.get("answer") or "")
        if d.get("answered"):
            answer += f'<br><span class="meta">{esc(d["answered"])}</span>'
        if d.get("status") == "withdrawn":
            answer = (f'<span class="meta">withdrawn{" " + esc(d["withdrawn"]) if d.get("withdrawn") else ""}'
                      f'{": " + esc(d["note"]) if d.get("note") else ""}</span>')
            if d.get("taken_back"):  # the user took the answer back: both stand here, so neither is lost
                answer = f'<s>{esc(d.get("answer") or "")}</s><br>taken back: {esc(d["taken_back"])}<br>' + answer
        brief_ = f'<a href="{page_rel(ROOT / d["brief"])}">brief</a>' if d.get("brief") else "—"
        # who filed it, whose question it is when that is someone else, and the session it was relayed from: with an
        # answer, that is where the user typed the words, so it stands beside them
        whose = f" for {d['asked_by']}" if d.get("asked_by") and d["asked_by"] != d.get("by") else ""
        relayed = f'<br><span class="meta">relayed from {esc(d["relayed_from"])}</span>' if d.get("relayed_from") else ""
        if d.get("status") == "answered":
            answer, relayed = answer + relayed, ""
        return (f"<tr><td>{esc(d.get('id'))}</td><td>{chip(d.get('status', 'open'))}</td>"
                f"<td style=\"white-space:nowrap\">{esc(str(d.get('asked', ''))[:16].replace('T', ' '))}<br>"
                f"<span class=\"meta\">{esc(d.get('by', ''))}{esc(whose)}</span>{relayed}</td><td>{esc(d.get('question', ''))}</td>"
                f"<td>{f'<ul class=tl>{opts}</ul>' if opts else '—'}{rec}</td><td>{esc(d.get('needed_before') or '—')}</td>"
                f"<td>{answer or '—'}</td><td>{brief_}</td></tr>")

    open_rows = "".join(row(d) for d in decs if d.get("status", "open") == "open")
    closed = [row(d) for d in decs if d.get("status", "open") != "open"]
    more = (f'<details class="fold"><summary>{len(closed)} answered or withdrawn</summary><div class="tablewrap"><table>'
            f'{head}<tbody>{"".join(closed)}</tbody></table></div></details>') if closed else ""
    return (f'<div class="tablewrap"><table>\n{head}\n<tbody>'
            + (open_rows or '<tr><td colspan="8">Nothing waits on the user.</td></tr>') + f'</tbody>\n</table></div>\n{more}')


def page_rel(p):
    """A file's link as the map writes it: relative to the map's own folder (whole when it cannot be)."""
    if not p:
        return ""
    try:
        return esc(Path(os.path.relpath(p, OUT.parent)).as_posix())
    except ValueError:
        return esc(Path(p).as_posix())


def runs_html(state, lanes, now):
    """The lanes graded in the last 24 hours as a table: a sweep, or a day's counted runs, at a glance."""
    recent = recent_runs(lanes, now)
    if not recent:
        return '<p class="meta">No lane was graded in the last 24 hours.</p>'
    counts = Counter(l["verdict"] for l in recent)
    rows = []
    for l in recent:
        f = failure_for(state, l) if l["verdict"] in NOT_PASSING else None
        change = (f'<span class="chip s-bad">was {esc(l["prev"])}</span>' if l["prev"] == "PASS" and l["verdict"] != "PASS"
                  else f'<span class="chip s-done">was {esc(l["prev"])}</span>' if l["verdict"] == "PASS" and l["prev"] not in (None, "PASS")
                  else '<span class="meta">same</span>' if l["prev"] else '<span class="meta">first run</span>')
        filed = (f'{esc(f["id"])} {chip(f.get("status", "open"))}' if f else
                 '<span class="chip s-bad">not filed</span>' if l["verdict"] in NOT_PASSING else "—")
        rows.append(f'<tr><td>{esc(l["lane"])}</td><td>{verdict_chip(l["verdict"])}</td>'
                    f'<td class="num">{esc(l["n"]) if l["n"] is not None else "—"}</td><td>{change}</td>'
                    f'<td>{l["when"]:%H:%M}<br><span class="meta">{esc(l["run_id"] or "")}</span></td><td>{filed}</td></tr>')
    head = " · ".join(f"{c} {v}" for v, c in counts.most_common())
    return (f'<p>{len(recent)} lane{"s" if len(recent) != 1 else ""} graded since {recent[0]["when"]:%m-%d %H:%M}: {esc(head)}</p>'
            '<div class="tablewrap"><table><thead><tr><th>Lane</th><th>Latest</th><th class="num">n</th><th>Against the run before</th>'
            f'<th>Graded</th><th>Failure entry</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def usage_svg(usage, now):
    """The week's usage points as a line against the stop line; the points are typed in by the manager's rounds."""
    pts = [(t, v) for t, v, _ in usage_points(usage)[0]]
    if not pts:
        return ('<p class="meta">No usage point recorded. The manager records one each round: '
                f'<code>{esc(BOARD)} usage 12</code></p>')
    W, H, L, R, T, B = 460, 150, 34, 12, 8, 22
    reset = parse_or_none(usage.get("reset"))
    # the chart ends at the reset, or now and the last point once a reset has passed without a new --reset
    t1 = max(reset.timestamp() if reset else 0, now.timestamp(), pts[-1][0])
    t0 = t1 - 7 * 86400
    pts = [p for p in pts if p[0] >= t0] or pts[-1:]  # one week before the chart's end; the latest point always shows
    t0 = min(t0, pts[0][0])
    stop = usage_stop(usage)

    def x(t):
        return L + (t - t0) / max(1.0, t1 - t0) * (W - L - R)

    def y(v):
        return T + (1 - min(100.0, v) / 100) * (H - T - B)

    g = [f'<line class="gl" x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}"/>'
         f'<text class="ax" x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{v}</text>' for v in (0, 50, 100)]
    if stop is not None:
        g.append(f'<line class="stopl" x1="{L}" x2="{W - R}" y1="{y(stop):.1f}" y2="{y(stop):.1f}"><title>stop at {stop}%</title></line>')
    path = "M" + " L".join(f"{x(t):.1f},{y(v):.1f}" for t, v in pts)
    lt, lv = pts[-1]
    return (f'<div class="cvwrap"><svg class="cv usg" viewBox="0 0 {W} {H}" role="img" aria-label="weekly usage {lv:g}% at '
            f'{local_dt(lt):%m-%d %H:%M}">' + "".join(g) + f'<path class="ln" d="{path}"/>'
            f'<circle class="dot" cx="{x(lt):.1f}" cy="{y(lv):.1f}" r="4"/>'
            f'<text class="ax" x="{L}" y="{H - 6}">{local_dt(t0):%m-%d}</text>'
            f'<text class="ax" x="{W - R}" y="{H - 6}" text-anchor="end">{local_dt(t1):%m-%d %H:%M}</text></svg></div>'
            f'<p class="meta">{lv:g}% at {local_dt(lt):%m-%d %H:%M}'
            + (f' · stop at {stop:g}%' if stop is not None else "")
            + ((f' · resets {local_dt(reset.timestamp()):%a %m-%d %H:%M}' if reset.timestamp() > now.timestamp() else
                f' · the reset {local_dt(reset.timestamp()):%a %m-%d %H:%M} has passed; record the next one with --reset')
               if reset else "")
            + "</p>")


GM_FILES = ("pulse.jsonl", "actions.jsonl", "inbox.jsonl")  # what gm.py writes under <office>/gm


def read_gm(d=None):
    """The G.M.'s pulses, waiting questions and last five corrective actions, from the crew office's gm folder (gm.py
    writes it; this only reads). None when the folder is missing or its three files are absent or empty: the map is
    then drawn as before. A file or a line that cannot be read is skipped with a plain note, never raised."""
    d = Path(d) if d is not None else office.office_dir()
    try:
        there = [x for x in GM_FILES if (d / "gm" / x).is_file() and (d / "gm" / x).stat().st_size]
    except OSError:
        there = []
    if not there:
        return None
    notes = []

    def rows(name):  # office.jsonl: the one reader of the G.M.'s files
        try:
            out, skipped = office.jsonl(d / "gm" / name) if name in there else ([], 0)
        except (OSError, ValueError) as e:  # a decoding error is a ValueError
            notes.append(f"{name} could not be read ({type(e).__name__}), so it is left out.")
            return []
        if skipped:
            notes.append(f"{skipped} line(s) of {name} could not be read and were skipped.")
        return out
    waiting = office.inbox_waiting(office.inbox_fold(rows("inbox.jsonl")))
    acts = [r for r in rows("actions.jsonl") if r.get("kind") != "research"][-5:][::-1]
    return {"pulses": rows("pulse.jsonl"), "open": waiting[0], "escalated": waiting[1], "actions": acts, "notes": notes}


def pulse_html(gm, named=()):
    """The G.M.'s pulse section from read_gm's facts, or "" with none; a question `named` (filed as a decision) is left out."""
    if not gm:
        return ""
    gm = dict(gm, **{k: [q for q in gm[k] if q["id"] not in named] for k in ("open", "escalated")})
    n, ps = number, gm["pulses"]  # a field of the wrong kind reads as "?", never raises
    fmt = lambda v: "?" if v is None else f"{v:g}"
    last, prev = (ps[-1] if ps else {}), (ps[-2] if len(ps) > 1 else {})
    gs = [p for p in ps if n(p.get("met")) is not None] or ps[-1:]  # the goal from the last pulses that carry one
    gl, gp = (gs[-1] if gs else {}), (gs[-2] if len(gs) > 1 else {})
    met, of, pm = n(gl.get("met")), n(gl.get("of")), n(gp.get("met"))
    if not ps:
        goal = '<p class="meta">No pulse recorded yet (gm.py pulse).</p>'
    else:
        goal = (f'<p>{fmt(met)} of {fmt(of)} lines met at {esc(str(gl.get("at", "?"))[:16].replace("T", " "))}'
                + (f'; {met - pm:+g} since the pulse before ({fmt(pm)} of {fmt(n(gp.get("of")))})' if None not in (met, pm) else "")
                + f'. {esc(fmt(n(last.get("todo"))))} thing(s) to correct.</p>')
        pts = [(i, n(p.get("met"))) for i, p in enumerate(gs[-20:]) if n(p.get("met")) is not None]
        if pts:
            W, H, L, R, T, B = 460, 120, 34, 12, 8, 22
            top = max([v for _, v in pts] + [n(p.get("of")) or 0 for p in gs[-20:]] + [1])
            x = lambda i: L + i / max(1, len(gs[-20:]) - 1) * (W - L - R)
            y = lambda v: T + (1 - min(v, top) / top) * (H - T - B)
            grid = "".join(f'<line class="gl" x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}"/><text class="ax" '
                           f'x="{L - 6}" y="{y(v) + 4:.1f}" text-anchor="end">{v:g}</text>' for v in (0, top))
            goal += (f'<div class="cvwrap"><svg class="cv usg" viewBox="0 0 {W} {H}" role="img" aria-label="lines of the goal met '
                     f'at the last {len(pts)} pulses, from {pts[0][1]:g} to {pts[-1][1]:g}">{grid}<path class="ln" d="M'
                     + " L".join(f"{x(i):.1f},{y(v):.1f}" for i, v in pts) + f'"/><circle class="dot" cx="{x(pts[-1][0]):.1f}" '
                     f'cy="{y(pts[-1][1]):.1f}" r="4"/></svg></div>')
    sz, was = (last.get("lines") if isinstance(last.get("lines"), dict) else {}), (prev.get("lines") if isinstance(prev.get("lines"), dict) else {})
    size = "".join(f'<tr><td>{esc(a)}</td><td class="num">{fmt(n(v))}</td><td class="num">'
                   f'{f"{n(v) - n(was.get(a)):+g}" if None not in (n(v), n(was.get(a))) else "—"}</td></tr>' for a, v in sz.items())
    qs = "".join(f'<li><strong>{esc(q["id"])}</strong> <span class="chip {cls}">{word}</span> from {esc(q.get("from") or "?")}: '
                 f'{esc(q.get("question", ""))}' + (f' <span class="meta">(holds {esc(q["holds"])})</span>' if q.get("holds") else "") + "</li>"
                 for cls, word, key in (("s-next", "at the G.M.'s desk", "open"), ("s-warn", "waits on the user", "escalated"))
                 for q in gm[key])
    acts = "".join(f'<li><span class="meta">{esc(str(r.get("at", "")).replace("T", " ")[:16])} · {esc(r.get("by", ""))} · '
                   f'{esc(r.get("kind", ""))}{" · " + esc(r["badge"]) if r.get("badge") else ""}</span><br>{esc(r.get("what", ""))}<br><span class="meta">why: {esc(r.get("why", ""))}'
                   + (f' · serves {esc(r["serves"])}' if r.get("serves") else "") + "</span></li>" for r in gm["actions"])
    skipped = "".join(f"<li>{esc(x)}</li>" for x in gm["notes"])
    return (f'<h2 id="pulse">The G.M.\'s pulse</h2>\n<p class="sub">The general manager\'s last pulse, its open questions and its '
            f'last five corrective actions, read at build time from the G.M.\'s folder in the crew office ({esc(P.rel("office"))}/gm). '
            'gm.py writes that folder; this map only reads it.</p>\n'
            + (f'<div class="alert"><strong>Left out of the pulse:</strong><ul>{skipped}</ul></div>\n' if skipped else "")
            + f'<div class="two">\n  <div class="card"><h3>Lines of the goal met</h3>{goal}</div>\n'
            f'  <div class="card"><h3>Size at the last pulse</h3>' + (
                f'<div class="tablewrap"><table><thead><tr><th>Area</th><th class="num">Lines</th><th class="num">Since the pulse '
                f'before</th></tr></thead><tbody>{size}</tbody></table></div>' if size else '<p class="meta">No size in the last pulse.</p>')
            + f'</div>\n</div>\n<div class="two" style="margin-top:12px">\n  <div class="card"><h3>Open questions '
            f'({len(gm["open"]) + len(gm["escalated"])})</h3>' + (f'<ul class="notes">{qs}</ul>' if qs else '<p>None waiting.</p>')
            + '</div>\n  <div class="card"><h3>Last corrective actions</h3>'
            + (f'<ul class="notes">{acts}</ul>' if acts else '<p>None logged.</p>') + "</div>\n</div>\n\n")


def log_entry_html(e):
    """One block log entry as the pages draw it."""
    def ul(items):
        return "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in items) + "</ul>" if items else "<p>—</p>"
    when = esc(e.get("date", "")) + (f" {esc(e['time'])}" if e.get("time") else "") + \
        (f" · {esc(e['slot'])} slot" if e.get("slot") else "") + (f" · {esc(e['by'])}" if e.get("by") else "")
    return (
        f'<div class="log"><h3>{esc(e.get("title",""))} <span class="when">{when}</span></h3>'
        f'<div class="cols"><div><div class="k">Done</div>{ul(e.get("done"))}</div>'
        f'<div><div class="k">Not done</div>{ul(e.get("not_done"))}</div>'
        f'<div><div class="k">Verdicts</div>{ul(e.get("verdicts"))}<div class="k">Commits</div>'
        f'<p>{esc(", ".join(e.get("commits", [])) or "—")}</p>'
        + (f'<div class="k">Crew</div>{ul(e["crew"])}' if e.get("crew") else "") + '</div></div>'
        f'<p><span class="k">Next</span> {esc(e.get("next",""))}</p></div>')


def note_html(n):
    return f'<li><span class="meta">{esc(n.get("at", ""))} · {esc(n.get("by", ""))}</span><br>{esc(n.get("text", ""))}</li>'


FAIL_HEAD = ('<thead><tr><th>Id</th><th>Status</th><th>When</th><th>Lane / run</th><th>What</th><th>Plan</th>'
             '<th>Owner</th></tr></thead>')


def fail_row(f):
    return (
        f"<tr><td>{esc(f.get('id'))}</td><td>{chip(f.get('status', 'open'))}</td><td style=\"white-space:nowrap\">{esc(f.get('at', ''))}</td>"
        f"<td>{esc(f.get('lane') or '—')}{(' ' + verdict_chip(f['verdict'])) if f.get('verdict') else ''}"
        f"{('<br><span class=meta>' + esc(f['run_id']) + '</span>') if f.get('run_id') else ''}</td>"
        f"<td>{esc(f.get('what', ''))}</td><td>{esc(f.get('plan', ''))}</td><td>{esc(f.get('owner', ''))}</td></tr>")


def page_split(state):
    """What the map shows and what it leaves to the page beside it: {"log": (the latest PAGE_ENTRIES, the older),
    "notes": ..., "failures": the closed ones ...}. The log and the notes are kept newest first; failures are
    filed at the end of their list, and the latest is the one closed last (`closed`, else the day it was filed), so an
    old one fixed today is on the map. The state itself is never trimmed."""
    def day(f):
        m = re.match(r"\d{4}-\d\d-\d\d", f.get("closed") or f.get("at") or "")
        return m[0] if m else ""
    closed = sorted([f for f in state.get("failures", []) if f.get("status", "open") not in ("open", "planned")][::-1],
                    key=day, reverse=True)
    return {k: (xs[:PAGE_ENTRIES], xs[PAGE_ENTRIES:]) for k, xs in
            (("log", state.get("log", [])), ("notes", state.get("notes", [])), ("failures", closed))}


def older_file():
    """The page beside the map (progress-map-older.html) that holds the entries the map leaves out."""
    return OUT.with_name(OUT.stem + OLDER_SUFFIX)


def drawn_name():
    """The map's path as a writing command prints it, with the page of older entries when there is one: both are
    committed."""
    return out_name() + (f" and {older_file().name} beside it" if older_file().exists() else "")


def older_link(n, what, anchor):
    """The map's line to the entries it leaves out, or ""."""
    return (f'<p class="meta">{n} more {what} on <a href="{esc(older_file().name)}#{anchor}">the older entries\' page</a>.</p>'
            if n else "")


def older_page(state):
    """The page of the log entries, notes and closed failures past the map's latest PAGE_ENTRIES, or "" when the map
    shows them all. It carries no build time, so it changes only when an entry moves onto it."""
    log, notes, fails = (page_split(state)[k][1] for k in ("log", "notes", "failures"))
    if not (log or notes or fails):
        return ""
    none = "<p>None.</p>"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(PROJECT)} progress map: older entries</title>
<style>{CSS}</style>
</head>
<body>
<main>
<h1>{esc(PROJECT)}: older entries</h1>
<p class="lede">What the <a href="{esc(OUT.name)}">progress map</a> leaves out: it shows the latest {PAGE_ENTRIES} log entries, notes and closed failures. Newest first.</p>
<h2 id="log">Block log ({len(log)})</h2>
{chr(10).join(map(log_entry_html, log)) or none}
<h2 id="notes">Notes ({len(notes)})</h2>
<ul class="notes">
{chr(10).join(map(note_html, notes)) or "<li>None.</li>"}
</ul>
<h2 id="failures">Closed failures ({len(fails)})</h2>
<div class="tablewrap"><table>{FAIL_HEAD}<tbody>
{chr(10).join(map(fail_row, fails)) or '<tr><td colspan="7">None.</td></tr>'}
</tbody></table></div>
</main>
</body>
</html>
"""


def render(state, lanes, facts, warns, now, crew):
    S = state
    res = read_resource(crew, now)
    attn = attention(S, lanes, crew, res, now)
    usage = S.get("usage") or {}
    u_stop = usage_stop(usage)
    u_last = (usage_points(usage)[0] or [(0, 0, None)])[-1][2]  # the last point that parses
    milestones, phases = S.get("milestones") or [], S.get("phases") or []
    m_done = sum(1 for m in milestones if m.get("status") == "done")
    p_done = sum(1 for p in phases if p.get("status") == "done")
    ran = [l for l in lanes.values() if l["verdict"]]
    l_pass = sum(1 for l in ran if l["verdict"] == "PASS")
    nxt = next((m for m in milestones if m.get("status") in ("in-progress", "next")), None)
    shift = S.get("shift", {})
    blocks = shift.get("blocks", [])
    up = next((i for i, b in enumerate(blocks) if (b.get("status") or "pending") in ("pending", "in-progress", "partial")), None)
    reqs, stages = read_roadmap()
    by_p = {p: Counter(s for q, s in reqs.values() if q == p) for p in TIERS}
    p0_met = sum(by_p[TOP][s] for s in REQ_MET)
    stale, unnamed = pass_lanes(lanes)
    p0_stale = sum(1 for r in stale if r["p"] == TOP)
    slots_n = len((S.get("rota") or {}).get("slots") or default_slots())
    span = (lambda xs: f"{esc(xs[0].get('id'))} to {esc(xs[-1].get('id'))}" if len(xs) > 1 else
            esc(xs[0].get("id")) if xs else "none yet")
    roadmap_link = f'<a href="{page_rel(ROADMAP)}">{esc(ROADMAP_REL)}</a>'
    phases_stat = (f'<div class="stat"><div class="k">{esc(PHASES_TITLE)}</div><div class="v">{p_done} / {len(phases)}</div>'
                   f'<div class="d">{span(phases)}</div></div>') if phases else ""
    resource_card = (f'<div class="card" id="resource"><h3>{esc(RES)}: seats</h3><p>Who holds each seat of the shared '
                     f'resource, from the crew office\'s queue files at build time.</p>{resource_html(res, now)}</div>'
                     ) if has_resource() else ""
    stale_html = ""
    if stale or unnamed:
        stale_html = ('<div class="card" style="margin-bottom:12px"><h3>PASS rows to recheck '
                      f'<span class="chip s-warn"><span aria-hidden="true">!</span> not lane-backed now</span></h3><p>A PASS in {esc(ROADMAP_REL)} counts as met as typed; these rows name a lane '
                      'whose newest counted run is not PASS, or name no lane at all.</p><ul>'
                      + "".join(f"<li>{esc(stale_text(r))} ({esc(r['p'])})</li>" for r in stale)
                      + "".join(f"<li>{esc(r['id'])} ({esc(r['p'])}) is marked PASS with no lane named</li>" for r in unnamed)
                      + "</ul></div>")

    def fact_line(lane_name):
        l = lanes.get(lane_name)
        if not l or not l["verdict"]:
            bits = []
            if l and l["contract"]:
                bits.append("contract draft" if l["draft"] else "contract")
            if l and l["prereg"]:
                bits.append("prereg")
            return f"{esc(lane_name)} · " + (", ".join(bits) if bits else "no lane yet")
        n = f" n={esc(l['n'])}" if l["n"] is not None else ""
        when = f" · {l['when']:%Y-%m-%d}" if l["when"] else ""
        return f"{esc(lane_name)} {esc(l['verdict'])}{n}{when}"

    def nodes(items, with_ms=False):
        out = []
        for it in items:
            cls = STATUS.get(it["status"], STATUS["planned"])[0]
            sub = f"<div class=\"t\">{esc(it['title'])}</div>"
            ms = f" · {esc(it['milestone'])}" if with_ms and it.get("milestone") else ""
            facts_ = fact_line(it["lane"]) if it.get("lane") else "no lane yet"
            note = f"<div class=\"f\">{esc(it['note'])}</div>" if it.get("note") else ""
            out.append(f'<div class="node {cls}"><div class="id">{esc(it["id"])}{ms} {chip(it["status"])}</div>{sub}'
                       f'<div class="f">{facts_}</div>{note}</div>')
        return "\n".join(out)

    rel = page_rel

    def files_of(l, *kinds):
        """The links to a lane's files of these kinds, in this order, or a dash."""
        return " · ".join(f'<a href="{rel(l[k])}">{k}{" (draft)" if k == "contract" and l["draft"] else ""}</a>'
                          for k in kinds if l and l[k]) or "—"

    lane_rows = []
    for l in lanes.values():
        counts = ", ".join(f"{v} {c}" for v, c in sorted(l["counts"].items(), key=lambda kv: -kv[1])) or "—"
        when = f"{l['when']:%Y-%m-%d %H:%M}" if l["when"] else "—"
        n = esc(l["n"]) if l["n"] is not None else "—"
        lane_rows.append(f"<tr><td>{esc(l['lane'])}</td><td>{esc(l['checkpoint'])}</td><td>{verdict_chip(l['verdict'])}</td>"
                         f"<td class=\"num\">{n}</td><td>{when}<br><span class=\"meta\">{esc(l['run_id'] or '')}</span></td>"
                         f"<td class=\"num\">{l['runs']}</td><td>{esc(counts)}</td><td>{files_of(l, 'grade', 'chart', 'prereg', 'contract')}</td></tr>")

    def block_table(blocks_, up_):
        rows = []
        for i, b in enumerate(blocks_):
            st = b.get("status", "pending")
            row_cls = ' class="up"' if i == up_ else ""
            label = chip(st) + (' <span class="chip s-next"><span aria-hidden="true">→</span> up next</span>' if i == up_ and st == "pending" else "")
            rows.append(f"<tr{row_cls}><td>{esc(b.get('time',''))}</td><td>{esc(b.get('title',''))}</td>"
                        f"<td>{esc(b.get('done_when',''))}</td><td>{label}</td></tr>")
        return ('<div class="tablewrap"><table>\n<thead><tr><th>Time</th><th>Block</th><th>Done when</th><th>Status</th></tr></thead>\n'
                f'<tbody>{"".join(rows)}</tbody>\n</table></div>')

    queue = S.get("queue", [])
    queue_html = []
    for i, q in enumerate(queue, 2):
        before = "".join(f"<li>{esc(x)}</li>" for x in q.get("before_start", []))
        qb = "".join(f"<li><strong>{esc(b['what'])}</strong>" +
                     (f"<br><span class=\"meta\">Owner: {esc(b['owner'])}</span>" if b.get("owner") else "") + "</li>"
                     for b in q.get("blockers", []))
        queue_html.append(f'<div class="card" style="margin-bottom:12px"><h3>Shift {i} · {esc(q.get("title", ""))}</h3>'
                          f'<p class="meta">{esc(q.get("when", ""))} · id {esc(q.get("id", ""))}</p>'
                          f'<h3>Before the first block</h3><ul>{before or "<li>—</li>"}</ul>'
                          f'<div style="margin:10px 0">{block_table(q.get("blocks", []), None)}</div>'
                          f'<h3>Blockers of this shift</h3><ul>{qb or "<li>None recorded.</li>"}</ul></div>')

    warn_html = ("<div class=\"alert\"><strong>Before trusting this map:</strong><ul>" +
                 "".join(f"<li>{esc(w)}</li>" for w in warns) + "</ul></div>") if warns else \
        "<div class=\"ok\">✓ The state agrees with the gym series and the git tree at build time.</div>"

    split = page_split(S)
    log_html = [log_entry_html(e) for e in split["log"][0]]

    cp_rows = "".join(
        f"<tr><td>{esc(cp.get('lane'))}</td><td>{esc(cp.get('milestone'))}</td><td>{esc(cp.get('shift', ''))}</td>"
        f"<td>{esc(cp.get('builder', ''))}</td><td>{esc(cp.get('grader', '')) or '<span class=meta>none yet</span>'}</td>"
        f"<td>{verdict_chip(lanes[cp['lane']]['verdict'] if cp.get('lane') in lanes else None)}</td>"
        f"<td>{files_of(lanes.get(cp.get('lane', '')), 'contract', 'prereg', 'grade')}</td><td>{esc(cp.get('note', ''))}</td></tr>"
        for cp in S.get("checkpoints", []))
    order = {"open": 0, "planned": 1, "fixed": 2, "dropped": 3}

    fails_sorted = sorted(S.get("failures", []), key=lambda f: (order.get(f.get("status", "open"), 9), f.get("id", "")))
    fail_rows = "".join(fail_row(f) for f in fails_sorted if f.get("status", "open") in ("open", "planned"))
    shown_ids = {id(f) for f in split["failures"][0]}
    closed = [fail_row(f) for f in fails_sorted if id(f) in shown_ids]
    fails_older = len(split["failures"][1])
    fail_closed = (f'<details class="fold"><summary>{len(closed) + fails_older} fixed or dropped</summary><div class="tablewrap"><table>'
                   f'{FAIL_HEAD}<tbody>{"".join(closed)}</tbody></table></div>'
                   f'{older_link(fails_older, "closed failure(s)", "failures")}</details>') if closed else ""
    new_reports = "".join(
        f"<li><strong>R{r['seq']}</strong> by {esc(r['id'])} at {local_dt(r['at']):%m-%d %H:%M}: {esc(r.get('what', ''))}"
        + (f" · {esc(r['lane'])}" if r.get("lane") else "") + (f" {verdict_chip(r['verdict'])}" if r.get("verdict") else "")
        + (f"<br><span class=\"meta\">Proposed plan: {esc(r['plan'])}</span>" if r.get("plan") else "") + "</li>"
        for r in untriaged(S, crew))
    open_fails = sum(1 for f in S.get("failures", []) if f.get("status", "open") in ("open", "planned"))
    note_items = [note_html(n) for n in split["notes"][0]]
    notes = "".join(note_items[:6])
    notes_more = ((f'<details class="fold"><summary>{len(note_items) - 6} older notes</summary><ul class="notes">'
                   f'{"".join(note_items[6:])}</ul></details>') if len(note_items) > 6 else ""
                  ) + older_link(len(split["notes"][1]), "note(s)", "notes")
    log_top, log_more = fold(log_html, 3, "{n} older block log entries")
    log_more += older_link(len(split["log"][1]), "log entries", "log")

    def bullets(xs):
        return f'<ul class="tl">{"".join(f"<li>{esc(x)}</li>" for x in xs)}</ul>' if xs else "—"

    def rr_row(r):
        report = f'<a href="{rel(ROOT / r["report"])}">report</a>' if r.get("report") else "—"
        commit = f'<br><span class="meta">{esc(r["commit"])}</span>' if r.get("commit") else ""
        return (f"<tr><td>{esc(r.get('id'))}</td><td style=\"white-space:nowrap\">{esc(r.get('date', ''))}<br>"
                f"<span class=\"meta\">{esc(r.get('slot', ''))}</span></td><td>{chip(r.get('kind', 'review'))}</td>"
                f"<td>{esc(r.get('by', ''))}</td><td>{esc(r.get('topic', ''))}</td><td>{bullets(r.get('findings', []))}</td>"
                f"<td>{bullets(r.get('actions', []))}</td><td>{report}{commit}</td></tr>")

    # state.research_review is kept oldest first or newest first by different managers: show the highest id first
    rr_sorted = sorted(S.get("research_review", []), key=lambda r: lane_key(str(r.get("id", ""))), reverse=True)
    rr_head = ('<thead><tr><th>Id</th><th>When</th><th>Kind</th><th>By</th><th>Topic</th><th>Findings</th>'
               '<th>What it changed</th><th>Report</th></tr></thead>')
    rr_rows = "".join(rr_row(r) for r in rr_sorted[:8])
    rr_more = (f'<details class="fold"><summary>{len(rr_sorted) - 8} older entries</summary><div class="tablewrap"><table>'
               f'{rr_head}<tbody>{"".join(rr_row(r) for r in rr_sorted[8:])}</tbody></table></div></details>') if len(rr_sorted) > 8 else ""
    pulse_sec = pulse_html(read_gm(), office.inbox_named(S))  # "" with no G.M. folder: the map as before
    nav = " ".join(f'<a href="#{a}">{t}</a>' for a, t in (
        *((("pulse", "G.M.'s pulse"),) if pulse_sec else ()), ("status", "Status"), ("runs", "Runs"), ("crew", "Crew"), ("notes", "Notes"), ("decisions", "Decisions"),
        ("research", "Research and review"),
        ("checkpoints", "Checkpoints"), *((("rounds", "Rounds"),) if any(map(loop_open, loops_of(S))) else ()),
        ("failures", "Failures"), ("shift", "This shift"), ("queue", "Next shifts"),
        ("blockers", "Blockers"), ("release", esc(f"Road to {GOAL}")), ("milestones", "Milestones"), ("lanes", "Lanes"),
        ("log", "Log")))
    on_clock = [b for b in crew["badges"] if b["on"] and b["role"] not in TOP_ROLES]
    mgr_on = next((b for b in crew["badges"] if b["on"] and b["role"] == "MANAGER"), None)

    blockers = "".join(
        f"<li><strong>{esc(b['what'])}</strong>" +
        (f"<br><span class=\"meta\">Owner: {esc(b['owner'])}</span>" if b.get("owner") else "") +
        (f"<br><span class=\"meta\">Waits on: {esc(b['needs'])}</span>" if b.get("needs") else "") +
        (f"<br><span class=\"meta\">Fallback: {esc(b['fallback'])}</span>" if b.get("fallback") else "") +
        (f"<br><span class=\"meta\">Shift: {esc(b['shift'])}</span>" if b.get("shift") else "") + "</li>"
        for b in S.get("blockers", []))

    side = "".join(
        f'<div class="card"><h3>{esc(t["id"])} · {esc(t["title"])} {chip(t["status"])}</h3>'
        f'<p>{esc(t.get("note",""))}</p><p class="meta">{" · ".join(fact_line(x) for x in t.get("lanes", []))}</p></div>'
        for t in S.get("side_tracks", []))

    def stage_counts(st):
        rest = [f"{st['counts'][s]} {s.lower()}" for s in (*REQ_STATUSES, "missing") if s not in REQ_MET and st["counts"][s]]
        return f"{st['met']} of {len(st['ids'])} met" + "".join(f" · {x}" for x in rest)

    stage_nodes = "\n".join(
        f'<div class="node {STATUS[st["status"]][0]}"><div class="id">{esc(st["id"])} {chip(st["status"])}</div>'
        f'<div class="t">{esc(st["title"])}</div><div class="f">{esc(stage_counts(st))}</div>'
        f'<div class="f">{esc(st["theme"])}</div></div>'
        for st in stages)
    req_rows = "".join(
        f"<tr><td>{esc(p)}</td>" + "".join(f'<td class="num">{by_p[p][s]}</td>' for s in REQ_STATUSES)
        + f'<td class="num">{sum(by_p[p].values())}</td></tr>'
        for p in TIERS)

    checklist_html = "".join(
        f'<li><span class="box" aria-hidden="true">{"✓" if ticked else ""}</span><span>{esc(line)}'
        + (f' <span class="meta">ticked {esc(ticked[:16].replace("T", " "))}</span>' if ticked else "") + "</span></li>"
        for line, ticked in map(check_item, S.get("checklist", [])))
    dirty = f"dirty, {len(facts['dirty'])} tracked files changed" if facts["dirty"] else "clean"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(PROJECT)} progress map</title>
<meta name="description" content="Where {esc(PROJECT)} is: milestones with their gym verdicts, the road to {esc(GOAL)}, the current block, the current shift's plan, the shifts queued after it, blockers, decisions and the block log.">
<style>{CSS}</style>
</head>
<body>
<main>
<h1>{esc(PROJECT)} progress map</h1>
<p class="lede">{esc(S["now"]["headline"])}</p>
<p class="meta">State updated {esc(S["updated"])} · built {now:%Y-%m-%d %H:%M} from {esc(facts["branch"])} {esc(facts["head"])} ({dirty}) · last commit {esc(facts["last_date"])} “{esc(facts["last_subject"])}”</p>

<nav class="toc" aria-label="Sections">{nav}</nav>

{warn_html}
{attention_html(attn)}

<div class="stats">
  <div class="stat"><div class="k">Weekly usage</div><div class="v">{f'{u_last["weekly"]:g}%' if u_last else "—"}</div><div class="d">{(f"stop at {u_stop:g}% · ") if u_stop is not None else ""}{("recorded " + esc(str(u_last.get("at", ""))[5:16].replace("T", " "))) if u_last else "no point recorded"}</div></div>
  <div class="stat"><div class="k">Milestones PASS</div><div class="v">{m_done} / {len(milestones)}</div><div class="d">{span(milestones)}{", gym-gated" if milestones else ""}</div></div>
  {phases_stat}
  <div class="stat"><div class="k">Lanes PASS on their latest run</div><div class="v">{l_pass} / {len(ran)}</div><div class="d">{len(lanes) - len(ran)} lane{"s" if len(lanes) - len(ran) != 1 else ""} with no run yet</div></div>
  <div class="stat"><div class="k">Next milestone</div><div class="v">{esc(nxt.get("id")) if nxt else "—"}</div><div class="d">{esc(nxt.get("title", "")) if nxt else ""}{(" · " + esc(nxt["lane"])) if nxt and nxt.get("lane") else ""}</div></div>
  <div class="stat"><div class="k">Crew on the clock</div><div class="v">{len(on_clock)} / {esc(shift.get("crew_max", "—"))}</div><div class="d">{esc(crew["slot"][0])} slot · manager {esc(mgr_on["id"]) if mgr_on else "none"}</div></div>
  <div class="stat"><div class="k">Open failures</div><div class="v">{open_fails}</div><div class="d">{len(untriaged(S, crew))} reported, not triaged</div></div>
  <div class="stat"><div class="k">Decisions open</div><div class="v">{len(open_decisions(S))}</div><div class="d">they wait on the user · <a href="#decisions">Decisions</a></div></div>
  <div class="stat"><div class="k">{esc(GOAL)} {esc(TOP)}s met</div><div class="v">{p0_met} / {sum(by_p[TOP].values())}</div><div class="d">{by_p[TOP]["Part"]} part-way{f" · {p0_stale} on a lane not passing now" if p0_stale else ""} · <a href="#release">Road to {esc(GOAL)}</a></div></div>
</div>

<div class="band">
  <div class="card"><h3>Where we are</h3><p>{esc(S["now"]["position"])}</p><p class="meta">Tree: {esc(S["now"]["tree"])}</p></div>
  <div class="card"><h3>Next block</h3><p>{esc(blocks[up].get("time", "")) + " · " + esc(blocks[up].get("title", "")) if up is not None else (f"No pending block; promote the next queued shift ({esc(BOARD)} promote)." if queue else "No pending block; write the next shift plan.")}</p>{f'<p class="meta">Done when: {esc(blocks[up].get("done_when", ""))}</p>' if up is not None else ""}<p class="meta">Plan file: {esc(S["now"].get("plan_file", ""))}</p></div>
</div>

{pulse_sec}<h2 id="status">Status</h2>
<p class="sub">Drawn at build time from the shift plan, the rota, the crew office and the gym's series ({esc(GYM_REL)}/series). Hover a mark for its facts.</p>
<div class="two">
  <div class="card"><h3>This shift's blocks</h3><p>{esc(shift.get("id", ""))}{(" · " + esc(shift["milestone"])) if shift.get("milestone") else ""} · crew_max {esc(shift.get("crew_max", "—"))} · heavy work {"pre-approved" if shift.get("heavy_ok") else "asks first"}{" · workflows allowed" if shift.get("workflow_ok") else ""}</p>{shift_bar(blocks)}</div>
  <div class="card"><h3>Today's rota</h3><p>{slots_n} slot{"s" if slots_n != 1 else ""} a day; each names the shift it runs and its manager.</p>{rota_today(S, crew, now)}</div>
</div>
<div class="two" style="margin-top:12px">
  {resource_card}
  <div class="card" id="usage"><h3>Weekly usage</h3><p>Recorded by the manager's rounds; the line is the stop the user set.</p>{usage_svg(usage, now)}</div>
</div>
<div class="card wide" id="runs"><h3>Runs in the last 24 hours</h3>{runs_html(S, lanes, now)}</div>
<div class="card wide"><h3>Gym lanes passed, cumulative</h3><p>Each step is a lane's first PASS.</p>{svg_passes(lanes, now)}</div>
<div class="card wide"><h3>Lane run history</h3><p>The last twelve graded runs per lane, oldest first.</p>{lane_history(lanes) if lanes else '<p class="meta">No lane yet.</p>'}</div>

<h2 id="crew">Crew on the clock</h2>
<p class="sub">One manager; every other agent is an employee with a badge. Each tile is read from the time clock: the job, the last progress post, the approximate finish. STALE means silent for {esc(P.get("limits.stale_min", 45))} min, OVERDUE {esc(P.get("limits.overdue_min", 15))} min past the finish.</p>
{crew_html(S, crew, now)}

<h2 id="notes">Notes</h2>
<div class="card"><ul class="notes">{notes or "<li>None.</li>"}</ul>{notes_more}</div>

<h2 id="decisions">Decisions</h2>
<p class="sub">Questions only the user answers. The founder or the manager files one with its options and a recommendation (<code>board.py decide ask</code>); the answer is recorded in the user's own words (<code>board.py decide answer</code>). Open ones wait on the user and are listed under Needs attention. Newest first.</p>
{decisions_html(S)}

<h2 id="research">Research and review</h2>
<p class="sub">Every rota slot has a research-and-review window (Today's rota shows it). New hires work it: a reviewer reads the last slot's commits, a researcher answers the coming blocks' open questions. Each writes a report under {esc(P.rel("reviews"))} or {esc(P.rel("research"))}; the manager files it here with what it changed (a failure entry, a block, a note). Newest first.</p>
<div class="tablewrap"><table>
{rr_head}
<tbody>{rr_rows or '<tr><td colspan="8">Nothing filed yet.</td></tr>'}</tbody>
</table></div>
{rr_more}

<h2 id="checkpoints">Gym checkpoints</h2>
<p class="sub">Set by the manager. A milestone is done only when its lane says PASS; the grader is its own session, never the builder, and writes the prereg before any data.</p>
<div class="tablewrap"><table>
<thead><tr><th>Lane</th><th>Milestone</th><th>Shift</th><th>Builder</th><th>Grader</th><th>Latest</th><th>Files</th><th>Note</th></tr></thead>
<tbody>{cp_rows or '<tr><td colspan="8">No checkpoint set.</td></tr>'}</tbody>
</table></div>

{rounds_html(S)}<h2 id="failures">Failures and action plans</h2>
<p class="sub">Open and planned first. The crew reports with <code>office.py fail</code>; the manager files each report here with a plan and an owner.</p>
<div class="tablewrap"><table>
{FAIL_HEAD}
<tbody>{fail_rows or '<tr><td colspan="7">None open or planned.</td></tr>'}</tbody>
</table></div>
{fail_closed}
{f'<div class="card" style="margin-top:12px"><h3>Reported by the crew, not yet triaged</h3><ul>{new_reports}</ul></div>' if new_reports else ""}

<h2 id="shift-start">Before a shift</h2>
<p class="sub">Read this map, then walk the list. Nothing heavy starts before the user has answered what the list asks of them.</p>
<div class="card"><ol class="check">
{checklist_html or "<li><span></span><span>No checklist yet (board.py checklist add).</span></li>"}
</ol></div>

<h2 id="shift">This shift: {esc(shift.get("title", ""))}</h2>
<p class="sub">{esc(shift.get("when", ""))}. Mark a block done, partial or skipped at its end, add a log entry, rebuild this map, commit.</p>
<div class="card" style="margin-bottom:12px"><h3>Before the first block</h3><ul>{"".join(f"<li>{esc(x)}</li>" for x in shift.get("before_start", [])) or "<li>—</li>"}</ul></div>
{block_table(blocks, up)}

<h2 id="queue">Next shifts</h2>
<p class="sub">In order, each planned block by block. When every block of This shift is done or skipped, <code>{esc(BOARD)} promote</code> moves the first one up and its blockers into Blockers; the standing blockers stay.</p>
{"".join(queue_html) or '<div class="card"><p>Nothing queued; write the next shift plan into queue.</p></div>'}

<h2 id="blockers">Blockers and open questions</h2>
<div class="card"><ul>{blockers or "<li>None recorded.</li>"}</ul></div>

<h2 id="release">Road to {esc(GOAL)}</h2>
<p class="sub">The end goal: {esc(PROJECT)} {esc(GOAL)} is every {esc(TOP)} requirement of {roadmap_link} met. Read from the roadmap's tables at build time. A requirement is met when a gym lane passed it, or, for a decision, when its record exists. The release stages say what must be true; the milestones below are the work.</p>
{stale_html}<div class="grid">{stage_nodes or f'<div class="card"><p>{esc(ROADMAP_REL)} has no release stages the map can read{"" if ROADMAP.is_file() else " (no roadmap yet: the founder writes it)"}.</p></div>'}</div>
<div class="tablewrap" style="margin-top:12px"><table>
<thead><tr><th>Priority</th>{"".join(f'<th class="num">{s}</th>' for s in REQ_STATUSES)}<th class="num">Total</th></tr></thead>
<tbody>{req_rows}</tbody>
</table></div>

<h2 id="milestones">Milestone track</h2>
<p class="sub">Each milestone is done only when its lane says PASS; the verdict under each card comes from the gym's series, not from this file.</p>
<div class="grid">{nodes(milestones) or '<div class="card"><p>No milestone yet (state.milestones).</p></div>'}</div>
{f'<h2 id="phases">{esc(PHASES_TITLE)}</h2><div class="grid">{nodes(phases, with_ms=True)}</div>' if phases else ""}

<h2 id="side">Side tracks</h2>
<div class="band">{side or '<div class="card"><p>None.</p></div>'}</div>

<h2 id="lanes">Gym lanes</h2>
<p class="sub">Read from {esc(GYM_REL)}/series/*.json at build time. Runs counts every graded run, VOIDs included.</p>
<div class="tablewrap"><table>
<thead><tr><th>Lane</th><th>Checkpoint</th><th>Latest</th><th class="num">n</th><th>Last run</th><th class="num">Runs</th><th>History</th><th>Files</th></tr></thead>
<tbody>{"".join(lane_rows) or '<tr><td colspan="8">No lane yet.</td></tr>'}</tbody>
</table></div>

<h2 id="log">Block log</h2>
<p class="sub">Newest first. One entry per block; what was done, what was not, which verdicts were earned, and what comes next.</p>
{log_top or '<div class="card"><p>No block logged yet.</p></div>'}
{log_more}

<h2 id="rules">Standing rules</h2>
<div class="card"><ul>{"".join(f"<li>{esc(r)}</li>" for r in S.get("rules", [])) or "<li>None recorded (state.rules).</li>"}</ul></div>

<h2 id="keeping">How this map is kept</h2>
<div class="two">
  <div class="card"><h3>End of a block</h3>
    <ol>
      <li>Set the block's status (<code>board.py block 3 done</code>), add the log entry (<code>board.py log add</code>: done, not done, verdicts, commits, next), update Now (<code>board.py now --position "..." --tree auto</code>) and any milestone that changed (<code>board.py milestone set</code>). Each command writes <code>{esc(STATE_REL)}</code> and rebuilds this map.</li>
      <li>Rebuild and read the warnings box:</li>
    </ol>
    <pre><code>{esc(BOARD)} check</code></pre>
    <ol start="3">
      <li>Commit <code>{esc(STATE_REL)}</code> and <code>{esc(MAP_REL)}</code> with the block's last commit{f", and <code>{esc(older_file().name)}</code> beside the map" if any(older for _, older in split.values()) else ""}.</li>
      <li>When the last block is done or skipped: <code>board.py promote</code> moves the first queued shift into <code>shift</code> and its blockers into <code>blockers</code> (the standing ones stay); then set its <code>when</code> (<code>board.py shift set</code>), update Now, commit. A new shift plan is added to the queue (<code>board.py queue add</code>), never written over <code>shift</code>.</li>
    </ol>
  </div>
  <div class="card"><h3>Start of a shift</h3>
    <ol>
      <li>Run the check; it rebuilds the map and prints Now, the next block, the queue and every warning:</li>
    </ol>
    <pre><code>{esc(BOARD)} check</code></pre>
    <ol start="2">
      <li>Open <code>{esc(MAP_REL)}</code> (or <code>board.py open</code>) and walk the checklist above; the Next shifts section is the order of what follows.</li>
      <li>A warning means the map and the tree disagree: fix the state first, then start.</li>
    </ol>
  </div>
  <div class="card"><h3>The crew</h3>
    <ol>
      <li>One manager per slot: you type <code>/{esc(P.skill("manager"))}</code>; it appoints itself (<code>office.py appoint</code>, refused while another manager is fresh), clocks in, runs the check and reads the rota.</li>
      <li>It hires up to the shift's <code>crew_max</code> (<code>office.py hire</code>): sessions for real jobs, subagents for quick ones; each brief carries the badge line, and each employee loads <code>{esc(P.skill("employee"))}</code> and clocks in with it.</li>
      <li>Employees post progress, report failures and clock out; the manager files the reports under Failures, keeps the checkpoints, ends the slot with <code>office.py end-shift</code> and the log entry's <code>crew</code>.</li>
    </ol>
    <pre><code>{esc(OFFICE)} roster</code></pre>
  </div>
</div>
<p class="note">Lane facts come from the gym's series, the crew from the time clock in the crew office ({esc(P.rel("office"))}), and the road to {esc(GOAL)} from the tables of {esc(ROADMAP_REL)}; milestone statuses, the shift plan, the queue, the rota, checkpoints, failures, notes, decisions, research and review, and the log are kept in the state, by the manager only. The builder never edits the gym.</p>
</main>
</body>
</html>
"""


class MapNotDrawn(Exception):
    """The map's file could not be put in place; `result` is what build would have returned."""

    def __init__(self, why, result):
        super().__init__(f"{type(why).__name__}: {why}")
        self.result = result


def write_older(text):
    """Puts the older entries' page in place when what it says has changed. One from before is kept up to date, and
    says so when the map shows everything again."""
    f = older_file()
    if not text and not f.exists():
        return
    text = text or (f"<!doctype html>\n<meta charset=\"utf-8\">\n<title>{esc(PROJECT)}: older entries</title>\n"
                    f"<p>None: the <a href=\"{esc(OUT.name)}\">progress map</a> shows every entry.</p>\n")
    if file_text(f)[0] != text:
        write_whole(f, text)


def write_map(text, waits=(0.2, 0.4, 0.8), older=""):
    """Puts the map in place, trying again after each wait: another process may hold the file open for a moment. The
    page of older entries goes first, so the map never links one that is not there."""
    # half of a surrogate pair in a hand-typed text is no reason to have no map
    text, older = (x.encode("utf-8", "replace").decode("utf-8") for x in (text, older))
    for wait in (*waits, None):
        try:
            OUT.parent.mkdir(parents=True, exist_ok=True)
            write_older(older)
            return write_whole(OUT, text)
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


def build(write=True):
    """Reads everything and (unless write is False) writes the map; MapNotDrawn when its file cannot be put in place.
    A project with no state yet is drawn from a starter state held in memory; nothing but the map is written."""
    with reading_once():
        state, _ = read_state()
        lanes = read_lanes(state)
        facts = git_facts()
        now = dt.datetime.now().astimezone()
        crew = read_crew(state, now)
        warns = consistency(state, lanes, facts, now, crew)
        if write:
            page = render(state, lanes, facts, warns, now, crew)
            try:
                write_map(page, older=older_page(state))
            except OSError as e:
                raise MapNotDrawn(e, (state, lanes, facts, warns, now, crew)) from e
    return state, lanes, facts, warns, now, crew


def rounds_html(state):
    """The open loops of rounds as a small section of the map, "" when there is none."""
    rows = "".join(
        f"<tr><td>{esc(x.get('id'))}</td><td>{esc(x.get('lane'))}</td>"
        f"<td><span class=\"chip {'s-now' if word == 'GO ON' else 's-bad'}\">{esc(word)}</span></td><td>{esc(why)}</td>"
        f"<td>{len(loop_series(x))} of {esc(x.get('cap'))}</td><td>{esc(loop_values(x, 12))}</td><td>{esc(x.get('failure') or '—')}</td></tr>"
        for x in loops_of(state) if loop_open(x) for word, why in [loop_verdict(x)])
    return (f"""<h2 id="rounds">Rounds</h2>
<p class="sub">Loops of fix or review rounds still open. The cap is stated before round one; a loop at STOP goes on only on the user's words (<code>board.py rounds cap</code>).</p>
<div class="tablewrap"><table>
<thead><tr><th>Id</th><th>Lane or check</th><th>Stands at</th><th>Why</th><th>Rounds</th><th>Values</th><th>Failure</th></tr></thead>
<tbody>{rows}</tbody>
</table></div>

""" if rows else "")


if __name__ == "__main__":  # a part of board.py, not a command: it says so, and what it is
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not fp.handle_version("board_render.py", sys.argv[1:], __doc__):
        print("board_render.py is a part of board.py and has no commands of its own; see `board.py --help`", file=sys.stderr)
        sys.exit(2)
