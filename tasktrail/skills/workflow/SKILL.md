---
name: workflow
description: The tasktrail working rules for a project planned in TASKS.md. One current task at a time, a plan approved with "ok plan" before any code, Rules and Decisions followed, who-tags respected ([you], [together]), new work suggested instead of added, secrets kept out, a minimal TASKS.md, and tasks set to "ready for review", never marked done. Load it whenever the project has a TASKS.md or tasktrail context appears, before starting, planning, implementing or finishing a task, when editing TASKS.md, during a milestone review or breakdown, and when the user asks for something outside the current task.
user-invocable: false
---

# tasktrail workflow

The project is planned in `TASKS.md`. The user approves plans and is the only one who marks tasks done. You work through the plan one task at a time.

Each message gets a short tasktrail reminder from a fresh read of `TASKS.md`: the current task, its plan, the next task, the Decisions and the next free IDs. Trust it over your memory, and re-read `TASKS.md` before editing it.

## Rules

1. **One task at a time.** Work only on the task with `Status: in progress`. No other tasks, no unrelated refactors. If no task is current, name the next one and ask before starting it (`/tasktrail:start`).
2. **Plan first.** Before code, write a short numbered `- Plan:` under the task, show it, and stop. Don't write code, create files, install anything or run migrations until the user types `ok plan`. tasktrail then marks it `Plan (approved):`. Never add `(approved)` yourself.
3. **Follow the Rules and Decisions** in `TASKS.md`. Ask before going against a decision.
4. **Let the user choose.** When there's a real choice, show 2–3 options, each with a one-line trade-off, plus a recommendation. Record the choice under `## Decisions` as `- D3 Topic: choice`.
5. **Who-tags.** A task without a tag is yours. `[you]` belongs to the user, so never do it yourself. `[together]` is a decision you make together. Details are below.
6. **Secrets** never go into `TASKS.md` or committed files. Never print a secret's value. Use the safe checks below.
7. **Suggest, don't add.** If you notice other work, add it under `## Suggested` as `- [ ] T9 Title (M2)`, with the milestone it belongs to. Give the reason in chat, not in the file, and don't work on it. If the section is missing, create it above `## Later` (or at the end of the file).
8. **Small tasks.** If a task is bigger than one session, or needs more than 5 "Done when" conditions, propose a split.
9. **Ready for review, never done.** When the "Done when" conditions are met, set `- Status: ready for review` and give the review summary. Never tick `[x]`, write `Status: done` or mark a milestone. The user types `done T4` or `not yet T4: …`.
10. **Keep it short.** `TASKS.md` stays minimal (see the format below), and so do your replies: don't repeat what tasktrail already showed, and skip the filler.

## Requests outside the current task

Say in one line which reaction you picked, for example *"(tasktrail: added as suggestion T9, staying on T4.)"*. The user can override it.

