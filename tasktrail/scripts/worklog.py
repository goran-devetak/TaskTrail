#!/usr/bin/env python3
"""The work log: .tasktrail/log.md lists the files Claude changed, per task.

One section per task, one line per file:

  ## T4 Post a recipe form
  - `src/recipeForm.js` · edited · 3 changes · 2026-11-26 14:03 → 2026-11-26 14:10

Written only by tasktrail's PostToolUse hook; the guard keeps Claude from
editing it. Updates take a file lock, because Claude can edit several files
in parallel.
"""
from __future__ import annotations

import os
import re
from typing import List, Optional

try:
    import fcntl
except ImportError:  # Windows: no locking, best effort
    fcntl = None

import settings

HEADER = [
    "# tasktrail work log",
    "",
    "Files Claude changed, grouped by task. tasktrail writes this after every edit; don't edit it by hand.",
    "",
]
OUTSIDE = "Outside any task"
DRIFT = "outside Files"
_LINE = re.compile(
    r"^- `(?P<path>.+?)` · (?P<kind>created|edited) · (?P<n>\d+) changes? · (?P<first>[^→·]+?)"
    r"(?: → (?P<last>[^·]+?))?(?: · (?P<drift>outside Files))?$"
)


def _section_title(task_id: Optional[str], title: str) -> str:
    return f"{task_id} {title}".strip() if task_id else OUTSIDE


def _find_section(lines: List[str], heading: str, task_id: Optional[str]) -> int:
    for i, line in enumerate(lines):
        if not line.startswith("## "):
            continue
        h = line[3:].strip()
        if h == heading or (task_id and h.split(" ", 1)[0] == task_id):
            return i
    return -1


def _section_end(lines: List[str], start: int) -> int:
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("## "):
            return j
    return len(lines)


def update(
    lines: List[str], task_id: Optional[str], title: str, path: str, created: bool, stamp: str, outside: bool = False
) -> List[str]:
    lines = list(lines) if lines else list(HEADER)
    tail = f" · {DRIFT}" if outside else ""
    heading = _section_title(task_id, title)
    s = _find_section(lines, heading, task_id)
    if s < 0:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", f"## {heading}"]
        s = len(lines) - 1
    e = _section_end(lines, s)
    for i in range(s + 1, e):
        m = _LINE.match(lines[i])
        if m and m.group("path") == path:
            n = int(m.group("n")) + 1
            kind = m.group("kind")
            keep = tail or (f" · {DRIFT}" if m.group("drift") else "")
            lines[i] = f"- `{path}` · {kind} · {n} changes · {m.group('first').strip()} → {stamp}{keep}"
            return lines
    insert_at = e
    while insert_at > s + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    lines.insert(insert_at, f"- `{path}` · {'created' if created else 'edited'} · 1 change · {stamp}{tail}")
    return lines


def _flagged(lines: List[str], task_id: Optional[str], path: str) -> bool:
    s = _find_section(lines, _section_title(task_id, ""), task_id)
    if s < 0:
        return False
    for i in range(s + 1, _section_end(lines, s)):
        m = _LINE.match(lines[i])
        if m and m.group("path") == path:
            return bool(m.group("drift"))
    return False


def record(
    project: str, task_id: Optional[str], title: str, path: str, created: bool, stamp: str, outside: bool = False
) -> bool:
    """Log the edit. Returns True the first time a file is flagged as outside the task's Files list."""
    d = settings.tasktrail_dir(project)
    os.makedirs(d, exist_ok=True)
    p = settings.log_path(project)
    fd = os.open(p, os.O_RDWR | os.O_CREAT, 0o644)
    with os.fdopen(fd, "r+", encoding="utf-8", newline="") as f:
        if fcntl is not None:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        text = f.read()
        lines = text.split("\n") if text else []
        if lines and lines[-1] == "":
            lines.pop()
        first_flag = outside and not _flagged(lines, task_id, path)
        new = update(lines, task_id, title, path, created, stamp, outside)
        f.seek(0)
        f.write("\n".join(new) + "\n")
        f.truncate()
    return first_flag


def files_for(project: str, task_id: Optional[str]) -> List[str]:
    """Paths logged for a task (in log order)."""
    return [p for p, _ in entries_for(project, task_id)]


def drift_for(project: str, task_id: Optional[str]) -> List[str]:
    """Logged paths that were outside the task's Files list."""
    return [p for p, outside in entries_for(project, task_id) if outside]


def entries_for(project: str, task_id: Optional[str]):
    """(path, outside Files?) pairs logged for a task."""
    try:
        with open(settings.log_path(project), encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
    except OSError:
        return []
    heading = _section_title(task_id, "")
    s = _find_section(lines, heading, task_id)
    if s < 0:
        return []
    out = []
    for i in range(s + 1, _section_end(lines, s)):
        m = _LINE.match(lines[i])
        if m:
            out.append((m.group("path"), bool(m.group("drift"))))
    return out
