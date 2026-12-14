#!/usr/bin/env python3
"""A started task's goal (its "Done when" conditions), kept out of TASKS.md.

One file per task, written by Claude during /tasktrail:start:

  .tasktrail/tasks/T4.md

  # T4 Post a recipe form

  Done when:
  - A recipe with title, ingredients and steps can be saved
  - Empty title shows an error

On `done T4` its content is archived into .tasktrail/log.md and the file is
removed. A paused task keeps its file. Reading never raises.
"""
from __future__ import annotations

import os
import re
from typing import List

import settings

TASKS_DIR = "tasks"
MAX_BYTES = 100_000
_ID = re.compile(r"^T\d+$")
_LABEL = re.compile(r"^\s*(?:[-*+]\s+)?(?P<label>done when|files)\s*:\s*(?P<value>.*)$", re.I)
_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s*)?(?P<text>.+?)\s*$")


def path(project: str, task_id: str) -> str:
    return os.path.join(settings.tasktrail_dir(project), TASKS_DIR, f"{task_id}.md")


def parse(text: str) -> List[str]:
    """The done-when conditions. Other labeled lists (older files had "Files:") are skipped."""
    out: List[str] = []
    section = None
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        m = _LABEL.match(line)
        if m:
            section = m.group("label").lower()
            value = m.group("value").strip()
            if value and section == "done when":
                out.append(value)
            continue
        item = _ITEM.match(line)
        if item and section == "done when":
            out.append(item.group("text"))
    return out


def read(project: str, task_id: str) -> List[str]:
    if not task_id or not _ID.match(task_id):
        return []
    try:
        with open(path(project, task_id), encoding="utf-8", errors="replace") as f:
            return parse(f.read(MAX_BYTES))
    except OSError:
        return []


def archive_lines(project: str, task_id: str) -> List[str]:
    """The file's content as detail lines for the log."""
    done_when = read(project, task_id)
    return ["- Done when:"] + [f"  - {c}" for c in done_when] if done_when else []


def remove(project: str, task_id: str) -> None:
    try:
        os.remove(path(project, task_id))
    except OSError:
        pass
