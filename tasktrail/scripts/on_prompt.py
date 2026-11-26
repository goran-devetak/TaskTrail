#!/usr/bin/env python3
"""UserPromptSubmit entry point: handle_confirm first, then inject_context.

Claude Code runs hooks for the same event in parallel, so two separate hooks
could race (the reminder might read TASKS.md before `done T4` is written).
Running both steps in one process keeps the order.
"""
from __future__ import annotations

import os
import re
import sys

sys.dont_write_bytecode = True  # keep the plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import handle_confirm  # noqa: E402
import inject_context  # noqa: E402
import settings  # noqa: E402
import tasks_file as tf  # noqa: E402


def record_turn(data: dict) -> None:
    """Remember how this turn started: task statuses (for the Stop review check)
    and whether it's a `quick:` message (for strict plan mode)."""
    doc, err = tf.load(tf.tasks_path(tf.project_dir(data)))
    if doc is None:
        return
    statuses = {t.id: t.status for t in doc.tasks if t.id and t.status}
    quick = bool(re.match(r"^\s*quick:", data.get("prompt") or "", re.I))
    settings.save_state(data.get("session_id"), {"turn_start": statuses, "quick": quick})


def main() -> int:
    data = tf.read_hook_input()
    notes = None
    user_message = None
    try:
        outcome = handle_confirm.run(data)
    except Exception as e:
        outcome = None
        notes = [f"tasktrail couldn't apply that confirmation ({type(e).__name__}); TASKS.md wasn't changed."]
        user_message = notes[0]
    if outcome is not None:
        if outcome.block:
            tf.emit({"decision": "block", "reason": outcome.block})
            return 0
        notes = outcome.notes
        user_message = outcome.user_message
    try:
        record_turn(data)
    except Exception as e:
        sys.stderr.write(f"tasktrail couldn't record the turn state ({type(e).__name__}).\n")
    try:
        out = inject_context.prompt_output(data, notes)
    except Exception as e:
        out = {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": f"tasktrail couldn't build its reminder ({type(e).__name__}).",
            }
        }
    if out is None:
        out = {}
    if user_message:
        out["systemMessage"] = user_message
    if out:
        tf.emit(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
