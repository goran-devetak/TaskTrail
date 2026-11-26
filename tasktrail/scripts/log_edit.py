#!/usr/bin/env python3
"""PostToolUse (Edit / Write / MultiEdit / NotebookEdit): the work log.

Records each file Claude changed under the current task in
.tasktrail/log.md (or under "Outside any task" when no task is current,
for example during a `quick:` message). TASKS.md and tasktrail's own files
aren't logged. Does nothing in projects without a TASKS.md. Never blocks.
"""
from __future__ import annotations

import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings  # noqa: E402
import tasks_file as tf  # noqa: E402
import worklog  # noqa: E402


def stamp() -> str:
    day = tf.today()
    return f"{day} {datetime.datetime.now().strftime('%H:%M')}"


def display_path(path: str, project: str) -> str:
    ap, pr = os.path.realpath(path), os.path.realpath(project)
    if ap.startswith(pr + os.sep):
        return os.path.relpath(ap, pr)
    return path


def main() -> int:
    data = tf.read_hook_input()
    ti = data.get("tool_input") or {}
    if not isinstance(ti, dict):
        return 0
    path = ti.get("file_path") or ti.get("notebook_path")
    if not path:
        return 0
    try:
        project = tf.project_dir(data)
        shown = display_path(str(path), project)
        if os.path.basename(shown).lower() == "tasks.md" or shown.split(os.sep)[0] == settings.DIRNAME:
            return 0
        doc, err = tf.load(tf.tasks_path(project))
        if doc is None:
            return 0
        resp = data.get("tool_response")
        created = isinstance(resp, dict) and resp.get("type") == "create"
        cur = doc.current_task
        worklog.record(project, cur.id if cur else None, cur.title if cur else "", shown, created, stamp())
    except Exception as e:
        sys.stderr.write(f"tasktrail couldn't update the work log ({type(e).__name__}: {e}).\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
