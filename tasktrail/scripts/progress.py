#!/usr/bin/env python3
"""Progress overview, session orientation and skill helpers for tasktrail.

CLI (used by the skills through inline shell; always exits 0):
  progress.py status        the /tasktrail:status overview
  progress.py orientation   the two-line session orientation
  progress.py start         facts /tasktrail:start needs (what can start, what blocks)
  progress.py add           facts /tasktrail:add needs (milestones, next free ID)
  progress.py breakdown     facts /tasktrail:breakdown needs (milestones, goals, decisions)
  progress.py init          facts /tasktrail:init needs (TASKS.md there? blank folder?)
  progress.py board         writes .tasktrail/board.html (the /tasktrail:board page)
Options: --project DIR (defaults to $CLAUDE_PROJECT_DIR, then the cwd).
"""
from __future__ import annotations

import os
import re
import sys
from typing import List, Optional, Tuple

sys.dont_write_bytecode = True  # keep the plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tasks_file as tf  # noqa: E402

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
LABEL_W = 17
BAR_W = 10


def fmt_date(iso: Optional[str]) -> str:
    try:
        y, m, d = (int(x) for x in iso.split("-"))
        return f"{MONTHS[m - 1]} {d}"
    except Exception:
        return iso or ""


def bar(done: int, total: int, full: bool = False) -> str:
    if full or (total and done >= total):
        filled = BAR_W
    elif not total:
        filled = 0
    else:
        filled = int(done / total * BAR_W + 0.5)
        filled = max(1 if done else 0, min(BAR_W - 1, filled))
    return "█" * filled + "░" * (BAR_W - filled)


def status_phrase(doc: tf.Document, t: tf.Task, for_user: bool = True) -> str:
    st = t.status or "to do"
    if st == "ready for review":
        return f"ready for review (`done {t.id}` or `not yet {t.id}: …`)" if for_user else st
    if st == "in progress" and t.who != "you":
        if t.plan is None:
            return "in progress, plan not written yet"
        if not t.plan_approved:
            return "in progress, plan waiting for your `ok plan`" if for_user else "in progress, plan not approved"
    if st == "in progress" and t.who == "you":
        return "in progress, your turn"
    return st


def milestone_state(doc: tf.Document, ms: tf.Section) -> Tuple[Optional[str], str]:
    real = ms.real_tasks
    done = ms.done_count
    n = len(real)
    if ms.complete:
        when = span(ms.start_date, ms.complete_date)
        return bar(1, 1, full=True), f"complete ({when})" if when else "complete"
    if ms is doc.current_milestone:
        if ms.review or ms.all_done:
            return bar(done, n, full=True), f"{done}/{n} tasks, milestone review"
        extra = ""
        if ms.proposed_tasks:
            extra = f" (+{len(ms.proposed_tasks)} proposed)"
        return bar(done, n), f"{done}/{n} tasks{extra}"
    if ms.proposed_tasks:
        k = len(ms.proposed_tasks)
        return None, f"{k} task{'s' if k != 1 else ''} proposed, waiting for `approve {ms.mid}`"
    if real:
        return None, f"not started ({n} task{'s' if n != 1 else ''} so far)"
    return None, "not broken down yet"


def header(doc: tf.Document) -> str:
    title = doc.title or "Project"
    ms_all = doc.milestones
    n = len(ms_all)
    cur = doc.current_milestone
    if cur is not None:
        return f"{title}: milestone {ms_all.index(cur) + 1} of {n}"
    if n and all(m.complete for m in ms_all):
        return f"{title}: all {n} milestones complete"
    done = sum(1 for m in ms_all if m.complete)
    return f"{title}: {done} of {n} milestones complete" if n else f"{title}: no milestones yet"


def _row(label: str, value: str) -> str:
    return f"{label:<{LABEL_W}}{value}"


