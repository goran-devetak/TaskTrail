#!/usr/bin/env python3
"""UserPromptSubmit: apply the user's confirmation messages to TASKS.md.

These run on the user's own message, so this script edits the file itself:
  done T4                    tick T4 and move its details to the log (last task: milestone review)
  not yet T4: <feedback>     back to "in progress" with the feedback
  ok plan [T4]               mark the current task's plan approved
  approve T7 [after T5 | in M3]   move a suggestion into a milestone
  reject T7                  remove a suggestion (its ID is never reused)
  approve M3                 make M3's proposed tasks real and M3 current
  done M2                    close a milestone review (e.g. the last milestone)

The message must start with the command (case doesn't matter); anything after
it reaches Claude as part of the prompt. A command that can't apply (unknown
ID, a suggestion, no plan yet, …) blocks the message and tells the user why,
so no turn is wasted.

Normally run through on_prompt.py, which then adds the context reminder.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from typing import List, Optional

sys.dont_write_bytecode = True  # keep the plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import details  # noqa: E402
import gitcommit  # noqa: E402
import progress  # noqa: E402
import settings  # noqa: E402
import tasks_file as tf  # noqa: E402
import worklog  # noqa: E402

_DONE = re.compile(r"^\s*done\s*:?\s+(T\d+)\b[\s,.:;!\-–—]*(?P<rest>.*)$", re.I | re.S)
_NOT_YET = re.compile(r"^\s*not\s+yet\s*:?\s+(T\d+)\b\s*[:,.\-–—]?\s*(?P<rest>.*)$", re.I | re.S)
_OK_PLAN = re.compile(r"^\s*ok(?:ay)?\s+plan\b(?:\s+(T\d+)\b)?[\s,.:;!\-–—]*(?P<rest>.*)$", re.I | re.S)
_DONE_M = re.compile(r"^\s*done\s*:?\s+(M\d+)\b[\s,.:;!\-–—]*(?P<rest>.*)$", re.I | re.S)
_APPROVE_M = re.compile(r"^\s*approve\s*:?\s+(M\d+)\b[\s,.:;!\-–—]*(?P<rest>.*)$", re.I | re.S)
_APPROVE_T = re.compile(r"^\s*approve\s*:?\s+(T\d+)\b(?P<rest>.*)$", re.I | re.S)
_REJECT_T = re.compile(r"^\s*reject\s*:?\s+(T\d+)\b[\s,.:;!\-–—]*(?P<rest>.*)$", re.I | re.S)
_PLACEMENT = re.compile(r"^[\s,]*(?:after\s+(T\d+)|in(?:to)?\s+(M\d+))\b", re.I)
_PATTERNS = (
    ("done milestone", _DONE_M),
    ("done", _DONE),
    ("not yet", _NOT_YET),
    ("ok plan", _OK_PLAN),
    ("approve milestone", _APPROVE_M),
    ("approve", _APPROVE_T),
    ("reject", _REJECT_T),
)


@dataclass
class Outcome:
    command: str
    block: Optional[str] = None  # shown to the user; the prompt is not sent
    notes: List[str] = field(default_factory=list)  # factual context for Claude
    user_message: Optional[str] = None  # short line for the user (systemMessage)
    doc: Optional[tf.Document] = None  # updated document to save
    changed: bool = False
    task_id: Optional[str] = None  # the task a `done T#` confirmed
    archive: Optional[tuple] = None  # (id, title, milestone, details) for the log


def match(prompt: str):
    if not isinstance(prompt, str):
        return None
    for name, rx in _PATTERNS:
        m = rx.match(prompt)
        if m:
            tid = m.group(1).upper() if m.group(1) else None
            return name, tid, (m.group("rest") or "").strip()
    return None


def _not_a_real_task(doc: tf.Document, t: tf.Task, verb: str) -> Optional[str]:
    if t.is_suggestion:
        return f"tasktrail: {t.id} is still a suggestion, so it can't be {verb} yet. Approve it first (approve {t.id})."
    if t.proposed:
        mid = t.section.mid or "its milestone"
        return f"tasktrail: {t.id} is only proposed for {mid}, so it can't be {verb} yet. Approve the milestone's tasks first (approve {mid})."
    if t.section.kind != "milestone":
        return f"tasktrail: {t.id} isn't under a milestone heading in TASKS.md, so it can't be {verb}. Move it under a milestone first."
    return None


def _next_note(doc: tf.Document) -> str:
    nxt, unmet = doc.next_task()
    ms = doc.current_milestone
    if nxt is not None and not unmet:
        return f"The next task is {nxt.label()}. tasktrail starts it only when the user says so (/tasktrail:start)."
    if nxt is not None:
        return f"The next open task is {nxt.label()}, but it waits on {', '.join(unmet)}."
    if ms is not None:
        return f"No other open task in {ms.label}."
    return "There's no current milestone."


def do_done(doc: tf.Document, tid: str, today: str) -> Outcome:
    out = Outcome("done")
    t = doc.task(tid)
    if t is None:
        out.block = f"tasktrail: there's no task {tid} in TASKS.md."
        return out
    bad = _not_a_real_task(doc, t, "marked done")
    if bad:
        out.block = bad
        return out
    if t.is_done:
        out.block = f"tasktrail: {tid} is already done."
        return out
    before = t.status or "to do"
    out.task_id = tid
    details = [d for d in tf.task_details(doc, tid) if not re.match(r"^\s*[-*+]\s+status\s*:", d, re.I)]
    out.archive = (tid, t.title, t.milestone.label if t.milestone else "", details)
    doc = tf.set_checked(doc, tid, True, today)
    doc = tf.collapse_task(doc, tid)
    t = doc.task(tid)
    ms = t.milestone
    out.notes.append(
        f"The user confirmed {t.label()} as done. tasktrail ticked it and moved its details to .tasktrail/log.md."
        + ("" if before == "ready for review" else f" Its status had been '{before}'.")
    )
    if ms is not None and ms is doc.current_milestone and ms.all_done:
        doc = tf.set_milestone_state(doc, ms.mid, "review")
        out.notes.append(
            f"That was the last open task of {ms.label}, so tasktrail marked {ms.mid} as (review). "
            "The milestone review comes next."
        )
        out.notes.append(progress.review_brief(doc, doc.milestone(ms.mid)))
        out.user_message = f"tasktrail: {tid} done. {ms.mid} is finished; milestone review next."
    else:
        out.notes.append(_next_note(doc))
        out.user_message = f"tasktrail: {tid} done."
    out.doc, out.changed = doc, True
    return out


def do_not_yet(doc: tf.Document, tid: str, feedback: str, today: str) -> Outcome:
    out = Outcome("not yet")
    t = doc.task(tid)
    if t is None:
        out.block = f"tasktrail: there's no task {tid} in TASKS.md."
        return out
    bad = _not_a_real_task(doc, t, "sent back")
    if bad:
        out.block = bad
        return out
    other = doc.current_task if doc.current_task is not None and doc.current_task.id != tid else None
    reopened = t.is_done
    if reopened:
        doc = tf.set_checked(doc, tid, False)
    doc = tf.set_status(doc, tid, "in progress")
    if feedback:
        doc = tf.add_field(doc, tid, "Feedback", feedback)
    t = doc.task(tid)
    ms = t.milestone
    if ms is not None and ms.review:
        doc = tf.set_milestone_state(doc, ms.mid, "current")
    msg = f"The user said 'not yet' for {t.label()}; tasktrail set it back to 'in progress'"
    msg += " (it had been ticked done; the tick is removed)." if reopened else "."
    out.notes.append(msg)
    if reopened and t.plan is None:
        out.notes.append(
            f"Its earlier 'Done when' and plan are archived in .tasktrail/log.md under {tid}. "
            "They go back under the task (or a new plan is written), and code waits for `ok plan` again."
        )
    if feedback:
        out.notes.append(f"Their feedback, now recorded under {tid}: “{tf.clip(feedback, 400)}”.")
        out.notes.append(
            "Work continues on this feedback within the approved plan; if it needs a different approach, "
            "the plan change goes to the user first."
        )
    else:
        out.notes.append("No feedback came with it, so the first step is asking the user what's missing.")
    if other is not None:
        out.notes.append(
            f"{other.label()} also has status '{other.status}'. Only one task is worked on at a time, "
            "so the user picks which one continues."
        )
    out.user_message = f"tasktrail: {tid} is back in progress."
    out.doc, out.changed = doc, True
    return out


def do_ok_plan(doc: tf.Document, tid: Optional[str]) -> Outcome:
    out = Outcome("ok plan")
    if tid:
        t = doc.task(tid)
        if t is None:
            out.block = f"tasktrail: there's no task {tid} in TASKS.md."
            return out
        bad = _not_a_real_task(doc, t, "planned")
        if bad:
            out.block = bad
            return out
    else:
        t = doc.current_task
        if t is None:
            out.block = "tasktrail: no task is in progress, so there's no plan to approve. Start one with /tasktrail:start."
            return out
        tid = t.id
    if t.plan is None:
        out.block = f"tasktrail: {tid} has no plan in TASKS.md yet. Claude writes it under the task first."
        return out
    if t.plan_approved:
        out.notes.append(f"{tid}'s plan was already approved; nothing changed.")
        out.doc = doc
        return out
    doc = tf.approve_plan(doc, tid)
    if doc.task(tid).status is None:
        doc = tf.set_status(doc, tid, "in progress")
    t = doc.task(tid)
    out.notes.append(
        f"The user approved the plan for {t.label()} (tasktrail marked it 'Plan (approved)'). "
        f"Implementation can start now, following the plan step by step and staying within {tid}."
    )
    out.user_message = f"tasktrail: plan for {tid} approved."
    out.doc, out.changed = doc, True
    return out


def _milestone_hint(doc: tf.Document, t: tf.Task) -> Optional[str]:
    """A milestone named in a suggestion ('(M2)' or '… for M2'), if it exists and isn't complete."""
    texts = [t.marker("for") or "", t.body] + [" ".join([f.label, f.value] + f.items) for f in t.fields]
    for text in texts:
        for n in re.findall(r"\bM(\d+)\b", text):
            m = doc.milestone("M" + n)
            if m is not None and not m.complete:
                return m.mid
    return None


