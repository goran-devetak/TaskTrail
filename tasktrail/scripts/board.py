#!/usr/bin/env python3
"""/tasktrail:board: a local HTML progress page.

Writes .tasktrail/board.html (kept out of git by .tasktrail/.gitignore):
an overall progress ring with a few stats, a banner (and a short confetti
burst) when a milestone was just finished, the current task with its
"Done when" and plan, the milestone trail, recent wins and the decisions.
Self-contained: no network, no external files. Every value from TASKS.md
is HTML-escaped; the script only draws confetti on a canvas.
"""
from __future__ import annotations

import datetime
import html
import os
from typing import List, Optional, Tuple

import progress
import settings
import tasks_file as tf
import worklog

BOARD_NAME = "board.html"

CSS = """
.viz-root {
  color-scheme: light;
  --page: #f6f7f9; --surface: #ffffff; --ink: #16181d; --ink-2: #5f6673; --hairline: #e4e7ec;
  --accent: #4f6bed; --accent-2: #8b5cf6; --track: #e3e8fb; --good: #12a150; --good-soft: #e3f6ea;
  --warn: #b7791f; --warn-soft: #fdf3e1; --shadow: 0 1px 2px rgba(16,24,40,.05), 0 4px 16px rgba(16,24,40,.06);
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0d0f13; --surface: #171a21; --ink: #eceef2; --ink-2: #9aa1ad; --hairline: #2a2f3a;
    --accent: #7c93ff; --accent-2: #a78bfa; --track: #252c45; --good: #3ccf7a; --good-soft: #15301f;
    --warn: #e5a93b; --warn-soft: #33270f; --shadow: 0 1px 2px rgba(0,0,0,.4);
  }
}
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root {
  min-height: 100vh; background: var(--page); color: var(--ink);
  font: 15px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; padding: 40px 20px 56px;
}
main { max-width: 880px; margin: 0 auto; display: grid; gap: 20px; }
header h1 { font-size: 30px; line-height: 1.2; margin: 0 0 6px; font-weight: 700; letter-spacing: -.01em; }
header p { margin: 0; color: var(--ink-2); max-width: 70ch; }
.meta { font-size: 12.5px; color: var(--ink-2); margin-top: 8px; }
.card { background: var(--surface); border: 1px solid var(--hairline); border-radius: 16px; padding: 22px 24px; box-shadow: var(--shadow); }
.card h2 { font-size: 13px; font-weight: 650; margin: 0 0 16px; color: var(--ink-2); text-transform: uppercase; letter-spacing: .06em; }
.muted { color: var(--ink-2); }

.hero { display: grid; grid-template-columns: auto 1fr; gap: 28px; align-items: center; }
.ring { position: relative; width: 148px; height: 148px; }
.ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
.ring circle { fill: none; stroke-width: 12; }
.ring .track { stroke: var(--track); }
.ring .fill { stroke: url(#grad); stroke-linecap: round; stroke-dasharray: 326.73; animation: ring 1.4s cubic-bezier(.2,.8,.2,1) both; }
@keyframes ring { from { stroke-dashoffset: 326.73; } }
.ring .center { position: absolute; inset: 0; display: grid; place-content: center; text-align: center; }
.ring .pct { font-size: 34px; font-weight: 700; line-height: 1; font-variant-numeric: tabular-nums; }
.ring .of { font-size: 12px; color: var(--ink-2); margin-top: 4px; }
.stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
.stat { border-radius: 12px; background: var(--page); padding: 12px 14px; }
.stat .value { font-size: 26px; font-weight: 700; line-height: 1.2; font-variant-numeric: tabular-nums; }
.stat .label { font-size: 13px; color: var(--ink-2); }
.hero .line { margin: 14px 0 0; font-size: 14px; color: var(--ink-2); }

.banner { display: flex; gap: 14px; align-items: center; border-radius: 16px; padding: 16px 20px;
  background: linear-gradient(120deg, var(--good-soft), var(--surface)); border: 1px solid var(--hairline); }
.banner .big { font-size: 26px; width: 44px; height: 44px; border-radius: 50%; display: grid; place-content: center;
  background: var(--good); color: #fff; flex: none; }
.banner strong { display: block; font-size: 16px; }

.trail { list-style: none; margin: 0; padding: 0; position: relative; }
.trail li { position: relative; display: grid; grid-template-columns: 36px 1fr; gap: 14px; padding-bottom: 22px; }
.trail li:last-child { padding-bottom: 0; }
.trail li::before { content: ""; position: absolute; left: 17px; top: 36px; bottom: 0; width: 2px; background: var(--hairline); }
.trail li:last-child::before { display: none; }
.trail li.done::before { background: var(--good); }
.node { width: 36px; height: 36px; border-radius: 50%; display: grid; place-content: center; font-weight: 700; font-size: 14px;
  border: 2px solid var(--hairline); background: var(--surface); color: var(--ink-2); position: relative; z-index: 1; }
.done .node { background: var(--good); border-color: var(--good); color: #fff; }
.current .node { border-color: var(--accent); color: var(--accent); box-shadow: 0 0 0 5px var(--track); animation: pulse 2.4s ease-in-out infinite; }
@keyframes pulse { 50% { box-shadow: 0 0 0 9px transparent; } }
.stop { min-width: 0; padding-top: 6px; }
.stop-head { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: baseline; }
.mname { font-weight: 650; overflow-wrap: anywhere; }
.future .mname { color: var(--ink-2); font-weight: 550; }
.mstate { font-size: 13px; color: var(--ink-2); }
.goal { font-size: 13.5px; color: var(--ink-2); margin-top: 2px; }
.bar { height: 8px; border-radius: 4px; background: var(--track); margin-top: 10px; overflow: hidden; }
.bar > span { display: block; height: 100%; border-radius: 4px; background: linear-gradient(90deg, var(--accent), var(--accent-2));
  animation: grow 1.2s cubic-bezier(.2,.8,.2,1) both; }
.done .bar > span { background: var(--good); }
@keyframes grow { from { width: 0; } }

.now-title { font-size: 19px; font-weight: 650; margin: 0 0 10px; overflow-wrap: anywhere; }
.pill { display: inline-block; font-size: 12.5px; font-weight: 600; border-radius: 999px; padding: 3px 10px; margin-bottom: 14px;
  background: var(--track); color: var(--accent); }
.pill.good { background: var(--good-soft); color: var(--good); }
.pill.warn { background: var(--warn-soft); color: var(--warn); }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
.cols h3 { font-size: 13px; margin: 0 0 8px; color: var(--ink-2); font-weight: 600; }
.checks { list-style: none; margin: 0; padding: 0; }
.checks li { display: grid; grid-template-columns: 22px 1fr; gap: 6px; margin: 6px 0; font-size: 14px; }
.box { width: 16px; height: 16px; margin-top: 3px; border-radius: 5px; border: 2px solid var(--hairline); display: grid; place-content: center;
  font-size: 11px; color: #fff; }
.met .box { background: var(--good); border-color: var(--good); }
ol.steps { margin: 0; padding-left: 20px; font-size: 14px; }
ol.steps li { margin: 6px 0; }
.upnext { display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 18px 0 0; padding-top: 14px; border-top: 1px solid var(--hairline); font-size: 14px; }
.upnext dt { color: var(--ink-2); }
.upnext dd { margin: 0; }

.wins { list-style: none; margin: 0; padding: 0; }
.wins li { display: grid; grid-template-columns: 64px 26px 1fr; gap: 10px; align-items: start; padding: 9px 0; border-top: 1px solid var(--hairline); }
.wins li:first-child { border-top: 0; padding-top: 0; }
.wdate { color: var(--ink-2); font-size: 13px; padding-top: 2px; font-variant-numeric: tabular-nums; }
.wicon { width: 22px; height: 22px; border-radius: 50%; display: grid; place-content: center; font-size: 12px;
  background: var(--good-soft); color: var(--good); font-weight: 700; margin-top: 1px; }
.wins li.ms .wicon { background: var(--good); color: #fff; }
.wins li.ms .wtitle { font-weight: 700; }
.wmain { min-width: 0; }
.wtitle { overflow-wrap: anywhere; }
.wsub { font-size: 13px; color: var(--ink-2); }
details { font-size: 13px; color: var(--ink-2); }
summary { cursor: pointer; }
code { font-size: 12.5px; }
ul.plain { margin: 6px 0 0; padding-left: 18px; }
ul.plain li { margin: 3px 0; }
.decisions { display: flex; flex-wrap: wrap; gap: 8px; list-style: none; margin: 0; padding: 0; }
.decisions li { font-size: 13.5px; background: var(--page); border: 1px solid var(--hairline); border-radius: 999px; padding: 4px 12px; }
#confetti { position: fixed; inset: 0; pointer-events: none; z-index: 10; }
@media (max-width: 640px) {
  .hero { grid-template-columns: 1fr; justify-items: center; }
  .stats { width: 100%; }
  .cols { grid-template-columns: 1fr; }
}
@media (prefers-reduced-motion: reduce) {
  .ring .fill, .bar > span, .current .node { animation: none; }
}
"""

