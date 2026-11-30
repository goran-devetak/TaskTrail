#!/usr/bin/env python3
"""The log: .tasktrail/log.md, the history TASKS.md doesn't keep.

One section per task: the files Claude changed, and once the user confirms
the task, the date and the details that were under it in TASKS.md:

  ## T4 Post a recipe form
  - `src/recipeForm.js` · edited · 3 changes · 2026-11-26 14:03 → 2026-11-26 14:10

  Done 2026-11-30 (M2 Recipes)
    - Done when:
      - A recipe can be saved
    - Plan (approved):
      1. Form component

Written only by tasktrail's hooks; the guard keeps Claude from editing it.
Updates take a file lock, because Claude can edit several files in parallel.
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Tuple

try:
    import fcntl
except ImportError:  # Windows: no locking, best effort
    fcntl = None

import settings

HEADER = [
    "# tasktrail log",
    "",
    "Written by tasktrail: the files changed for each task, and each finished task's details.",
    "",
]
OUTSIDE = "Outside any task"
DRIFT = "outside Files"
_LINE = re.compile(
    r"^- `(?P<path>.+?)` · (?P<kind>created|edited) · (?P<n>\d+) changes? · (?P<first>[^→·]+?)"
    r"(?: → (?P<last>[^·]+?))?(?: · (?P<drift>outside Files))?$"
)
_DONE = re.compile(r"^Done (\d{4}-\d{2}-\d{2})\b")
_FEEDBACK = re.compile(r"^\s*[-*+]\s+Feedback\b", re.I)
_TASK_HEADING = re.compile(r"^## (T\d+)\b")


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
    # New files go after the section's last file line, above any archived details.
    insert_at = s + 1
    for i in range(s + 1, e):
        if _LINE.match(lines[i]):
            insert_at = i + 1
    lines.insert(insert_at, f"- `{path}` · {'created' if created else 'edited'} · 1 change · {stamp}{tail}")
    return lines


def add_archive(lines: List[str], task_id: str, title: str, date: str, milestone: str, details: List[str]) -> List[str]:
    """Append 'Done <date>' and the task's details to its section."""
    lines = list(lines) if lines else list(HEADER)
    heading = _section_title(task_id, title)
    s = _find_section(lines, heading, task_id)
    if s < 0:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", f"## {heading}"]
        s = len(lines) - 1
    e = _section_end(lines, s)
    while e > s + 1 and not lines[e - 1].strip():
        e -= 1
    block = ["", f"Done {date}" + (f" ({milestone})" if milestone else "")]
    indents = [len(d) - len(d.lstrip()) for d in details if d.strip()]
    cut = min(indents) if indents else 0
    for d in details:
        d = d[cut:] if d.strip() else ""
        # A line starting with "#" would read as a heading and split the section.
        block.append("  " + d if d.startswith("#") else d)
    if e < len(lines):
        block.append("")
    return lines[:e] + block + lines[e:]


def archive(project: str, task_id: str, title: str, date: str, milestone: str, details: List[str]) -> None:
    _locked_update(project, lambda lines: add_archive(lines, task_id, title, date, milestone, details))


def history(project: str) -> Tuple[Dict[str, str], Dict[str, int]]:
    """({task id: last done date}, {task id: archived 'not yet' rounds}) from the log."""
    dates: Dict[str, str] = {}
    rounds: Dict[str, int] = {}
    try:
        with open(settings.log_path(project), encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
    except OSError:
        return dates, rounds
    tid = None
    for line in lines:
        m = _TASK_HEADING.match(line)
        if m:
            tid = m.group(1)
            continue
        if line.startswith("## "):
            tid = None
            continue
        if tid is None:
            continue
        d = _DONE.match(line)
        if d:
            dates[tid] = d.group(1)
        elif _FEEDBACK.match(line):
            rounds[tid] = rounds.get(tid, 0) + 1
    return dates, rounds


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
    flagged = []

    def change(lines: List[str]) -> List[str]:
        flagged.append(outside and not _flagged(lines, task_id, path))
        return update(lines, task_id, title, path, created, stamp, outside)

    _locked_update(project, change)
    return flagged[0]


def _locked_update(project: str, change) -> None:
    os.makedirs(settings.tasktrail_dir(project), exist_ok=True)
    fd = os.open(settings.log_path(project), os.O_RDWR | os.O_CREAT, 0o644)
    with os.fdopen(fd, "r+", encoding="utf-8", newline="") as f:
        if fcntl is not None:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        text = f.read()
        lines = text.split("\n") if text else []
        if lines and lines[-1] == "":
            lines.pop()
        new = change(lines)
        f.seek(0)
        f.write("\n".join(new) + "\n")
        f.truncate()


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
