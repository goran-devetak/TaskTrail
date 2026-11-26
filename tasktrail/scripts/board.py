#!/usr/bin/env python3
"""/tasktrail:board: a local HTML progress page (v3).

Writes .tasktrail/board.html (kept out of git by .tasktrail/.gitignore):
headline figures, one progress meter per milestone, what's happening now,
a timeline of finished tasks and milestones, and the recorded decisions.
Self-contained: no network, no external files. Every value from TASKS.md
is HTML-escaped, and the tooltip script only uses textContent.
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
  --page: #f9f9f9; --surface: #ffffff; --ink: #191919; --ink-2: #666666;
  --hairline: #e7e7e7; --fill: #257de0; --track: #cce3fd; --good: #0aac23;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0b0b0b; --surface: #191919; --ink: #efefef; --ink-2: #9c9c9c;
    --hairline: #303030; --fill: #338ced; --track: #0e3d7e; --good: #0aac23;
  }
}
:root[data-theme="dark"] .viz-root {
  color-scheme: dark;
  --page: #0b0b0b; --surface: #191919; --ink: #efefef; --ink-2: #9c9c9c;
  --hairline: #303030; --fill: #338ced; --track: #0e3d7e; --good: #0aac23;
}
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root {
  min-height: 100vh; background: var(--page); color: var(--ink);
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  padding: 32px 20px 48px;
}
main { max-width: 920px; margin: 0 auto; display: grid; gap: 20px; }
header h1 { font-size: 26px; margin: 0 0 4px; font-weight: 650; }
header p { margin: 0; color: var(--ink-2); max-width: 70ch; }
.meta { font-size: 13px; color: var(--ink-2); margin-top: 6px; }
.card { background: var(--surface); border: 1px solid var(--hairline); border-radius: 12px; padding: 18px 20px; }
.card h2 { font-size: 15px; font-weight: 650; margin: 0 0 14px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
.tile { background: var(--surface); border: 1px solid var(--hairline); border-radius: 12px; padding: 14px 16px; }
.tile .label { font-size: 13px; color: var(--ink-2); }
.tile .value { font-size: 26px; font-weight: 600; line-height: 1.25; margin-top: 2px; }
.tile .sub { font-size: 13px; color: var(--ink-2); }
.meters { display: grid; gap: 14px; }
.mrow { display: grid; grid-template-columns: minmax(150px, 260px) 1fr 120px; gap: 6px 16px; align-items: center; }
.mname { font-weight: 550; overflow-wrap: anywhere; }
.mstate { display: block; font-size: 13px; color: var(--ink-2); font-weight: 400; }
.meter { height: 8px; border-radius: 4px; background: var(--track); position: relative; outline-offset: 4px; }
.meter > span { position: absolute; inset: 0 auto 0 0; border-radius: 4px; background: var(--fill); }
.meter.empty { background: transparent; border: 1px dashed var(--hairline); }
.mfig { font-size: 13px; color: var(--ink-2); text-align: right; font-variant-numeric: tabular-nums; }
.icon-good { color: var(--good); font-weight: 700; }
.now dl { display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 0; }
.now dt { color: var(--ink-2); }
.now dd { margin: 0; }
.timeline { list-style: none; margin: 0; padding: 0; }
.timeline li { display: grid; grid-template-columns: 84px 1fr; gap: 12px; padding: 10px 0; border-top: 1px solid var(--hairline); }
.timeline li:first-child { border-top: 0; padding-top: 0; }
.tdate { color: var(--ink-2); font-size: 13px; padding-top: 2px; font-variant-numeric: tabular-nums; }
.tmain { min-width: 0; }
.tmain .kind { font-size: 12px; color: var(--ink-2); text-transform: uppercase; letter-spacing: .04em; }
.tmain.milestone .title { font-weight: 650; }
.tmain details { font-size: 13px; color: var(--ink-2); }
.tmain code { font-size: 12.5px; }
ul.plain { margin: 0; padding-left: 18px; }
ul.plain li { margin: 4px 0; }
.muted { color: var(--ink-2); }
table { border-collapse: collapse; width: 100%; font-size: 14px; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--hairline); }
td.num { text-align: right; font-variant-numeric: tabular-nums; }
summary { cursor: pointer; }
.tip {
  position: fixed; pointer-events: none; z-index: 10; display: none;
  background: var(--surface); color: var(--ink); border: 1px solid var(--hairline);
  border-radius: 8px; padding: 8px 10px; font-size: 13px; box-shadow: 0 4px 16px rgba(0,0,0,.12);
}
.tip strong { display: block; font-size: 14px; }
@media (max-width: 640px) {
  .mrow { grid-template-columns: 1fr auto; }
  .mrow .meter { grid-column: 1 / -1; grid-row: 2; }
}
"""