SCRIPT = """
(() => {
  if (!document.querySelector('[data-celebrate]')) return;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const c = document.createElement('canvas');
  c.id = 'confetti';
  document.body.append(c);
  const x = c.getContext('2d');
  const W = c.width = innerWidth, H = c.height = innerHeight;
  const colors = ['#4f6bed', '#8b5cf6', '#12a150', '#f5b83d', '#ef5da8'];
  const bits = Array.from({ length: 140 }, () => ({
    x: W / 2 + (Math.random() - .5) * W * .3, y: H * .25,
    vx: (Math.random() - .5) * 12, vy: -Math.random() * 12 - 4,
    s: 4 + Math.random() * 5, r: Math.random() * 6, vr: (Math.random() - .5) * .3,
    c: colors[Math.floor(Math.random() * colors.length)],
  }));
  const end = performance.now() + 2600;
  const tick = (t) => {
    x.clearRect(0, 0, W, H);
    for (const b of bits) {
      b.vy += .32; b.vx *= .99; b.x += b.vx; b.y += b.vy; b.r += b.vr;
      x.save(); x.translate(b.x, b.y); x.rotate(b.r); x.fillStyle = b.c;
      x.globalAlpha = Math.max(0, Math.min(1, (end - t) / 600));
      x.fillRect(-b.s / 2, -b.s / 4, b.s, b.s / 2); x.restore();
    }
    if (t < end) requestAnimationFrame(tick); else c.remove();
  };
  requestAnimationFrame(tick);
})();
"""

