#!/usr/bin/env python3
"""A started task's "Done when" and "Files", kept out of TASKS.md.

One file per task, written by Claude during /tasktrail:start:

  .tasktrail/tasks/T4.md

  # T4 Post a recipe form

  Done when:
  - A recipe with title, ingredients and steps can be saved
  - Empty title shows an error

  Files: src/components/RecipeForm.jsx, src/app/api/recipes/

On `done T4` its content is archived into .tasktrail/log.md and the file is
removed. A paused task keeps its file. Reading never raises.
"""
from __future__ import annotations

import os
import re
from typing import List, Tuple

import settings

TASKS_DIR = "tasks"
MAX_BYTES = 100_000
_ID = re.compile(r"^T\d+$")
_LABEL = re.compile(r"^\s*(?:[-*+]\s+)?(?P<label>done when|files)\s*:\s*(?P<value>.*)$", re.I)
_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s*)?(?P<text>.+?)\s*$")


def path(project: str, task_id: str) -> str:
    return os.path.join(settings.tasktrail_dir(project), TASKS_DIR, f"{task_id}.md")


def parse(text: str) -> Tuple[List[str], List[str]]:
    """(done-when conditions, file paths or globs)."""
    done_when: List[str] = []
    files: List[str] = []
    section = None
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        m = _LABEL.match(line)
        if m:
            section = m.group("label").lower()
            value = m.group("value").strip()
            if value:
                (done_when if section == "done when" else files).append(value)
            continue
        if line.startswith("#") or not line.strip():
            continue
        item = _ITEM.match(line)
        if item and section:
            (done_when if section == "done when" else files).append(item.group("text"))
    return done_when, _split_files(files)


def _split_files(items: List[str]) -> List[str]:
    out: List[str] = []
    for text in items:
        for part in re.split(r"[,;]", text):
            token = part.strip().strip("`'\"").split()
            if token:
                p = token[0].strip("`'\"")
                if p and p not in out:
                    out.append(p)
    return out


def read(project: str, task_id: str) -> Tuple[List[str], List[str]]:
    if not task_id or not _ID.match(task_id):
        return [], []
    try:
        with open(path(project, task_id), encoding="utf-8", errors="replace") as f:
            return parse(f.read(MAX_BYTES))
    except OSError:
        return [], []


def archive_lines(project: str, task_id: str) -> List[str]:
    """The file's content as detail lines for the log."""
    done_when, files = read(project, task_id)
    out: List[str] = []
    if done_when:
        out.append("- Done when:")
        out.extend(f"  - {c}" for c in done_when)
    if files:
        out.append("- Files: " + ", ".join(files))
    return out


def remove(project: str, task_id: str) -> None:
    try:
        os.remove(path(project, task_id))
    except OSError:
        pass
