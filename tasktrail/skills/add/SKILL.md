---
name: add
description: Add your own task or tasks to the current milestone, or to a named one with "M3: …". Claude splits combined requests and proposes who-tags and "Done when" conditions.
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

These are the user's own tasks, so they become real tasks right away. Don't put them under Suggested and don't mark them `(proposed)`.

1. **No TASKS.md yet?** Say so, suggest `/tasktrail:init`, and stop. If the description above is empty, ask what to add and stop.
2. **Target milestone.** If the description starts with a milestone ID (`M3: password reset`), add the tasks to that milestone. Otherwise add them to the current milestone. If the target milestone is complete, or doesn't exist, or there's no current milestone, ask where the tasks should go.
3. **Split.** If the description holds several separate pieces of work ("a login page and a settings page"), make one task for each. Each task should fit roughly one work session. If one item is clearly bigger than that, say so and propose a split.
4. **For each task**, propose:
   - an ID: the next free T-number from the state above, counting up
   - a short imperative title
   - a who-tag: `[claude]` for coding work; `[you]` for accounts, purchases, API keys, payments or anything needing the user's login; `[together]` for decisions
   - `Done when:` with 1–5 observable conditions (for `[you]` tasks, what you'll be able to check, such as "`.env` contains `X_API_KEY` and is gitignored")
   - `Depends on:` only when it's clearly needed, using existing IDs
   - for `[you]` tasks, a short `Steps for you:` list. Say *where* a secret goes, never its value.
5. **Write them.** Re-read `TASKS.md`, then use the Edit tool to append the tasks after the last task of the target milestone. For a milestone that isn't broken down yet, put them after its `Goal:` line and leave the `(not broken down yet)` note in place. Use this format:

   ```markdown
   - [ ] T8 Login page [claude]
     - Done when:
       - A user can log in with email and password
       - A wrong password shows an error
   ```

6. **Show the split.** List the new tasks briefly in chat (ID, title, who-tag, conditions), and say the user can correct any tag or condition. Don't start any of them, and don't change the current task.
