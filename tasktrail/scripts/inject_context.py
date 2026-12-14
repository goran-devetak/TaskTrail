#!/usr/bin/env python3
"""SessionStart / UserPromptSubmit: keep TASKS.md in Claude's view.

SessionStart: the short working rules, the progress overview and the
two-line orientation. UserPromptSubmit: a compact reminder built from a
fresh read of TASKS.md, so hand edits show up on the next message.

The text is written as facts rather than orders (the hooks docs warn that
imperative injected text can trip prompt-injection defenses); the full rules
live in the tasktrail:workflow skill.

UserPromptSubmit normally runs through on_prompt.py, which applies the
user's confirmations first.
"""
from __future__ import annotations

import os
import sys
from typing import List, Optional

sys.dont_write_bytecode = True  # keep the plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import progress  # noqa: E402
import settings  # noqa: E402
import tasks_file as tf  # noqa: E402

MAX_REMINDER = 2500
MAX_SESSION = 9000

RULES = """\
How work goes here (more in the tasktrail:workflow skill). The user is the developer. Claude is a small helper beside them:
1. The user writes the code. Claude changes project files only when the user asks for a specific piece.
2. When asked to write: explain the approach first, wait for their OK, write one small piece (about one function), then walk them through it.
3. When they're stuck: the concept in a few lines plus a pointer to where to look. The full solution only if they ask for it.
4. Answers are short and about their code (file:line), so they learn it and keep control. Choices are theirs; Claude gives 2–3 options.
5. One current task at a time. Ideas along the way go under `## Suggested` or `## Later` in TASKS.md as one line.
6. Only the user marks tasks done. `/tasktrail:review` checks their code first.
7. Secrets never go into TASKS.md or committed files, and their values are never printed.
The user types, and tasktrail itself applies: `done T#`, `reopen T#`, `approve T#` (optionally `after T#` / `in M#`), `reject T#`, `approve M#`, `done M#`."""


def _items(items: List[str], limit: int, each: int) -> str:
    shown = [tf.clip(i, each) for i in items[:limit]]
    more = f" (+{len(items) - limit} more)" if len(items) > limit else ""
    return " | ".join(shown) + more


def settings_facts(project: str) -> List[str]:
    warning = settings.load(project)[2]
    out = [
        "A started task's 'Done when' lives in .tasktrail/tasks/T#.md, not in TASKS.md. "
        "Finished tasks are kept in .tasktrail/log.md, which only tasktrail writes.",
    ]
    if warning:
        out.append(warning)
    return out


def reminder(doc: tf.Document) -> str:
    """Compact per-message reminder."""
    lines: List[str] = ["tasktrail (TASKS.md, re-read for this message):"]
    ms = doc.current_milestone
    cur = doc.current_task

    if ms is not None:
        in_review = ms.review or ms.all_done
        state = " (milestone review)" if in_review else ""
        lines.append(f"- Milestone: {ms.label}{state}, {ms.done_count}/{len(ms.real_tasks)} tasks done")
        if in_review:
            nxt = doc.next_milestone()
            ends = f"the user's `approve {nxt.mid}` (or `done {ms.mid}`)" if nxt else f"the user's `done {ms.mid}`"
            lines.append(
                f"- {ms.mid} is in its milestone review: recap, progress, look-ahead and proposed tasks for "
                f"{nxt.label if nxt else 'nothing (last milestone)'}. It ends with {ends}."
            )
    else:
        lines.append(f"- Milestone: none current ({progress.header(doc)}). Next: {progress.next_milestone_phrase(doc)}")

    if cur is not None:
        lines.append(f"- Current task: {cur.label()}, status: {cur.status}")
        if cur.done_when:
            lines.append(f"- Done when: {_items(cur.done_when, 6, 140)}")
        else:
            lines.append("- Done when: not written yet")
    elif ms is not None:
        lines.append("- Current task: none. Claude names the next task and asks before starting it (/tasktrail:start).")

    if ms is not None:
        lines.append(f"- Next: {progress.next_phrase(doc)}")

    if doc.decisions:
        decs = [(f"{d.id} " if d.id else "") + d.text for d in doc.decisions]
        lines.append(f"- Decisions: {_items(decs, 12, 120)}")
    if doc.rules:
        lines.append(f"- Rules: {_items(doc.rules, 8, 120)}")
    for m in doc.milestones:
        if m.proposed_tasks and not m.complete:
            ids = ", ".join(t.id or "?" for t in m.proposed_tasks)
            lines.append(f"- Proposed for {m.mid}, waiting for the user's `approve {m.mid}`: {ids}")
    sug = doc.suggestions
    if sug:
        lines.append(f"- Suggestions waiting for the user: {', '.join(t.id or '?' for t in sug)}")
    ids = doc.next_ids()
    lines.append(f"- Next free IDs: {ids['T']}, {ids['M']}")
    for w in doc.warnings[:4]:
        lines.append(f"- TASKS.md warning: {w}")

    lines.append("- The user writes the code. Claude explains, hints and reviews, and writes a piece only when asked to.")

    text = "\n".join(lines)
    if len(text) > MAX_REMINDER:
        text = text[: MAX_REMINDER - 40].rstrip() + "\n- (reminder shortened; see TASKS.md)"
    return text


def session_context(doc: tf.Document, source: str, project: Optional[str] = None) -> str:
    parts = ["tasktrail is active: the plan is TASKS.md at the project root.", "", RULES]
    if project:
        parts += settings_facts(project)
    parts += ["", "Progress overview (/tasktrail:status):", progress.overview(doc)]
    if source != "compact":
        parts += ["", "The user already saw this orientation, so the first reply doesn't repeat it:"]
        parts += list(progress.orientation(doc))
    text = "\n".join(parts)
    return text if len(text) <= MAX_SESSION else text[: MAX_SESSION - 30] + "\n(shortened; see TASKS.md)"


def session_output(data: dict) -> Optional[dict]:
    source = str(data.get("source") or "startup")
    path = tf.tasks_path(tf.project_dir(data))
    doc, err = tf.load(path)
    if err:
        return {"systemMessage": err, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": err}}
    if doc is None:
        note = "tasktrail is installed, but this project has no TASKS.md yet. `/tasktrail:init` starts one."
        return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": note}}
    project = tf.project_dir(data)
    out = {
        "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": session_context(doc, source, project)}
    }
    if source != "compact":
        out["systemMessage"] = "\n".join(progress.orientation(doc))
    return out


def prompt_output(data: dict, notes: Optional[List[str]] = None) -> Optional[dict]:
    path = tf.tasks_path(tf.project_dir(data))
    doc, err = tf.load(path)
    parts: List[str] = []
    if notes:
        parts.append("tasktrail just applied the user's confirmation:")
        parts.extend(f"- {n}" for n in notes)
        parts.append("")
    if err:
        parts.append(err)
    elif doc is not None:
        parts.append(reminder(doc))
    if not parts:
        return None
    return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n".join(parts).strip()}}


def main() -> int:
    data = tf.read_hook_input()
    event = data.get("hook_event_name") or ("SessionStart" if "source" in data else "UserPromptSubmit")
    try:
        out = session_output(data) if event == "SessionStart" else prompt_output(data)
    except Exception as e:
        print(f"tasktrail couldn't build its context ({type(e).__name__}); TASKS.md is unchanged.")
        return 0
    if out:
        tf.emit(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