def span(start: Optional[str], end: Optional[str]) -> str:
    if start and end and start != end:
        return f"{fmt_date(start)} → {fmt_date(end)}"
    return fmt_date(end or start or "")


def next_milestone_phrase(doc: tf.Document) -> str:
    nxt = doc.next_milestone()
    if nxt is None:
        return "all milestones complete" if doc.milestones else "no milestones yet"
    if nxt.proposed_tasks:
        k = len(nxt.proposed_tasks)
        return f"`approve {nxt.mid}` to start {nxt.label} ({k} proposed task{'s' if k != 1 else ''})"
    if nxt.real_tasks:
        return f"`approve {nxt.mid}` to start {nxt.label}"
    return f"break down {nxt.label} (/tasktrail:breakdown {nxt.mid})"


def next_phrase(doc: tf.Document) -> str:
    ms = doc.current_milestone
    if ms is None:
        return next_milestone_phrase(doc)
    nxt, unmet = doc.next_task(skip_you=True)
    if nxt is not None:
        return nxt.label(tag=False) + (f" (after {', '.join(unmet)})" if unmet else "")
    if ms.review or ms.all_done:
        return f"milestone review of {ms.mid}"
    if doc.current_task is not None:
        return f"nothing else open for Claude in {ms.mid}"
    return f"nothing open in {ms.mid}"


def overview(doc: tf.Document, warnings: bool = True) -> str:
    out: List[str] = [header(doc)]
    ms_all = doc.milestones
    if ms_all:
        width = max(len(tf.clip(m.label, 40)) for m in ms_all) + 2
        for m in ms_all:
            b, text = milestone_state(doc, m)
            name = tf.clip(m.label, 40)
            out.append(f"{name:<{width}}{b + '  ' if b else ''}{text}".rstrip())
    out.append("")

    cur = doc.current_task
    if cur is not None:
        out.append(_row("Now:", f"{cur.label()}, {status_phrase(doc, cur)}"))
    else:
        out.append(_row("Now:", "nothing in progress"))

    you = doc.waiting_on_you()
    if you:
        items = []
        for t in you:
            unmet = doc.unmet_deps(t)
            items.append(t.label() + (f" (after {', '.join(unmet)})" if unmet else ""))
        out.append(_row("Waiting on you:", "; ".join(items)))
    else:
        out.append(_row("Waiting on you:", "nothing"))

    out.append(_row("Next:", next_phrase(doc)))
    k = len(doc.suggestions)
    out.append(_row("Suggestions:", f"{k} waiting for your OK" if k else "none"))

    if warnings and doc.warnings:
        out.append("")
        out.extend(f"! {w}" for w in doc.warnings)
    return "\n".join(out)


def progress_block(doc: tf.Document, today: str) -> List[str]:
    """The generated block at the top of TASKS.md, so progress shows on GitHub too."""
    body = overview(doc, warnings=False).replace("`", "")
    return [tf.BLOCK_START, "## Progress", "```text", *body.split("\n"), "```", f"_Updated {today}_", tf.BLOCK_END]


def with_progress_block(doc: tf.Document, today: str) -> tf.Document:
    return tf.set_generated_block(doc, progress_block(doc, today))


def orientation(doc: tf.Document) -> Tuple[str, str]:
    ms = doc.current_milestone
    cur = doc.current_task
    if ms is not None:
        idx = doc.milestones.index(ms) + 1
        where = (
            f"{ms.label} (milestone {idx} of {len(doc.milestones)}, "
            f"{ms.done_count}/{len(ms.real_tasks)} tasks done)"
        )
    else:
        where = header(doc)
    now = f"Now: {cur.label(tag=False)}, {status_phrase(doc, cur, for_user=False)}" if cur else "nothing in progress"
    line1 = f"tasktrail · {where} · {now}"

    parts: List[str] = []
    if cur is not None and cur.status == "ready for review":
        parts.append(f"Your review of {cur.id} (`done {cur.id}` or `not yet {cur.id}: …`)")
    elif cur is not None and cur.who != "you" and cur.plan is not None and not cur.plan_approved:
        parts.append(f"Your `ok plan` for {cur.id}")
    parts.append(f"Next: {next_phrase(doc)}")
    you = doc.waiting_on_you()
    if you:
        parts.append("Waiting on you: " + ", ".join(t.id for t in you if t.id))
    k = len(doc.suggestions)
    if k:
        parts.append(f"{k} suggestion{'s' if k != 1 else ''} waiting for your OK")
    if doc.warnings:
        parts.append(f"{len(doc.warnings)} TASKS.md warning{'s' if len(doc.warnings) != 1 else ''} (see /tasktrail:status)")
    return line1, " · ".join(parts)


