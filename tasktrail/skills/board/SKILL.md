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

Tell the user where the page is in two short lines: the `file://` link from the output above, and the one-line summary of where things stand. If the output says there's no TASKS.md, suggest `/tasktrail:init` instead.

Offer to open it in their browser (`open <file>` on macOS, `xdg-open <file>` on Linux). Run that only if they say yes. Don't change `TASKS.md` or any other file, and don't start any work.