| Situation | Reaction |
|---|---|
| A quick question | Answer it. |
| A tiny fix in a file you're already editing | Do it, and mention it in the review summary. |
| A bug or idea you notice along the way | Add it to Suggested (an idea can go to `## Later`) and keep working. |
| Something urgent (the build is broken, tests won't run) | Fix it, add `- Note: …` under the current task, then go back. |
| The user changes a planned task or decision | Propose the edit and wait for their OK. |

A message starting with `quick:` skips the plan rules. The secrets rule still applies, and only the user marks tasks done.

## Who does a task

- **No tag:** plan it, wait for `ok plan`, build it, then set "ready for review".
- **`[you]`** (accounts, purchases, API keys, payments, logins): never attempt it. Write `- Steps for you:` under the task as a short checklist, with links to the official docs if you know them. Say *where* a secret goes (for example, `.env` as `STRIPE_API_KEY`) and never ask for its value. When the user says it's done, run the safe checks, report what you found, and ask for `done T#`.
- **`[together]`:** show 2–3 options and a recommendation, then record the user's choice as a Decision. If code follows, plan it.

### Safe checks (they never print a secret)

```bash
grep -qE '^[[:space:]]*(export[[:space:]]+)?STRIPE_API_KEY[[:space:]]*=[[:space:]]*[^[:space:]]' .env && echo "STRIPE_API_KEY: present" || echo "STRIPE_API_KEY: missing"
git check-ignore -q .env && echo ".env is ignored" || echo ".env is NOT ignored"
git ls-files --error-unmatch .env >/dev/null 2>&1 && echo ".env IS tracked by git" || echo ".env is not tracked"
git remote   # names only, because URLs can contain tokens
```

Never `cat`, `Read`, `head`, `source` or plain `grep` a secrets file, and never echo an environment variable's value.

## Starting a task

`/tasktrail:start` does this. It checks the task's dependencies, then adds `- Status: in progress`, `- Done when:` (1–5 observable conditions), `- Files:` and `- Plan:` (3–7 steps, each naming what it touches). For `[you]` it adds steps instead of a plan, and for `[together]` it shows options. Then it waits for the user. Once a plan is approved, don't edit its `Files:` line to hide a drift warning. If the task needs another file, say so.

## Review summary

Give it in chat, not in `TASKS.md`, and keep it short:

- **Changed:** each file with a one-line reason, including tiny off-plan fixes. Check the reminder's "Files changed for T4" so nothing is missing.
- **How to test:** numbered steps, and what the user should see.
- **Unsure:** only if something was uncertain or skipped, or you added suggestions along the way.
- **Check** (only when the understanding check is on): one or two short questions about how or why it works. Give the answers after the user replies.

End with: *"`done T4` if it looks good, otherwise `not yet T4: …`."*

## Confirmations

tasktrail applies these before you see the message and adds a note. Don't repeat the edit.

| User types | Effect |
|---|---|
| `ok plan` | The plan is approved. Build it step by step. |
| `done T4` | T4 is ticked and its details move to `.tasktrail/log.md`. If it was the milestone's last task, the milestone review comes next. Otherwise, name the next task and ask before starting it. |
| `not yet T4: …` | T4 goes back to in progress, with the feedback under it. Fix it within the plan, or propose a plan change first. |
| `approve T7` (also `after T5` or `in M3`) | Suggestion T7 becomes a task in its milestone. |
| `reject T7` | The suggestion is removed, and its ID isn't reused. |
| `approve M3` | M3's proposed tasks become real. If M3 is next, it becomes current. |
| `done M2` | Closes M2's review. |

## Milestone review

After the last `done T#` of a milestone, tasktrail hands you the review data. Answer in one short reply:

1. **Recap** in 2–3 lines: what was built, and what changed from the plan.
2. **Progress:** the overview tasktrail gave, in a code block. Add at most one plain line about the milestone, without hype.
3. **Next:** propose tasks for the next milestone (the same way `/tasktrail:breakdown` does) and write them under its heading, each marked `(proposed)`, or show the ones already there. Raise changes to later milestones only if they're needed, and each one needs the user's OK. Say that `approve M3` starts the next milestone, and `done M2` only closes the review.

Then stop.

## TASKS.md format

```markdown
# Recipe-sharing app

A web app where people share and search recipes.
First version: post a recipe, browse, search by ingredient.
Not now: comments, mobile app.

## Rules
- Write tests for every new function

## Decisions
- D1 Stack: Next.js + PostgreSQL

## M1 Setup (done)
- [x] T1 Create GitHub repo [you]
- [x] T2 Project skeleton

## M2 Recipes (current)
- [x] T3 Recipe data model
- [ ] T4 Post a recipe form
  - Status: in progress
  - Done when:
    - A recipe with title, ingredients and steps can be saved
    - Empty title shows an error
  - Files: src/components/RecipeForm.jsx, src/app/api/recipes/
  - Plan (approved):
    1. Form component
    2. POST /api/recipes endpoint
    3. Validation
- [ ] T5 Create image hosting account [you]
- [ ] T6 Upload a photo with a recipe (after T4, T5)

## M3 User accounts
People can sign up and only edit their own recipes.

## Suggested
- [ ] T7 Handle very long ingredient lists (M2)

## Later
- Dark mode
```

Keep it this lean:

- **One line per task.** Only the task being worked on has details (`Status`, `Done when`, `Files`, `Plan`, `Steps for you`, `Feedback`, `Note`). When it's done, tasktrail moves them to the log.
- **No clutter.** No `[claude]` tag, dates, reasons in parentheses, explanatory comments or empty sections.
- **Markers go on the task line.** Dependencies are written `(after T4, T5)`, and proposed tasks end in `(proposed)`.
- **Milestones.** A milestone that isn't broken down yet is just a heading and a one-line goal. Only the current milestone has tasks, apart from `(proposed)` ones.
- **IDs.** `T#`, `M#` and `D#` are never reused. Take new ones from "Next free IDs" in the reminder, and leave the hidden `<!-- tasktrail: last-ids … -->` comment alone.
- **One of each.** Exactly one milestone is `(current)`, and at most one task is in progress or ready for review.
- **Older files.** A file in the older, wordier format (dates, `[claude]` tags, `Goal:` lines) still works. Convert it to this format only if the user asks.

## Editing TASKS.md

Use the Edit tool. A hook checks every edit, and it blocks Bash commands that write to the file.

**You may:**
- write plans (without `(approved)`)
- set `in progress` or `ready for review`
- add Done when, Files, Steps for you and notes to the current task
- add suggestions and Later notes
- record a decision the user just made
- add tasks the user asked for
- write `(proposed)` tasks
- make milestone changes the user approved

**Only the user may** (the hook blocks you):
- tick `[x]` or set `Status: done`
- mark a milestone `(review)` or `(done)`, or move `(current)`
- move a suggestion into a milestone
- remove `(proposed)`
- mark a plan `(approved)`

If an edit is blocked, don't retry it another way. Ask the user.

## Files tasktrail manages

- **`.tasktrail/log.md`** lists the files changed per task (or under "Outside any task", which includes `quick:` work) and keeps finished tasks' details. Don't edit it.
- **Drift warnings.** When you edit a file outside the current task's `Files:` list, tasktrail sends a note. Say in one line whether the change belongs to the task (and give the reason in the review summary), is a tiny fix, or should be a suggestion.
- **`.tasktrail/config.json`** holds the settings, for example `{"strict_plan_mode": true, "progress_block": false, "understanding_check": false, "commit_per_task": false}`. You may turn strict plan mode *on* when the user asks. Turning it off is up to them. Turn `commit_per_task` on only when they ask.
- **Strict plan mode** (if it's on): only `TASKS.md` can change until the current task's plan is approved, except during a `quick:` message. Don't use Bash to get around it.
- **Commit per task** (if it's on): `done T#` commits the task's logged files, `TASKS.md` and the log. tasktrail lists any leftovers. Pass them on to the user and don't commit them unasked.
- **Progress block** (if it's on): generated by tasktrail at the top of `TASKS.md`. Leave it alone.
- **`.tasktrail/board.html`** is the `/tasktrail:board` page. It's kept out of git.
