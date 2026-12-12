---
name: start
description: Make a task current (by default the next one), write its "Done when" and a short plan, and wait for "ok plan" before writing code. Refuses tasks whose dependencies aren't done.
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

Follow the check above, and don't second-guess its dependency logic. Answer in as few lines as possible.

## 1. Can it start?

- **No TASKS.md:** suggest `/tasktrail:init` and stop.
- **No current milestone:** say what's next from the check (`approve M3` or `/tasktrail:breakdown M3`) and stop.
- **Unknown ID, or the task is already done:** say so and stop.
- **"BLOCKED by …":** refuse in one line that names each blocker and its state, for example *"T6 waits on T4 (in progress) and T5 (to do, [you])."* Then stop.
- **A suggestion, a proposed task, or a task in another milestone:** say what approval it needs (`approve T#` or `approve M#`), or ask whether to start it anyway. Stop.
- **No default task can start:** say why in one line and stop.
- **Another task is current:**
  - If it's `ready for review`, the user confirms it first (`done T#` or `not yet T#: …`). Say so and stop.
  - If it's `in progress`, ask whether to pause it. Pausing removes its `Status:` line and keeps its plan. Continue only if they say yes.
- **It's already the current task:** continue from where it stands. If its plan isn't approved yet, show the plan and ask for `ok plan`.

## 2. Make it current

Re-read `TASKS.md`, then use the Edit tool to add only the status under the task:

```markdown
- [ ] T4 Post a recipe form
  - Status: in progress
```

Write 1–5 observable "Done when" conditions to `.tasktrail/tasks/T4.md` (use the task's real ID; keep any conditions already there):

```markdown
# T4 Post a recipe form

Done when:
- A recipe with title, ingredients and steps can be saved
- Empty title shows an error
```

If the task would need more than 5 conditions, propose splitting it instead.

## 3. Then, depending on the who-tag

- **No tag (or `[claude]`):** read code as needed, but don't change anything yet. Add a `Files:` line to `.tasktrail/tasks/T#.md` (paths, folders like `src/api/`, or globs like `src/**/*.test.js`), and `- Plan:` with 3–7 numbered steps under the task in `TASKS.md`. Each step names what it touches and stays inside the task. Follow the Rules and Decisions, and if there's a real choice, show the options instead of picking one. Show the conditions and the plan in chat, and end with *"`ok plan` to approve, or tell me what to change."* **Then stop** until tasktrail reports that the user typed `ok plan`.
- **`[you]`:** never do the task yourself. Add `- Steps for you:` as a short checklist, with links to the official docs if you know them. Say where a secret goes, and never ask for its value. Say in one line what you'll check afterwards. When the user says they're done, run the safe checks from the tasktrail:workflow skill, report what you found, and ask for `done T#`.
- **`[together]`:** show 2–3 options, each with a one-line trade-off, plus a recommendation, and wait. Record the user's choice under `## Decisions` as `- D# Topic: choice`. If code follows, plan it and wait for `ok plan`.