def do_approve_task(doc: tf.Document, tid: str, rest: str, today: str) -> Outcome:
    out = Outcome("approve")
    t = doc.task(tid)
    if t is None:
        out.block = f"tasktrail: there's no task {tid} in TASKS.md."
        return out
    if t.is_done:
        out.block = f"tasktrail: {tid} is already done."
        return out
    if t.proposed:
        mid = t.section.mid or "its milestone"
        out.block = (
            f"tasktrail: {tid} is proposed as part of {mid}'s breakdown. `approve {mid}` approves the whole set "
            "(edit or delete any proposed task you don't want in TASKS.md first)."
        )
        return out
    if not t.is_suggestion:
        where = f" in {t.section.mid}" if t.section.mid else ""
        out.block = f"tasktrail: {tid} is already a task{where}, not a suggestion waiting for approval."
        return out

    after = into = None
    text = rest
    while True:
        m = _PLACEMENT.match(text)
        if not m:
            break
        after = m.group(1).upper() if m.group(1) else after
        into = m.group(2).upper() if m.group(2) else into
        text = text[m.end():]
    if after:
        anchor = doc.task(after)
        if anchor is None or anchor.section.kind != "milestone" or anchor.proposed:
            out.block = f"tasktrail: '{after}' isn't a task in a milestone, so {tid} can't go after it."
            return out
        if into and anchor.section.mid != into:
            out.block = f"tasktrail: {after} is in {anchor.section.mid}, not {into}. Use `approve {tid} after {after}` or `approve {tid} in {into}`."
            return out
        into = anchor.section.mid
    hinted = False
    if not into:
        into = _milestone_hint(doc, t)
        hinted = into is not None
    if not into:
        cur = doc.current_milestone
        if cur is None:
            out.block = f"tasktrail: there's no current milestone, so say where {tid} goes: `approve {tid} in M#`."
            return out
        into = cur.mid
    ms = doc.milestone(into)
    if ms is None:
        out.block = f"tasktrail: there's no milestone {into} in TASKS.md."
        return out
    if ms.complete:
        out.block = f"tasktrail: {into} is already done. Pick another milestone: `approve {tid} in M#`."
        return out

    was_review = ms.review
    doc = tf.move_task(doc, tid, into, after)
    doc = tf.drop_markers(doc, tid, ("for",))
    doc = tf.drop_empty_section(doc, "suggested")
    if was_review:
        doc = tf.set_milestone_state(doc, into, "current")
    t = doc.task(tid)
    ms = doc.milestone(into)
    where = f"right after {after}" if after else ("as the suggestion named" if hinted else "at the end")
    out.notes.append(
        f"The user approved suggestion {t.label()}; tasktrail moved it into {ms.label} ({where}). It's a real task now."
    )
    if was_review:
        out.notes.append(f"{into} has an open task again, so its milestone review is paused and {into} is current.")
    elif ms is not doc.current_milestone:
        out.notes.append(f"{into} isn't the current milestone, so {tid} waits there until {into} comes up.")
    out.user_message = f"tasktrail: {tid} approved into {into}."
    out.doc, out.changed = doc, True
    return out