RING_C = 326.73  # 2 * pi * 52


def e(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n != 1 else ''}"


def journey(doc: tf.Document) -> float:
    """Share of the whole plan that's done, 0–1. Every milestone weighs the same."""
    ms_all = doc.milestones
    if not ms_all:
        return 0.0
    total = 0.0
    for m in ms_all:
        n = len(m.real_tasks)
        if m.complete or (m is doc.current_milestone and m.all_done):
            total += 1
        elif m is doc.current_milestone and n:
            total += m.done_count / n
    return total / len(ms_all)


def _days_ago(iso: Optional[str], today: str) -> Optional[int]:
    try:
        return (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(iso)).days
    except (TypeError, ValueError):
        return None


def _hero(doc: tf.Document, today: str) -> str:
    ms_all = doc.milestones
    pct = journey(doc)
    done_tasks = [t for t in doc.tasks if t.is_real and t.is_done]
    ages = [_days_ago(t.confirmed_date, today) for t in done_tasks]
    week = sum(1 for a in ages if a is not None and 0 <= a < 7)
    complete = sum(1 for m in ms_all if m.complete)
    offset = RING_C * (1 - pct)
    cur_ms = doc.current_milestone
    if ms_all and complete == len(ms_all):
        line = "Every milestone is done."
    elif cur_ms is not None and cur_ms.real_tasks:
        line = f"Now on {cur_ms.label}: {cur_ms.done_count} of {_plural(len(cur_ms.real_tasks), 'task')} done."
    elif cur_ms is not None:
        line = f"Now on {cur_ms.label}, not broken down yet."
    else:
        line = "Next: " + progress.next_milestone_phrase(doc).replace("`", "")
    stats = [
        (str(len(done_tasks)), "tasks done"),
        (f"{complete}/{len(ms_all)}", "milestones"),
        (str(week), "done this week"),
    ]
    stats_html = "".join(f'<div class="stat"><div class="value">{e(v)}</div><div class="label">{e(l)}</div></div>'
                         for v, l in stats)
    return f"""<section class="card hero" aria-label="Overall progress">
<div class="ring" role="img" aria-label="{round(pct * 100)}% of the plan done">
<svg viewBox="0 0 120 120" aria-hidden="true"><defs><linearGradient id="grad" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="var(--accent)"/><stop offset="1" stop-color="var(--accent-2)"/></linearGradient></defs>
<circle class="track" cx="60" cy="60" r="52"/>
{'' if pct <= 0 else f'<circle class="fill" cx="60" cy="60" r="52" style="stroke-dashoffset:{offset:.2f}"/>'}
</svg>
<div class="center"><div class="pct">{round(pct * 100)}%</div><div class="of">of the plan</div></div>
</div>
<div><div class="stats">{stats_html}</div><p class="line">{e(line)}</p></div>
</section>"""


