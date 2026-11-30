---
name: status
description: Show tasktrail progress, with milestone bars, the current task, the next task, what's waiting on you and pending suggestions.
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" *)
---

# tasktrail status

tasktrail computed this overview from `TASKS.md` just now:

```
!`"${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" status --project "${CLAUDE_PROJECT_DIR}"`
```

Show it exactly as printed, in a code block. After it, add at most one short line with the next step, using the first of these that applies:

1. The current task is ready for review: "`done T#` or `not yet T#: …`".
2. Its plan is waiting: "`ok plan` to let me start".
3. A task is in progress: offer to continue it.
4. Something is waiting on the user: point to it.
5. Nothing is in progress: offer `/tasktrail:start`.

Lines starting with `!` are problems in TASKS.md. Mention them in one line and offer to fix them. Don't change any file.