def start_report(doc: tf.Document) -> str:
    ms = doc.current_milestone
    cur = doc.current_task
    out = ["tasktrail start check (computed from TASKS.md):"]
    out.append(f"Current milestone: {ms.label if ms else 'none'}")
    if cur is not None:
        out.append(f"Current task: {cur.label()}, status: {cur.status}")
    else:
        out.append("Current task: none")

    nxt, unmet = doc.next_task()
    if nxt is not None and not unmet:
        out.append(f"Default task (no ID given): {nxt.label()}, can start")
    elif nxt is not None:
        out.append(f"Default task (no ID given): none can start. First open task {nxt.id} is blocked by "
                   + ", ".join(f"{d} ({doc.dep_state(d)})" for d in unmet))
    elif ms is None:
        out.append(f"Default task (no ID given): none, because there's no current milestone. Next: {next_milestone_phrase(doc)}")
    elif ms.review or ms.all_done:
        out.append(f"Default task (no ID given): none. All tasks of {ms.mid} are done; the milestone review is next.")
    else:
        out.append("Default task (no ID given): none open in the current milestone.")

    out.append("")
    out.append(f"Open tasks in {ms.mid if ms else 'the current milestone'}:")
    open_ms = doc.open_tasks(ms)
    if not open_ms:
        out.append("- (none)")
    for t in open_ms:
        if t is cur:
            state = f"current task ({t.status})"
        else:
            blockers = doc.unmet_deps(t)
            state = (
                "BLOCKED by " + ", ".join(f"{d} ({doc.dep_state(d)})" for d in blockers)
                if blockers else "can start"
            )
        if not t.id:
            state += "; has no ID yet"
        dw = len(t.done_when)
        extras = [f"{dw} 'Done when' condition{'s' if dw != 1 else ''}" if dw else "no 'Done when' yet"]
        if t.plan is not None:
            extras.append("plan approved" if t.plan_approved else "plan written, not approved")
        out.append(f"- {t.label()}: {state} ({'; '.join(extras)})")

    others: List[str] = []
    for t in doc.tasks:
        if t.is_done or t in open_ms:
            continue
        if t.is_suggestion:
            others.append(f"- {t.label()}: a suggestion, needs the user's `approve {t.id}` first")
        elif t.proposed:
            others.append(f"- {t.label()}: proposed for {t.section.mid}, needs `approve {t.section.mid}` first")
        elif t.section.kind == "milestone":
            others.append(f"- {t.label()}: in {t.section.mid}, not the current milestone (needs the user's explicit OK)")
        elif t.id:
            others.append(f"- {t.label()}: not under a milestone heading")
    if others:
        out.append("")
        out.append("Other open tasks (can't start now):")
        out.extend(others[:30])
        if len(others) > 30:
            out.append(f"- … {len(others) - 30} more")
    done_ids = [t.id for t in doc.tasks if t.is_done and t.id]
    if done_ids:
        out.append("")
        out.append("Already done: " + ", ".join(done_ids))
    if doc.warnings:
        out.append("")
        out.extend(f"! {w}" for w in doc.warnings)
    return "\n".join(out)