def _banner(doc: tf.Document, today: str) -> str:
    ms_all = doc.milestones
    done = [m for m in ms_all if m.complete and m.complete_date]
    if ms_all and all(m.complete for m in ms_all):
        title, sub = "The whole plan is done", f"All {_plural(len(ms_all), 'milestone')} finished. Well built."
    elif done:
        last = max(done, key=lambda m: m.complete_date)
        ago = _days_ago(last.complete_date, today)
        if ago is None or ago > 2:
            return ""
        title = f"{last.label} is complete"
        sub = f"{_plural(len(last.real_tasks), 'task')} shipped · {progress.span(last.start_date, last.complete_date)}"
    else:
        return ""
    return (f'<section class="banner" data-celebrate><span class="big" aria-hidden="true">✓</span>'
            f'<div><strong>{e(title)}</strong><span class="muted">{e(sub)}</span></div></section>')


def _state(doc: tf.Document, m: tf.Section) -> str:
    n = len(m.real_tasks)
    if m.complete:
        when = progress.span(m.start_date, m.complete_date)
        return "Done" + (f" · {when}" if when else "")
    if m is doc.current_milestone:
        if m.review or m.all_done:
            return "Milestone review"
        return f"Current · {m.done_count} of {_plural(n, 'task')}" if n else "Current · not broken down yet"
    if m.proposed_tasks:
        return f"{_plural(len(m.proposed_tasks), 'task')} proposed"
    if m.real_tasks:
        return f"Planned · {_plural(n, 'task')}"
    return "Not broken down yet"


def _stop(doc: tf.Document, m: tf.Section, i: int) -> str:
    n = len(m.real_tasks)
    if m.complete:
        cls, node = "done", "✓"
    elif m is doc.current_milestone:
        cls, node = "current", str(i)
    else:
        cls, node = "future", str(i)
    bar = ""
    if (m.complete or m is doc.current_milestone) and n:
        pct = 100.0 if m.complete or m.all_done else round(m.done_count / n * 100, 1)
        value = f"{m.done_count} of {n} tasks done"
        bar = (f'<div class="bar" role="img" aria-label="{e(m.label)}: {e(value)}">'
               f'<span style="width:{pct}%"></span></div>')
    goal = f'<div class="goal">{e(tf.clip(m.goal, 160))}</div>' if m.goal and not m.complete else ""
    return (f'<li class="{cls}"><span class="node" aria-hidden="true">{node}</span><div class="stop">'
            f'<div class="stop-head"><span class="mname">{e(m.label)}</span><span class="mstate">{e(_state(doc, m))}</span></div>'
            f'{goal}{bar}</div></li>')


