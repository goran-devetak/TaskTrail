#!/usr/bin/env python3
"""Stop: remind Claude once when a task became "ready for review" without a review summary.

The check only runs in the turn where the current task changed to
"ready for review" (on_prompt.py records the task's status when the turn
starts). If Claude's last reply has no review summary ("What changed" and
"How to test"), the stop is blocked once with a reminder. When
`stop_hook_active` is true (Claude is already continuing because of a Stop
hook), it never blocks, so it can't loop.
"""
from __future__ import annotations

import os
import re
import sys

sys.dont_write_bytecode = True  # keep the plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings  # noqa: E402
import tasks_file as tf  # noqa: E402
import worklog  # noqa: E402

_CHANGED = re.compile(r"what changed|what i changed|changes made|files changed|what was changed", re.I)
_TESTING = re.compile(r"how to test|to test it|testing steps|test it yourself|how you can test", re.I)


def has_summary(text: str) -> bool:
    return bool(text) and bool(_CHANGED.search(text)) and bool(_TESTING.search(text))


def reminder(project: str, t: tf.Task) -> str:
    files = worklog.files_for(project, t.id)
    listed = f" The work log has these files for {t.id}: {', '.join(files[:15])}." if files else ""
    drift = worklog.drift_for(project, t.id)
    if drift:
        listed += f" These were outside its Files list, so each needs a reason: {', '.join(drift[:10])}."
    quiz = ""
    if settings.get(project, "understanding_check"):
        quiz = " End with one or two short questions that check the user understands the change."
    return (
        f"tasktrail: {t.label()} is now 'ready for review', but this reply has no review summary. "
        "Give it now, briefly: **What changed** (each file with a one-line reason), **How to test it** "
        "(numbered steps the user can follow), and **Uncertain or left out**." + listed + quiz +
        f" Finish with: type `done {t.id}` if it looks good, or `not yet {t.id}: <what's missing>`."
    )


def main() -> int:
    data = tf.read_hook_input()
    if data.get("stop_hook_active"):
        return 0
    try:
        project = tf.project_dir(data)
        doc, err = tf.load(tf.tasks_path(project))
        if doc is None:
            return 0
        cur = doc.current_task
        if cur is None or cur.status != "ready for review" or not cur.id:
            return 0
        state = settings.load_state(data.get("session_id"))
        started = (state.get("turn_start") or {}).get(cur.id)
        if started == "ready for review":
            return 0  # it was already waiting for review when this turn began
        if has_summary(data.get("last_assistant_message") or ""):
            return 0
        tf.emit({"decision": "block", "reason": reminder(project, cur)})
    except Exception as e:
        sys.stderr.write(f"tasktrail review check skipped ({type(e).__name__}: {e}).\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