def add_report(doc: tf.Document) -> str:
    ms = doc.current_milestone
    ids = doc.next_ids()
    out = ["tasktrail add info (computed from TASKS.md):"]
    out.append(f"Current milestone: {ms.label if ms else 'none'}")
    states = []
    for m in doc.milestones:
        if m.complete:
            s = "complete"
        elif m is ms:
            s = "current, in review" if m.review else "current"
        elif m.proposed_tasks:
            s = "tasks proposed"
        else:
            s = "not broken down yet" if not m.real_tasks else "planned"
        states.append(f"{m.label} ({s})")
    out.append("Milestones: " + ("; ".join(states) if states else "none"))
    out.append(f"Next free task ID: {ids['T']} (number new tasks upward from it)")
    if ms is not None:
        existing = ", ".join(t.label(tag=False) for t in ms.tasks if t.id) or "none"
        out.append(f"Tasks already in {ms.mid}: {existing}")
    if doc.warnings:
        out.extend(f"! {w}" for w in doc.warnings)
    return "\n".join(out)


def _decision_text(d: tf.Decision) -> str:
    return (f"{d.id} " if d.id else "") + d.text


def _milestone_notes(ms: tf.Section) -> str:
    notes = [t for _, t in ms.text_lines if not re.match(r"^(?:[-*+]\s+)?goal\s*:", t, re.I)]
    return tf.clip(" ".join(notes), 200)


def _ms_state_word(doc: tf.Document, m: tf.Section) -> str:
    if m.complete:
        return f"complete ({span(m.start_date, m.complete_date)})"
    if m is doc.current_milestone:
        word = "current, in milestone review" if (m.review or m.all_done) else "current"
        return f"{word}, {m.done_count}/{len(m.real_tasks)} tasks done"
    if m.proposed_tasks:
        return f"{len(m.proposed_tasks)} tasks proposed, waiting for `approve {m.mid}`"
    if m.real_tasks:
        return f"not started, {len(m.real_tasks)} task(s) added so far"
    return "not broken down yet"


