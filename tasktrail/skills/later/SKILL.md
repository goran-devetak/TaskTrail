---
name: later
description: Park an idea in the Later section of TASKS.md without interrupting the current task.
disable-model-invocation: true
argument-hint: "<note>"
---

# tasktrail later

The user wants to park this note: **$ARGUMENTS**

1. If the note is empty, ask what to add and stop.
2. If it contains anything that looks like a secret (an API key, password or token), don't write it. Tell the user instead, and stop.
3. Re-read `TASKS.md`, then use the Edit tool to add `- <note>` at the end of `## Later`. If there's no `## Later` section, add it at the end of the file. Keep the user's words short; fix only obvious typos, and don't turn the note into a task.
4. Reply with one line, `Added to Later: <note>`, then carry on where things were.
