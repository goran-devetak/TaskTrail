---
name: start
description: Start a task (by default the next one). Claude sets a clear goal for it and points you to where to begin. You write the code.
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

Trust this check. The user writes the code, so don't write any, and don't change their files.

## 1. Can it start?

If not, say why in one line and stop:

- **No TASKS.md:** suggest `/tasktrail:init`.
- **No current milestone:** say what's next from the check.
- **Unknown ID, already done, or "BLOCKED by …":** name the reason or the blockers.
- **A suggestion, a proposed task, or another milestone's task:** say what approval it needs (`approve T#` or `approve M#`).
- **Another task is in progress:** ask whether to pause it. Pausing removes its `Status:` line.

If it's already the current task and has its "Done when", skip to step 3.

## 2. Make it current

Use the Edit tool to add only the status under the task in `TASKS.md`:

```markdown
- [ ] T4 Post a recipe form
  - Status: in progress
```

Write its goal to `.tasktrail/tasks/T4.md` (with the task's real ID; keep conditions that are already there):

```markdown
# T4 Post a recipe form

Done when:
- A recipe with title, ingredients and steps can be saved
- Empty title shows an error
```

Use 1–4 conditions the user can check themselves. If it needs more, propose splitting the task.

## 3. Send them off

Read the code you need, then reply in at most 10 short lines:

- **Goal:** the conditions.
- **Worth knowing:** the one to three concepts this task uses, one line each. Offer to explain any of them.
- **Start here:** the file or place to begin (`path:line`), and the first small step. Describe it in words, not code.

For accounts, keys, payments and logins, give a short checklist with links to the official docs instead. Say where a secret goes, and never ask for its value.

End with: *"Ask me anything along the way. `/tasktrail:review` when you want me to look."* Then stop.