SCRIPT = """
(() => {
  const tip = document.querySelector('.tip');
  const show = (el, x, y) => {
    tip.replaceChildren();
    const v = document.createElement('strong');
    v.textContent = el.dataset.value || '';
    const n = document.createElement('div');
    n.textContent = el.dataset.name || '';
    tip.append(v, n);
    tip.style.display = 'block';
    const r = tip.getBoundingClientRect();
    tip.style.left = Math.min(x + 12, innerWidth - r.width - 8) + 'px';
    tip.style.top = Math.max(8, y - r.height - 12) + 'px';
  };
  const hide = () => { tip.style.display = 'none'; };
  document.querySelectorAll('.meter[data-value]').forEach(el => {
    el.addEventListener('pointermove', e => show(el, e.clientX, e.clientY));
    el.addEventListener('pointerleave', hide);
    el.addEventListener('focus', () => { const r = el.getBoundingClientRect(); show(el, r.left + r.width / 2, r.top); });
    el.addEventListener('blur', hide);
  });
})();
"""


def e(text) -> str:
    return html.escape(str(text if text is not None else ""), quote=True)


def _state(doc: tf.Document, m: tf.Section) -> Tuple[str, str]:
    """(state label with icon, figure text)."""
    n, done = len(m.real_tasks), m.done_count
    if m.complete:
        when = progress.span(m.start_date, m.complete_date)
        return '<span class="icon-good" aria-hidden="true">✓</span> Complete' + (f" · {e(when)}" if when else ""), f"{done}/{n} tasks"
    if m is doc.current_milestone:
        if m.review or m.all_done:
            return "Current · milestone review", f"{done}/{n} tasks"
        return "Current", f"{done}/{n} tasks"
    if m.proposed_tasks:
        k = len(m.proposed_tasks)
        return f"{k} task{'s' if k != 1 else ''} proposed", "waiting for approval"
    if m.real_tasks:
        return "Planned", f"{n} task{'s' if n != 1 else ''} so far"
    return "Not broken down yet", "—"


def _meter(doc: tf.Document, m: tf.Section) -> str:
    label, fig = _state(doc, m)
    n, done = len(m.real_tasks), m.done_count
    has_bar = m.complete or m is doc.current_milestone or bool(m.real_tasks)
    if has_bar and n:
        pct = 100.0 if m.complete else round(done / n * 100, 1)
        value = f"{done} of {n} tasks done"
        bar = (
            f'<div class="meter" role="img" tabindex="0" aria-label="{e(m.label)}: {e(value)}" '
            f'data-name="{e(m.label)}" data-value="{e(value)}"><span style="width:{pct}%"></span></div>'
        )
    else:
        bar = f'<div class="meter empty" role="img" aria-label="{e(m.label)}: not broken down yet"></div>'
    return (
        f'<div class="mrow"><div class="mname">{e(m.label)}<span class="mstate">{label}</span></div>'
        f'{bar}<div class="mfig">{e(fig)}</div></div>'
    )


def _timeline(doc: tf.Document, project: str) -> List[str]:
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
            when = progress.span(obj.start_date, obj.complete_date)
            body = (
                f'<div class="tmain milestone"><div class="kind">Milestone complete</div>'
                f'<div class="title"><span class="icon-good" aria-hidden="true">✓</span> {e(obj.label)}</div>'
                f'<div class="muted">{n} task{"s" if n != 1 else ""} · {e(when)}</div></div>'
            )
        else:
            files = worklog.files_for(project, obj.id)
            ms = obj.milestone.label if obj.milestone else ""
            extra = ""
            if files:
                listed = "".join(f"<li><code>{e(f)}</code></li>" for f in files[:30])
                extra = (
                    f'<details><summary>{len(files)} file{"s" if len(files) != 1 else ""} changed</summary>'
                    f'<ul class="plain">{listed}</ul></details>'
                )
            rounds = len(obj.feedback)
            fb = f" · {rounds} “not yet” round{'s' if rounds != 1 else ''}" if rounds else ""
            body = (
                f'<div class="tmain"><div class="kind">Task done</div><div class="title">{e(obj.label())}</div>'
                f'<div class="muted">{e(ms)}{e(fb)}</div>{extra}</div>'
            )
        items.append(f'<li><div class="tdate">{e(progress.fmt_date(date))}</div>{body}</li>')
    return items


