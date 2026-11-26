---
name: start
description: Make a task current (by default the next one), write a short plan for it, and wait for "ok plan" before writing code. Refuses tasks whose dependencies aren't done.
disable-model-invocation: true
argument-hint: "[T#]"
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" *)
---

# tasktrail start

Requested task: **$ARGUMENTS** (if this is empty, use the default task below)

tasktrail checked `TASKS.md` just now:

```
!`"${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" start --project "${CLAUDE_PROJECT_DIR}"`
```

The check above decides whether the task can start. Follow it, and don't second-guess the dependency logic.

## 1. Can it start?

- **No TASKS.md:** suggest `/tasktrail:init` and stop.
- **No current milestone** (for example, after `done M#`): say what's next from the check, such as `approve M3` or `/tasktrail:breakdown M3`, and stop.
- **Requested ID not in the list, or already done:** say so and stop.
- **Marked "BLOCKED by …":** refuse. Name each blocking task and its state, for example *"T6 can't start yet: it waits on T4 (in progress) and T5 (to do, [you])"*. Suggest what would unblock it (for example, finishing T4 or doing T5). Stop without changing anything.
- **A suggestion, a proposed task, or a task outside the current milestone:** say what approval it needs (`approve T#` or `approve M#`), or for another milestone, ask whether the user really wants to start it now. Stop.
- **No default task can start:** explain why (everything is blocked, everything is done, or a milestone review is due) and stop.
- **Another task is current:**
  - If it's `ready for review`, the user confirms or rejects it first (`done T#` or `not yet T#: …`). Say so and stop.
  - If it's `in progress`, ask whether to pause it. Pausing removes its `Status:` line and keeps its plan. Only continue once the user says yes.
- **The requested task is already the current task:** say so, then continue it from where it stands. If its plan isn't approved yet, show the plan and ask for `ok plan`.

## 2. Make it current

Re-read `TASKS.md`, then use the Edit tool to:

1. Add `- Status: in progress` as the first line under the task.
2. If the task has no `Done when:`, add 1–5 observable conditions and tell the user you proposed them. If it would need more than 5, propose splitting the task instead.

## 3. Then, depending on the who-tag

- **`[claude]`** (or no tag): read the relevant code if needed, but don't change anything yet. Write a short numbered plan under the task as `- Plan:` (3–7 steps, each naming the files or parts it touches, all within this task). Above the plan, add `- Files:` with the files the plan expects to touch, as paths, folders (`src/api/`) or globs (`src/**/*.test.js`). tasktrail warns when an edit falls outside this list. Follow the Rules and Decisions in `TASKS.md`. If there's a real choice between approaches, present the options instead of picking one silently. Show the plan in chat and end with: *"Type `ok plan` to approve it, or tell me what to change."* **Then stop.** Don't write or edit code, create files or install anything until tasktrail reports that the user typed `ok plan`.
- **`[you]`**: never do the task yourself. Write `- Steps for you:` under the task: a short checklist with links to the official docs if you know them. Say *where* any secret goes (for example, `.env` as `X_API_KEY`) and never ask for its value. Say what you'll check afterwards without seeing secrets, such as that the variable exists in `.env`, that `.env` is gitignored, or that a git remote exists. Then wait. No plan or `ok plan` is needed. When the user says they're done, run those checks (the tasktrail:workflow skill has commands that never print values), report the results, and ask them to confirm with `done T#`.
- **`[together]`**: present 2–3 options with trade-offs (fit for this project, the user's experience, cost, learning value) and a recommendation, then wait for the user's choice. Record it under `## Decisions` as `- D# Topic: choice (YYYY-MM-DD; one-line reason)`, using the next free D-number. If implementation work follows, write a plan for it and wait for `ok plan`.
