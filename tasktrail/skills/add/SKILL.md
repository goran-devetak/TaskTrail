---
name: add
description: Add your own task or tasks to the current milestone, or to a named one with "M3: …". Claude splits combined requests into one-line tasks with who-tags.
disable-model-invocation: true
argument-hint: "[M#:] <task description>"
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" *)
---

# tasktrail add

The user wants to add: **$ARGUMENTS**

Current state of `TASKS.md`, computed by tasktrail just now:

```
!`"${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" add --project "${CLAUDE_PROJECT_DIR}"`
```

These are the user's own tasks, so they become real tasks right away. They're not suggestions, and they're not proposed.

1. **Nothing to work with:** if there's no TASKS.md, suggest `/tasktrail:init` and stop. If the description is empty, ask what to add and stop.
2. **Where they go:** `M3: …` adds the tasks to M3, and anything else goes to the current milestone. If that milestone is done or doesn't exist, or there's no current milestone, ask where they should go.
3. **Split:** make one task for each separate piece of work, each about one work session.
4. **Write them:** re-read `TASKS.md`, then use the Edit tool to add them after the milestone's last task (or after its goal line), one line each, numbered up from the next free ID:

   ```markdown
   - [ ] T8 Login page
   - [ ] T9 Get an email API key [you]
   - [ ] T10 Password reset (after T8, T9)
   ```

   Leave code tasks untagged. Mark accounts, keys, payments and logins `[you]`, and decisions `[together]`. Add `(after …)` only when a task clearly depends on another. "Done when" and steps come when a task starts.
5. **Reply** with the new task lines and nothing else. Don't start any of them.
