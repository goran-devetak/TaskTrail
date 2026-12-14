---
name: review
description: Claude briefly reviews the code you wrote for the current task against its goal. You fix what you want, then type "done T#".
disable-model-invocation: true
argument-hint: "[what to focus on]"
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" *), Bash(git status *), Bash(git diff *)
---

# tasktrail review

The user's focus, if they gave one: **$ARGUMENTS**

```
!`"${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" status --project "${CLAUDE_PROJECT_DIR}"`
```

Review the user's own code for the current task. **Don't change any file.** If there's no TASKS.md or no current task, review the changes anyway and skip the goal check.

1. **Find the changes:** use `git status` and `git diff`, and read new files. Without git, or if the work is already committed, ask which files to look at. Never open `.env` or other secrets files.
2. **Check each "Done when" condition** against the code. Run the project's tests if it has them. Say what you ran and what you only read.
3. **Reply briefly:**
   - **Goal:** each condition with ✓ or ✗, and why if ✗.
   - **Fix:** real problems only, most important first, at most 5. For each one: `path:line`, what goes wrong and when, and a hint toward the fix. Don't write the fix unless they ask.
   - **Nice:** one specific thing they did well, only if it's true.
   - **Worth learning:** at most one idea that would make this code better, only if there is one.

Leave out style nitpicks. If it's good, say so in one line and don't look for something to add.

End with: *"`done T#` when you're happy with it."* It's the user's call, even with open points.
