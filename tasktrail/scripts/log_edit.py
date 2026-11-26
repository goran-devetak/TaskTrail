#!/usr/bin/env python3
"""PostToolUse (Edit / Write / MultiEdit / NotebookEdit): the work log.

Records each file Claude changed under the current task in
.tasktrail/log.md (or under "Outside any task" when no task is current
or the edit belongs to a `quick:` message, which is outside the plan). TASKS.md and tasktrail's own files
aren't logged. Does nothing in projects without a TASKS.md. Never blocks.

v3 drift warning: when the current task lists `Files:` and Claude edits a
file outside that list, the log line is marked and both Claude and the user
get a short note (once per file and task).
"""
from __future__ import annotations

import datetime
import os
import sys

sys.dont_write_bytecode = True  # keep the plugin folder free of __pycache__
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
        if settings.load_state(data.get("session_id")).get("quick"):
            cur = None  # a `quick:` request is outside the plan, so it isn't part of the task
        expected = cur.expected_files if cur else []
        outside = bool(expected) and not tf.matches_expected(shown, expected)
        warn = worklog.record(project, cur.id if cur else None, cur.title if cur else "", shown, created, stamp(), outside)
        if warn:
            tf.emit(
                {
                    "systemMessage": f"tasktrail: {shown} isn't in {cur.id}'s Files list.",
                    "hookSpecificOutput": {
                        "hookEventName": "PostToolUse",
                        "additionalContext": (
                            f"tasktrail drift note: {shown} is outside the files {cur.id} expects "
                            f"({', '.join(expected[:8])}). If the change belongs to {cur.id}, it goes in the review "
                            "summary with a reason. If it doesn't, it's a tiny fix to mention or something to "
                            "suggest instead. Claude says which in one line."
                        ),
                    },
                }
            )
    except Exception as e:
        sys.stderr.write(f"tasktrail couldn't update the work log ({type(e).__name__}: {e}).\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
