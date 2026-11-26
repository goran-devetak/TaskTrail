---
name: breakdown
description: Propose tasks for a milestone that isn't broken down yet. They're written as "(proposed)" and become real tasks only when you type "approve M#".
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

## 1. Check the milestone

- **No TASKS.md:** suggest `/tasktrail:init` and stop.
- **The milestone doesn't exist, or it's complete:** say so and stop.
- **It already has proposed tasks:** show them and ask whether to revise them. Don't add a second set.
- **It already has real tasks**, for example from `/tasktrail:add M3: …`: keep them, and propose only what's missing.
- **It's the current milestone:** it's normally broken down already. Propose only additional tasks, and only if the user asked for them.

## 2. Propose tasks

Use what the project has learned so far: the Goal, the Decisions and Rules, what earlier milestones built (read the code if that helps; read only), the milestone's own `Goal:` and notes, and any suggestions that clearly belong here. Mention those suggestions, but don't move them; that's the user's `approve T#`.

- Propose 3–8 tasks that together reach the milestone's goal. Each one should take about one work session.
- Give each one the next free T-number (counting up from the info above), a short imperative title, and a who-tag: `[claude]` for code; `[you]` for accounts, domains, API keys, payments, servers or anything needing the user's login; `[together]` for decisions.
- Add `Done when:` with 1–5 observable conditions, and `Depends on:` where it's needed. Earlier tasks in the same proposal count as dependencies.
- Include the non-code work the milestone needs, such as accounts, keys, server setup and deploys, as `[you]` tasks with `Steps for you:`. Secrets go in `.env`, never in the file.
- Every task must follow the recorded Decisions. If the milestone seems to need a different decision, say so as a question instead of planning around it.

## 3. Write them as proposals

Re-read `TASKS.md`, then use the Edit tool to add the tasks under the milestone's heading, after its `Goal:` line and any notes. Mark each one `(proposed)` at the end of its first line:

```markdown
- [ ] T8 Sign-up form [claude] (proposed)
  - Done when:
    - A visitor can create an account with email and password
- [ ] T9 Email provider account [you] (proposed)
  - Steps for you:
    1. Sign up at the email service
    2. Put the key in `.env` as `EMAIL_API_KEY` (never in this file)
```

Leave the `(not broken down yet)` note in place; `approve M#` removes it. Never remove a `(proposed)` marker yourself, because the hook blocks it.

## 4. Show them

List the proposals briefly in chat (ID, title, who-tag, dependencies). Say the user can edit or delete any of them, by hand or by asking you, and that **`approve M#` makes them real tasks**. It also makes the milestone current if it's next, which marks the finished milestone complete. If another milestone is still in progress, the approved tasks wait until that milestone is finished. Don't start any task.