def do_reject(doc: tf.Document, tid: str, reason: str) -> Outcome:
    out = Outcome("reject")
    t = doc.task(tid)
    if t is None:
        out.block = f"tasktrail: there's no task {tid} in TASKS.md."
        return out
    if t.proposed:
        mid = t.section.mid or "its milestone"
        out.block = (
            f"tasktrail: {tid} is part of {mid}'s proposed breakdown, not a suggestion. "
            "Delete it from TASKS.md or ask Claude to drop it from the proposal."
        )
        return out
    if not t.is_suggestion:
        out.block = f"tasktrail: {tid} is a real task, not a suggestion. `reject` only removes suggestions."
        return out
    label = t.label()
    doc = tf.set_high_water(doc)
    doc = tf.remove_task(doc, tid)
    doc = tf.drop_empty_section(doc, "suggested")
    out.notes.append(f"The user rejected suggestion {label}; tasktrail removed it from TASKS.md. {tid} won't be reused.")
    if reason:
        out.notes.append(f"Their reason: “{tf.clip(reason, 300)}”.")
    out.user_message = f"tasktrail: suggestion {tid} rejected."
    out.doc, out.changed = doc, True
    return out


def do_approve_milestone(doc: tf.Document, mid: str, today: str) -> Outcome:
    out = Outcome("approve milestone")
    ms = doc.milestone(mid)
    if ms is None:
        out.block = f"tasktrail: there's no milestone {mid} in TASKS.md."
        return out
    if ms.complete:
        out.block = f"tasktrail: {mid} is already done."
        return out
    proposed =[t.id for t in ms.proposed_tasks if t.id]
    unnumbered = [t for t in ms.proposed_tasks if not t.id]
    if unnumbered:
        out.block = f"tasktrail: some proposed tasks in {mid} have no ID yet. Give them T-numbers first (Claude can do that)."
        return out
    cur = doc.current_milestone
    if not proposed and not ms.real_tasks:
        out.block = f"tasktrail: {mid} has no proposed tasks yet. `/tasktrail:breakdown {mid}` proposes some."
        return out
    if not proposed and cur is ms:
        out.block = f"tasktrail: {mid} is already the current milestone and has no proposed tasks waiting."
        return out

    for tid in proposed:
        doc = tf.set_proposed(doc, tid, False)
    doc = tf.clear_not_broken_down(doc, mid)
    cur = doc.milestone(cur.mid) if cur is not None else None
    if proposed:
        out.notes.append(f"The user approved the proposed tasks of {ms.label} ({', '.join(proposed)}); they're real tasks now.")

    if cur is None or cur.mid == mid or cur.review or cur.all_done:
        if cur is not None and cur.mid != mid:
            doc = tf.set_milestone_state(doc, cur.mid, "complete")
            out.notes.append(f"{cur.label} is now marked done.")
        doc = tf.set_milestone_state(doc, mid, "current")
        out.notes.append(f"{doc.milestone(mid).label} is now the current milestone.")
        out.notes.append(_next_note(doc))
        out.user_message = f"tasktrail: {mid} approved and now current."
    else:
        open_ids = ", ".join(t.id or "?" for t in doc.open_tasks(cur))
        out.notes.append(
            f"{cur.label} is still the current milestone (open: {open_ids}), so {mid} waits. "
            f"Once {cur.mid} is finished and reviewed, `approve {mid}` makes it current."
        )
        out.user_message = f"tasktrail: {mid}'s tasks approved; {cur.mid} stays current."
    out.doc, out.changed = doc, True
    return out


