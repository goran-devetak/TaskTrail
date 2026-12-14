#!/usr/bin/env python3
"""The log: .tasktrail/log.md, the history TASKS.md doesn't keep.

One section per finished task, with the date and what was under it:

  ## T4 Post a recipe form

  Done 2026-11-30 (M2 Recipes)
  - Done when:
    - A recipe can be saved

Written only by tasktrail's hooks; the guard keeps Claude from editing it.
"""
from __future__ import annotations

import os
import re
from typing import Dict, List

try:
    import fcntl
except ImportError:  # Windows: no locking, best effort
    fcntl = None

import settings

HEADER = [
    "# tasktrail log",
    "",
    "Written by tasktrail: the tasks you finished, and what each one had to do.",
    "",
]
_DONE = re.compile(r"^Done (\d{4}-\d{2}-\d{2})\b")
_TASK_HEADING = re.compile(r"^## (T\d+)\b")


def _section_title(task_id: str, title: str) -> str:
    return f"{task_id} {title}".strip()


def _find_section(lines: List[str], heading: str, task_id: str) -> int:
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


def history(project: str) -> Dict[str, str]:
    """{task id: last done date} from the log."""
    dates: Dict[str, str] = {}
    try:
        with open(settings.log_path(project), encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
    except OSError:
        return dates
    tid = None
    for line in lines:
        if line.startswith("## "):
            m = _TASK_HEADING.match(line)
            tid = m.group(1) if m else None
            continue
        d = _DONE.match(line)
        if d and tid:
            dates[tid] = d.group(1)
    return dates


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