def _pill(t: tf.Task) -> str:
    st = t.status or "to do"
    if st == "ready for review":
        return '<span class="pill good">Ready for your review</span>'
    if t.who == "you":
        return '<span class="pill warn">Your turn</span>'
    if t.plan is None:
        return '<span class="pill">Planning</span>'
    if not t.plan_approved:
        return '<span class="pill warn">Plan waiting for your OK</span>'
    return '<span class="pill">In progress</span>'


def _now(doc: tf.Document, project: str) -> str:
    cur = doc.current_task
    rows = [("Next", progress.next_phrase(doc).replace("`", ""))]
    you = doc.waiting_on_you()
    if you:
        rows.append(("Waiting on you", "; ".join(t.label(tag=False) for t in you)))
    if doc.suggestions:
        rows.append(("Suggestions", _plural(len(doc.suggestions), "idea") + " waiting for your OK"))
    upnext = '<dl class="upnext">' + "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in rows) + "</dl>"
    if cur is None:
        return f'<section class="card"><h2>Now</h2><p class="muted" style="margin:0">Nothing in progress.</p>{upnext}</section>'
    met = cur.status == "ready for review"
    checks = "".join(
        f'<li class="{"met" if met else ""}"><span class="box" aria-hidden="true">{"✓" if met else ""}</span><span>{e(c)}</span></li>'
        for c in cur.done_when[:6]
    )
    steps_field = cur.field("steps for you") if cur.who == "you" else None
    steps = steps_field.text_items if steps_field else (cur.plan.text_items if cur.plan else [])
    steps_title = "Steps for you" if steps_field else "Plan"
    steps_html = "".join(f"<li>{e(tf.clip(s, 160))}</li>" for s in steps[:8])
    cols = []
    if checks:
        cols.append(f'<div><h3>Done when</h3><ul class="checks">{checks}</ul></div>')
    if steps_html:
        cols.append(f'<div><h3>{steps_title}</h3><ol class="steps">{steps_html}</ol></div>')
    files = worklog.files_for(project, cur.id) if cur.id else []
    touched = f'<p class="muted" style="margin:14px 0 0;font-size:13px">{_plural(len(files), "file")} changed so far</p>' if files else ""
    return (f'<section class="card"><h2>Now</h2><p class="now-title">{e(cur.label())}</p>{_pill(cur)}'
            f'{"<div class=cols>" + "".join(cols) + "</div>" if cols else ""}{touched}{upnext}</section>')


def _wins(doc: tf.Document, project: str) -> List[str]:
    events = []
    for t in doc.tasks:
        if t.is_real and t.is_done and t.confirmed_date:
            events.append((t.confirmed_date, 0, t))
    for m in doc.milestones:
        if m.complete and m.complete_date:
            events.append((m.complete_date, 1, m))
    events.sort(key=lambda x: (x[0], x[1]), reverse=True)
    items = []
    for date, kind, obj in events:
        if kind == 1:
            n = len(obj.real_tasks)
            body = (f'<div class="wtitle">Milestone done: {e(obj.label)}</div>'
                    f'<div class="wsub">{_plural(n, "task")} · {e(progress.span(obj.start_date, obj.complete_date))}</div>')
            cls, icon = "ms", "★"
        else:
            files = worklog.files_for(project, obj.id)
            sub = [obj.milestone.label] if obj.milestone else []
            if obj.rounds:
                sub.append(f"{obj.rounds} “not yet” round{'s' if obj.rounds != 1 else ''}")
            extra = ""
            if files:
                listed = "".join(f"<li><code>{e(f)}</code></li>" for f in files[:30])
                extra = f'<details><summary>{_plural(len(files), "file")} changed</summary><ul class="plain">{listed}</ul></details>'
            body = f'<div class="wtitle">{e(obj.label())}</div><div class="wsub">{e(" · ".join(sub))}</div>{extra}'
            cls, icon = "", "✓"
        items.append(f'<li class="{cls}"><div class="wdate">{e(progress.fmt_date(date))}</div>'
                     f'<span class="wicon" aria-hidden="true">{icon}</span><div class="wmain">{body}</div></li>')
    return items