def review_brief(doc: tf.Document, ms: tf.Section) -> str:
    """Facts and steps for the milestone review (section 8 of the spec)."""
    start, end = ms.start_date, ms.end_date
    out = [f"Milestone review data for {ms.label} (started {fmt_date(start) or '?'}, finished {fmt_date(end) or '?'}):"]
    built = []
    for t in ms.real_tasks:
        extra = [fmt_date(t.confirmed_date)] if t.confirmed_date else []
        n = len(t.feedback)
        if n:
            extra.append(f"{n} 'not yet' round{'s' if n != 1 else ''}")
        built.append(t.label() + (f" ({', '.join(extra)})" if extra else ""))
    out.append("- Built: " + ("; ".join(built) or "nothing recorded"))
    lo, hi = start or end, end
    decs = [d for d in doc.decisions if d.date and lo and hi and lo <= d.date <= hi]
    out.append("- Decisions recorded during it: " + ("; ".join(tf.clip(_decision_text(d), 140) for d in decs) or "none"))
    rest = [m for m in doc.milestones if not m.complete and m is not ms]
    if rest:
        parts = []
        for m in rest:
            goal = f"; goal: {tf.clip(m.goal, 120)}" if m.goal else ""
            notes = _milestone_notes(m)
            parts.append(f"{m.label} ({_ms_state_word(doc, m)}{goal}{'; notes: ' + notes if notes else ''})")
        out.append("- Remaining milestones: " + " | ".join(parts))
    else:
        out.append("- Remaining milestones: none")
    if doc.suggestions:
        out.append("- Suggestions still waiting: " + "; ".join(tf.clip(t.label(), 80) for t in doc.suggestions))
    if doc.later:
        out.append("- Later notes: " + "; ".join(tf.clip(x, 60) for x in doc.later[:8]))

    out.append("The milestone review, in order (details: the tasktrail:workflow skill, 'Milestone review'):")
    out.append("1. Recap: what was built, the decisions made, what changed compared with the original plan, and the dates (started → finished).")
    out.append("2. Progress: the overview below, plus one short, genuine line acknowledging the milestone, without hype.")
    out.append(
        "3. Look ahead: check the remaining milestones against what was learned and propose changes "
        "(add, remove, reorder, merge). Each change waits for the user's OK before TASKS.md changes."
    )
    nxt = doc.next_milestone()
    if nxt is None:
        out.append(
            f"4. This was the last milestone. If the user wants to keep going, propose new milestones (with their OK); "
            f"otherwise `done {ms.mid}` marks {ms.mid} complete."
        )
    elif nxt.proposed_tasks:
        ids = ", ".join(t.id or "?" for t in nxt.proposed_tasks)
        out.append(
            f"4. Next breakdown: {nxt.label} already has proposed tasks ({ids}). Show them, adjust them with the user, "
            f"and `approve {nxt.mid}` makes them real, marks {nxt.mid} current and {ms.mid} complete."
        )
    elif nxt.real_tasks:
        out.append(f"4. Next breakdown: {nxt.label} already has tasks; `approve {nxt.mid}` makes it current and marks {ms.mid} complete.")
    else:
        out.append(
            f"4. Next breakdown: propose tasks for {nxt.label} using what was learned (3–8 tasks of about one work session each, "
            "with who-tags, 'Done when' and 'Depends on', including [you] work such as accounts, keys or deploys) and write them "
            f"under its heading, each marked (proposed). The user can edit them; `approve {nxt.mid}` makes them real, "
            f"marks {nxt.mid} current and {ms.mid} complete."
        )
    out.append(f"The user can also close the review without starting another milestone by typing `done {ms.mid}`.")
    out.append("")
    out.append("Progress overview:")
    out.append(overview(doc))
    return "\n".join(out)


def breakdown_report(doc: tf.Document) -> str:
    out = ["tasktrail breakdown info (computed from TASKS.md):"]
    out.append(f"Project: {doc.title or '(no title)'}")
    if doc.goal:
        out.append(f"Goal: {tf.clip(doc.goal, 500)}")
    cur = doc.current_milestone
    out.append(f"Current milestone: {cur.label if cur else 'none'}")
    out.append("Milestones:")
    for m in doc.milestones:
        line = f"- {m.label}: {_ms_state_word(doc, m)}"
        if m.goal:
            line += f". Goal: {tf.clip(m.goal, 160)}"
        notes = _milestone_notes(m)
        if notes:
            line += f". Notes: {notes}"
        if m.tasks:
            line += ". Tasks: " + "; ".join(
                f"{t.label()}{' (proposed)' if t.proposed else ''}{' (done)' if t.is_done else ''}" for t in m.tasks
            )
        out.append(tf.clip(line, 900))
    nxt = doc.next_milestone()
    out.append(f"Default milestone to break down (no ID given): {nxt.label if nxt else 'none (all milestones are complete or current)'}")
    if doc.decisions:
        out.append("Decisions: " + " | ".join(tf.clip(_decision_text(d), 140) for d in doc.decisions))
    if doc.rules:
        out.append("Rules: " + " | ".join(tf.clip(r, 140) for r in doc.rules))
    if doc.suggestions:
        out.append("Suggestions waiting (only with the user's OK): " + "; ".join(t.label() for t in doc.suggestions))
    out.append(f"Next free task ID: {doc.next_ids()['T']} (number new tasks upward from it)")
    if doc.warnings:
        out.extend(f"! {w}" for w in doc.warnings)
    return "\n".join(out)