def do_done_milestone(doc: tf.Document, mid: str, today: str) -> Outcome:
    out = Outcome("done milestone")
    ms = doc.milestone(mid)
    if ms is None:
        out.block = f"tasktrail: there's no milestone {mid} in TASKS.md."
        return out
    if ms.complete:
        out.block = f"tasktrail: {mid} is already done."
        return out
    open_ =doc.open_tasks(ms)
    if open_:
        ids = ", ".join(t.id or "?" for t in open_)
        out.block = f"tasktrail: {mid} still has open tasks ({ids}). Confirm them with `done T#` first, or move them to another milestone."
        return out
    if not ms.real_tasks:
        out.block = f"tasktrail: {mid} has no tasks, so there's nothing to close. Remove the milestone from TASKS.md if it isn't needed."
        return out
    doc = tf.set_milestone_state(doc, mid, "complete")
    out.notes.append(f"The user closed {ms.label}: tasktrail marked it done.")
    if ms.proposed_tasks:
        out.notes.append(
            f"Its proposed tasks ({', '.join(t.id or '?' for t in ms.proposed_tasks)}) were never approved and stay as proposals."
        )
    nxt = doc.next_milestone()
    if nxt is None:
        out.notes.append("That was the last milestone: every milestone is done.")
    elif nxt.proposed_tasks:
        out.notes.append(
            f"There's no current milestone now. Next is {nxt.label}: {len(nxt.proposed_tasks)} proposed tasks wait for `approve {nxt.mid}`."
        )
    elif nxt.real_tasks:
        out.notes.append(f"There's no current milestone now. Next is {nxt.label}; `approve {nxt.mid}` makes it current.")
    else:
        out.notes.append(
            f"There's no current milestone now. Next is {nxt.label}, not broken down yet: "
            f"`/tasktrail:breakdown {nxt.mid}` proposes tasks, then `approve {nxt.mid}` starts it."
        )
    out.user_message = f"tasktrail: {mid} done."
    out.doc, out.changed = doc, True
    return out


