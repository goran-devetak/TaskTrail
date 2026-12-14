---
name: breakdown
description: Propose tasks for a milestone that isn't broken down yet. They're written as one-line "(proposed)" tasks and become real only when you type "approve M#".
disable-model-invocation: true
argument-hint: "<M#>"
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" *)
---

# tasktrail breakdown

Milestone to break down: **$ARGUMENTS** (if this is empty, use the default below)

tasktrail read `TASKS.md` just now:

```
!`"${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" breakdown --project "${CLAUDE_PROJECT_DIR}"`
```

1. **Check the milestone:**
   - **No TASKS.md:** suggest `/tasktrail:init` and stop.
   - **The milestone doesn't exist, or it's done:** say so and stop.
   - **It already has proposed tasks:** show them and ask whether to revise them. Don't add a second set.
   - **It already has real tasks:** keep them, and propose only what's missing.
   - **It's the current milestone:** propose extra tasks only if the user asked for them.
2. **Propose 3–8 tasks** that together reach the milestone's goal, each about one work session. Use what the project has learned: the goal, the Rules, and the code so far (read it, but don't change anything). Keep to the stack already in use; if the milestone seems to need a different one, ask instead. Give accounts, keys, servers and deploys their own tasks, without tags. Mention any suggestions that belong here, but don't move them, because that's the user's `approve T#`.
3. **Write them:** re-read `TASKS.md`, then use the Edit tool to add them under the milestone's goal line, one line each, ending in `(proposed)`:

   ```markdown
   ## M3 User accounts
   People can sign up and only edit their own recipes.
   - [ ] T8 Sign-up form (proposed)
   - [ ] T9 Email provider account (proposed)
   - [ ] T10 Only owners can edit recipes (after T8) (proposed)
   ```

   Never remove a `(proposed)` marker. The hook blocks it.
4. **Show them:** list the tasks in chat and say: *"Edit anything you like. `approve M3` makes them real (and starts M3 if it's next)."* Don't start any task.