def render(doc: tf.Document, project: str, stamp: str) -> str:
    title = doc.title or "Project"
    today = stamp.split(" ")[0]
    ms_all = doc.milestones
    trail = ("<ol class=\"trail\">" + "".join(_stop(doc, m, i) for i, m in enumerate(ms_all, 1)) + "</ol>"
             if ms_all else '<p class="muted">No milestones yet.</p>')
    wins = _wins(doc, project)
    if wins:
        shown = "".join(wins[:10])
        rest = (f'<details style="margin-top:10px"><summary>{len(wins) - 10} earlier</summary>'
                f'<ul class="wins">{"".join(wins[10:])}</ul></details>') if len(wins) > 10 else ""
        wins_html = f'<ul class="wins">{shown}</ul>{rest}'
    else:
        wins_html = '<p class="muted">Nothing finished yet. The first win shows up here.</p>'
    decisions = "".join(f"<li>{e((d.id + ' ' if d.id else '') + d.text)}</li>" for d in doc.decisions)
    warnings = "".join(f"<li>{e(w)}</li>" for w in doc.warnings)
    goal = f"<p>{e(tf.clip(doc.goal, 400))}</p>" if doc.goal else ""

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · tasktrail board</title>
<style>{CSS}</style>
</head>
<body>
<div class="viz-root">
<main>
<header>
<h1>{e(title)}</h1>
{goal}
<div class="meta">tasktrail board · {e(stamp)} · run /tasktrail:board to refresh</div>
</header>
{_banner(doc, today)}
{_hero(doc, today)}
{_now(doc, project)}
<section class="card"><h2>The trail</h2>{trail}</section>
<section class="card"><h2>Recent wins</h2>{wins_html}</section>
{f'<section class="card"><h2>Decisions</h2><ul class="decisions">{decisions}</ul></section>' if decisions else ''}
{f'<section class="card"><h2>TASKS.md warnings</h2><ul class="plain">{warnings}</ul></section>' if warnings else ''}
</main>
</div>
<script>{SCRIPT}</script>
</body>
</html>
"""


def write_board(project: str, doc: tf.Document) -> str:
    d = settings.tasktrail_dir(project)
    os.makedirs(d, exist_ok=True)
    ignore = os.path.join(d, ".gitignore")
    try:
        with open(ignore, encoding="utf-8") as f:
            current = f.read()
    except FileNotFoundError:
        current = ""
    if BOARD_NAME not in current.split():
        with open(ignore, "a", encoding="utf-8") as f:
            if current and not current.endswith("\n"):
                f.write("\n")
            f.write("# The local progress page from /tasktrail:board\n" + BOARD_NAME + "\n")
    stamp = f"{tf.today()} {datetime.datetime.now().strftime('%H:%M')}"
    path = os.path.join(d, BOARD_NAME)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(render(doc, project, stamp))
    os.replace(tmp, path)
    return path


def board_report(project: str, doc: Optional[tf.Document]) -> str:
    path = write_board(project, doc)
    ms = doc.current_milestone
    where = f"{ms.label}, {ms.done_count}/{len(ms.real_tasks)} tasks done" if ms else progress.header(doc)
    return "\n".join(
        [
            "tasktrail board written (computed from TASKS.md just now):",
            f"File: {path}",
            f"Open: file://{path}",
            f"Where things stand: {where}",
            "The file is kept out of git by .tasktrail/.gitignore.",
        ]
    )
