---
name: later
description: Park an idea in the Later section of TASKS.md without interrupting the current task.
disable-model-invocation: true
argument-hint: "<note>"
---

# tasktrail later

The user wants to park this note: **$ARGUMENTS**

1. If the note above is empty, ask what to add and stop.
2. Re-read `TASKS.md`, then use the Edit tool to append the note as one bullet (`- <note>`) at the end of the `## Later` section. If there's no `## Later` section, add one at the end of the file. Keep the user's wording. Fix only obvious typos, and don't turn the note into a task, ID or plan.
3. If the note contains anything that looks like a secret (an API key, password or token), don't write it. Tell the user instead.
4. Reply with a single line: `Added to Later: <note>`. Then carry on exactly where things were. Don't discuss the idea, plan it, or change anything else.