_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".idea", ".vscode", ".claude", "dist", "build", ".next", "target"}
_NOT_CODE = re.compile(r"^(\.gitignore|\.gitattributes|\.DS_Store|readme(\..*)?|license(\..*)?|\.env(\..*)?|tasks\.md|\.editorconfig|\.gitkeep)$", re.I)
_MANIFESTS = (
    "package.json", "pyproject.toml", "requirements.txt", "setup.py", "Pipfile", "Cargo.toml", "go.mod",
    "Gemfile", "pom.xml", "build.gradle", "build.gradle.kts", "composer.json", "Package.swift", "pubspec.yaml",
    "mix.exs", "deno.json", "CMakeLists.txt", "Makefile", "Dockerfile", "docker-compose.yml", "fly.toml",
    "vercel.json", "netlify.toml",
)


def init_report(base: str) -> str:
    out = ["tasktrail init check (computed just now):", f"Today: {tf.today()}"]
    path = os.path.join(base, tf.FILENAME)
    if os.path.exists(path):
        out.append("TASKS.md: ALREADY EXISTS. Kickoff must not overwrite it; suggest /tasktrail:status instead.")
        return "\n".join(out)
    out.append("TASKS.md: not there yet")
    files, code_like, manifests = 0, 0, []
    for root, dirs, names in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
        for n in names:
            files += 1
            rel = os.path.relpath(os.path.join(root, n), base)
            if not _NOT_CODE.match(n):
                code_like += 1
            if n in _MANIFESTS and rel.count(os.sep) <= 2:
                manifests.append(rel)
            if files >= 5000:
                break
        if files >= 5000:
            break
    try:
        top = sorted(os.listdir(base))
    except OSError:
        top = []
    shown = [n + ("/" if os.path.isdir(os.path.join(base, n)) else "") for n in top if n not in (".DS_Store",)]
    if code_like == 0:
        out.append(f"Folder: BLANK, no code yet ({files} file(s), e.g. README/.gitignore)")
    else:
        out.append(f"Folder: HAS EXISTING CODE ({files}{'+' if files >= 5000 else ''} files outside ignored folders)")
    out.append("Top level: " + (", ".join(shown[:40]) + (" …" if len(shown) > 40 else "") if shown else "(empty)"))
    if manifests:
        out.append("Project files found: " + ", ".join(manifests[:20]))
    git_dir = os.path.join(base, ".git")
    if os.path.isdir(git_dir):
        remotes = []
        try:
            with open(os.path.join(git_dir, "config"), encoding="utf-8", errors="replace") as f:
                remotes = re.findall(r'^\s*\[remote\s+"([^"]+)"\]', f.read(), re.M)
        except OSError:
            pass
        out.append("Git: a repository" + (f", remotes: {', '.join(remotes)}" if remotes else ", no remote yet"))
    else:
        out.append("Git: not a repository yet")
    if any(n.startswith(".env") for n in top):
        out.append("A .env file exists (tasktrail didn't read it).")
    return "\n".join(out)


def main(argv: List[str]) -> int:
    cmd = "status"
    project = None
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--project" and args:
            project = args.pop(0) or None
        elif not a.startswith("-"):
            cmd = a
    if cmd == "init":
        try:
            print(init_report(project or tf.project_dir()))
        except Exception as e:
            print(f"tasktrail couldn't inspect the folder ({type(e).__name__}).")
        return 0
    path = tf.tasks_path(project)
    doc, err = tf.load(path)
    if err:
        print(err)
        return 0
    if doc is None:
        print("There's no TASKS.md in this project yet. `/tasktrail:init` starts one.")
        return 0
    try:
        if cmd == "orientation":
            print("\n".join(orientation(doc)))
        elif cmd == "start":
            print(start_report(doc))
        elif cmd == "add":
            print(add_report(doc))
        elif cmd == "breakdown":
            print(breakdown_report(doc))
        elif cmd == "board":
            import board

            print(board.board_report(os.path.dirname(path), doc))
        else:
            print(overview(doc))
    except Exception as e:  # never break a skill
        print(f"tasktrail couldn't build the overview ({type(e).__name__}: {e}).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
