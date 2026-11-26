---
name: status
description: Show tasktrail progress, with milestone bars, the current task, what's waiting on you, the next task and pending suggestions.
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" *)
---

# tasktrail status

tasktrail computed this overview from `TASKS.md` just now:

```
!`"${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" status --project "${CLAUDE_PROJECT_DIR}"`
```

Show the overview to the user exactly as printed above, inside a code block. Don't recompute it, reformat it or add hype. After it, add at most one short line saying what the user could do next, using the first of these that applies:

1. The "Now" task is ready for review: "Type `done T#` if it looks good, or `not yet T#: …`".
2. The "Now" task's plan is waiting: "Type `ok plan` to let me start".
3. A task is in progress: offer to continue it.
4. Something is waiting on the user: point to the first item.
5. Nothing is in progress: offer to start the next task with `/tasktrail:start`.

Lines starting with `!` are TASKS.md warnings. Mention them, and offer to help fix them.

Don't change `TASKS.md` and don't start any work.
