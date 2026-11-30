---
name: board
description: Generate a local HTML progress page with milestone progress bars, what's happening now, and a timeline of finished tasks and milestones. It's kept out of git.
disable-model-invocation: true
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" *)
---

# tasktrail board

tasktrail generated the page just now:

```
!`"${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" board --project "${CLAUDE_PROJECT_DIR}"`
```

Reply in two lines: the `file://` link from the output, and the one-line summary of where things stand. If there's no TASKS.md, suggest `/tasktrail:init` instead. Offer to open the page (`open <file>` on macOS, `xdg-open <file>` on Linux), and run that only if the user says yes. Don't change any file.