def process(prompt: str, doc: Optional[tf.Document], today: str) -> Optional[Outcome]:
    """Returns None if the prompt isn't a confirmation."""
    m = match(prompt)
    if m is None:
        return None
    name, tid, rest = m
    if doc is None:
        return Outcome(name, block="tasktrail: there's no TASKS.md in this project yet. `/tasktrail:init` starts one.")
    if doc.lossy:
        return Outcome(name, block="tasktrail: TASKS.md isn't valid UTF-8, so tasktrail won't change it. Fix the file and try again.")
    try:
        if name == "done":
            return do_done(doc, tid, today)
        if name == "not yet":
            return do_not_yet(doc, tid, rest, today)
        if name == "ok plan":
            return do_ok_plan(doc, tid)
        if name == "approve":
            return do_approve_task(doc, tid, rest, today)
        if name == "reject":
            return do_reject(doc, tid, rest)
        if name == "approve milestone":
            return do_approve_milestone(doc, tid, today)
        return do_done_milestone(doc, tid, today)
    except tf.EditError as e:
        return Outcome(name, block=f"tasktrail couldn't apply '{name}': {e}.")


def run(data: dict) -> Optional[Outcome]:
    """Load, process and save. Used by on_prompt.py."""
    prompt = data.get("prompt") or ""
    if match(prompt) is None:
        return None
    project = tf.project_dir(data)
    path = tf.tasks_path(project)
    doc, err = tf.load(path)
    if err:
        return Outcome("error", block=err)
    today = tf.today()
    out = process(prompt, doc, today)
    if out is not None and out.changed and out.doc is not None and out.block is None:
        if out.doc.high_water and out.command != "reject":
            out.doc = tf.set_high_water(out.doc)
        out.doc = tf.drop_generated_block(out.doc)
        if out.archive:
            # Into the log first: if saving TASKS.md failed, the details would otherwise be lost.
            tid, title, milestone, lines = out.archive
            worklog.archive(project, tid, title, today, milestone, details.archive_lines(project, tid) + lines)
        tf.save(path, out.doc)
        if out.archive:
            details.remove(project, out.archive[0])
        if out.command == "done" and out.task_id and settings.get(project, "commit_per_task"):
            t = out.doc.task(out.task_id)
            if t is not None:
                result = gitcommit.commit_task(project, t, today)
                out.notes.append(result.note)
                if out.user_message:
                    out.user_message += f" ({result.short})"
        out.notes.append("TASKS.md was just updated by tasktrail, so any earlier read of it is out of date.")
    return out


def main() -> int:
    data = tf.read_hook_input()
    try:
        out = run(data)
    except Exception as e:
        print(f"tasktrail couldn't handle that confirmation ({type(e).__name__}); TASKS.md wasn't changed.")
        return 0
    if out is None:
        return 0
    if out.block:
        tf.emit({"decision": "block", "reason": out.block})
        return 0
    payload = {
        "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "\n".join(out.notes)}
    }
    if out.user_message:
        payload["systemMessage"] = out.user_message
    tf.emit(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