def render(doc: tf.Document, project: str, stamp: str) -> str:
    title = doc.title or "Project"
    ms_all = doc.milestones
    cur_ms = doc.current_milestone
    complete = sum(1 for m in ms_all if m.complete)
    cur = doc.current_task
    you = doc.waiting_on_you()
    sug = doc.suggestions

    tiles = [
        (
            "Milestones complete",
            f"{complete} of {len(ms_all)}",
            f"now on {cur_ms.label}" if cur_ms else progress.next_milestone_phrase(doc).replace("`", ""),
        ),
        (
            "Current milestone",
            f"{cur_ms.done_count}/{len(cur_ms.real_tasks)}" if cur_ms else "—",
            f"tasks done in {cur_ms.label}" if cur_ms else "no current milestone",
        ),
        ("Waiting on you", str(len(you)), ", ".join(t.id for t in you if t.id) or "nothing right now"),
        ("Suggestions", str(len(sug)), "waiting for your OK" if sug else "none waiting"),
    ]
    tiles_html = "".join(
        f'<div class="tile"><div class="label">{e(a)}</div><div class="value">{e(b)}</div><div class="sub">{e(c)}</div></div>'
        for a, b, c in tiles
    )

    now = f"{cur.label()}, {progress.status_phrase(doc, cur)}" if cur else "nothing in progress"
    now_rows = [("Now", now), ("Next", progress.next_phrase(doc))]
    if you:
        now_rows.append(("Waiting on you", "; ".join(t.label() for t in you)))
    if sug:
        now_rows.append(("Suggestions", "; ".join(t.label() for t in sug)))
    now_html = "".join(f"<dt>{e(a)}</dt><dd>{e(b.replace('`', ''))}</dd>" for a, b in now_rows)

    meters = "".join(_meter(doc, m) for m in ms_all) or '<p class="muted">No milestones yet.</p>'
    timeline = _timeline(doc, project)
    timeline_html = (
        f'<ul class="timeline">{"".join(timeline)}</ul>' if timeline else '<p class="muted">Nothing finished yet.</p>'
    )
    decisions = "".join(f"<li>{e((d.id + ' ' if d.id else '') + d.text)}</li>" for d in doc.decisions)
    table_rows = "".join(
        f"<tr><td>{e(m.label)}</td><td>{_state(doc, m)[0]}</td><td class='num'>{m.done_count}</td>"
        f"<td class='num'>{len(m.real_tasks)}</td><td class='num'>{len(m.proposed_tasks)}</td></tr>"
        for m in ms_all
    )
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
<div class="meta">tasktrail board · generated {e(stamp)} from TASKS.md · run /tasktrail:board again to refresh</div>
</header>
<section class="tiles" aria-label="Headline figures">{tiles_html}</section>
<section class="card"><h2>Milestones</h2><div class="meters">{meters}</div>
<details style="margin-top:14px"><summary class="muted">Table view</summary>
<table><thead><tr><th>Milestone</th><th>State</th><th class="num">Done</th><th class="num">Tasks</th><th class="num">Proposed</th></tr></thead>
<tbody>{table_rows}</tbody></table></details></section>
<section class="card now"><h2>Where things stand</h2><dl>{now_html}</dl></section>
<section class="card"><h2>Timeline</h2>{timeline_html}</section>
{f'<section class="card"><h2>Decisions</h2><ul class="plain">{decisions}</ul></section>' if decisions else ''}
{f'<section class="card"><h2>TASKS.md warnings</h2><ul class="plain">{warnings}</ul></section>' if warnings else ''}
</main>
<div class="tip" role="status" aria-live="polite"></div>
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
