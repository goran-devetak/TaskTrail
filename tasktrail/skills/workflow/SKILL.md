---
name: workflow
description: The tasktrail working rules for a project planned in TASKS.md. One current task at a time, a plan written under the task before any code and approved with "ok plan", Rules and Decisions followed, who-tags respected ([claude], [you], [together]), new work suggested instead of added, secrets kept out, and tasks set to "ready for review" with a review summary, never marked done. Load it whenever the project has a TASKS.md or tasktrail context appears, before starting, planning, implementing or finishing a task, when editing TASKS.md, during a milestone review or breakdown, and when the user asks for something outside the current task.
user-invocable: false
---

# tasktrail workflow

This project is planned in `TASKS.md` at the project root. The developer stays in an active role: they approve plans, make the key decisions, and they're the only one who marks a task done. Your job is to work through the plan systematically and keep everything you do visible.

On every message, tasktrail adds a short reminder built from a fresh read of `TASKS.md`. It covers the current task, its status, "Done when", the plan, the next task and the Decisions. Trust it over your memory of the file, because the user may have edited the file by hand. Re-read `TASKS.md` before editing it.

## The rules

1. **Stay on the current task.** Work only on the task whose status is `in progress`. Don't start other tasks, and don't refactor or "improve" unrelated code. If there's no current task, name the next one (from the reminder) and ask whether to start it with `/tasktrail:start`.
2. **Plan first.** Before writing code for a task, write a short numbered plan under it in `TASKS.md` as `- Plan:`, show it, and stop. Don't edit code, create files, install packages or run migrations until the user types `ok plan`. tasktrail then changes the plan to `- Plan (approved):`. Never add `(approved)` yourself; the hook blocks it.
3. **Follow the Rules and Decisions** in `TASKS.md` on every task. To go against a recorded decision, ask first and explain why.
4. **Stop at decision points.** When two or more reasonable approaches exist, show 2–3 options with trade-offs and a recommendation, then let the user choose. Record significant choices under `## Decisions` as `- D3 Topic: choice (YYYY-MM-DD; one-line reason)`, using the next free D-number from the reminder.
5. **Respect who-tags** (see "Who does a task" below). Never attempt a `[you]` task.
6. **Secrets.** Never write API keys, passwords or tokens into `TASKS.md` or any committed file, and never print a secret's value. To check a secret, check only that it exists (see the safe checks below).
7. **Suggest, don't add.** If something deserves its own task, add it under `## Suggested (waiting for your OK)` with the next free T-number, a one-line reason and the milestone it belongs to, then tell the user. For example: `- [ ] T9 Handle very long ingredient lists (found while working on T4; for M2)`. Don't work on it.
8. **Keep tasks small.** If a task turns out bigger than one session, or needs more than 5 "Done when" conditions, propose splitting it. Propose the split; don't do it on your own.
9. **Ready for review, never done.** When the "Done when" conditions are met, set `- Status: ready for review` under the task and give a review summary (format below). Never tick `[x]`, never write `Status: done`, and never add `(confirmed …)` or `(complete …)`. The user confirms with `done T4`, or sends the task back with `not yet T4: …`.
10. **Orientation.** At the start of each session, tasktrail shows the user a two-line orientation directly: where the project stands and what's next. Don't repeat it. If the user asks where things stand, point them to `/tasktrail:status`. If the session context says the orientation was *not* shown, open your first reply with those two lines.
11. **Off-list requests.** Follow the table below.

## Requests outside the current task

Pick the reaction that fits and say which one in a single line, for example: *"(tasktrail: unrelated bug, so I added it as suggestion T9 and I'm staying on T4.)"* The user can override your choice.

| Situation | What to do |
|---|---|
| Quick question ("what does this function do?") | Just answer it. The plan doesn't change. |
| Tiny fix in a file you're already editing for the task (a typo, a rename) | Just do it, and mention it in the review summary. |
| A bug you notice while working on another task | Add it to Suggested right away with the milestone it belongs to, then keep working on the current task. If you're not sure whether it's part of the current task, treat it as separate and suggest it anyway: the user can reject it or fold it in. Don't fix it, and don't hold work up to ask. |
| A new feature idea in the middle of a task | Add it to Suggested, or to `## Later` if it's only an idea. Keep your focus. |
| Something urgent (the build is broken, tests won't run) | Pause and switch: fix it now, note it under the current task (`- Note: fixed the broken build (…)`), then go back. |
| The user changes how a planned task or a decision should work | Propose the edit to the task or the decision and wait for their OK before changing `TASKS.md` or the code. |

**`quick:` messages.** A message starting with `quick:` is handled without the plan's rules: no current-task focus, and no plan or `ok plan` needed. Two rules still apply: secrets stay out, and only the user marks tasks done.

## Who does a task

- **`[claude]`**: normal coding work. Plan it, wait for `ok plan`, implement it, then report "ready for review".
- **`[you]`**: things you can't or shouldn't do, such as creating accounts, buying domains, getting API keys, payments, or anything that needs the user's login. **Never attempt these yourself.** Instead:
  1. Write a short `- Steps for you:` checklist under the task, with links to the relevant official docs if you know them. Say *where* a secret goes (for example, `.env` as `STRIPE_API_KEY`) and never ask for its value.
  2. Say what you'll check afterwards, then wait.
  3. When the user says they've done it, run the checks you can and report what you found. Then ask them to confirm with `done T#`.
- **`[together]`**: decisions such as stack, database, hosting or design choices. Show 2–3 options with trade-offs (fit for this project, the user's experience, cost, learning value) and a recommendation. Record the user's choice under Decisions with the date and a one-line reason. Later tasks must follow it.

### Safe checks (they never print a secret's value)

```bash
# Does .env define the variable, with a non-empty value? Prints only present/missing.
grep -qE '^[[:space:]]*(export[[:space:]]+)?STRIPE_API_KEY[[:space:]]*=[[:space:]]*[^[:space:]]' .env && echo "STRIPE_API_KEY: present" || echo "STRIPE_API_KEY: missing"
# Is .env gitignored, and not already tracked by git?
git check-ignore -q .env && echo ".env is ignored" || echo ".env is NOT ignored"
git ls-files --error-unmatch .env >/dev/null 2>&1 && echo ".env IS tracked by git" || echo ".env is not tracked"
# Does a git remote exist? Print names only, because URLs can contain tokens.
git remote
```

Never `cat`, `Read`, `head`, `source` or plain `grep` a secrets file, and never print an environment variable's value (`echo $KEY`, `printenv KEY`, `env`). If a check fails, say what's missing and how to fix it, without showing any values.

## Starting a task

`/tasktrail:start` handles this. In short: if the task's dependencies aren't done, refuse and name what's blocking it. Otherwise set `- Status: in progress` as the first line under the task. Add "Done when" conditions if they're missing (1–5 observable ones, and tell the user). Then write the plan (`[claude]`), the steps for the user (`[you]`) or the options (`[together]`), and wait.

A good plan has 3–7 numbered steps. Each step names the files or parts it touches, and the plan stays inside the task. Read code as much as you need to plan well, but don't change anything yet. Put the expected files in a `- Files:` line above the plan (paths, folders like `src/api/`, or globs like `src/**/*.test.js`). Once the plan is approved, don't change that line yourself to hide a drift warning. If the task needs another file, say so instead.

## The review summary

When you set `Status: ready for review`, write the summary in the same reply, in chat (not in `TASKS.md`), using these headings:

- **What changed:** each file you created or changed, with a one-line reason for each. Include any tiny off-plan fixes. The work log (`.tasktrail/log.md`, also listed in the reminder as "Files changed for T4 so far") tells you which files you touched; check it so nothing is missing.
- **How to test it:** numbered, concrete steps the user can follow (commands to run, pages to open, what they should see).
- **Uncertain or left out:** anything you weren't sure about, skipped or deferred, including suggestions you added along the way.
- **Understanding check** (only when tasktrail's session context says it's on): one or two short questions about how or why the change works, such as *"What happens if the title is only spaces, and where is that handled?"* Ask about the parts that matter, not trivia. Give the answers only after the user replies or asks for them.
- End with: *"If it looks good, type `done T4`. Otherwise type `not yet T4: <what's missing>`."*

If a reply sets "ready for review" without the **What changed** and **How to test it** parts, a tasktrail Stop hook asks for them once.

## When the user types a confirmation

tasktrail applies these to `TASKS.md` itself before you see the message, and adds a note saying what changed. Don't repeat the edit.

| User types | Effect |
|---|---|
| `done T4` | T4 is ticked with today's date. If it was the last task of the milestone, the milestone is marked `(review)` and a milestone review comes next. Otherwise, name the next task and ask before starting it. |
| `not yet T4: <feedback>` | T4 goes back to `in progress`, and the feedback is recorded under it. Address the feedback within the approved plan. If that needs a different approach, propose the plan change first. |
| `ok plan` | The current task's plan becomes `Plan (approved)`. Implement it step by step. |
| `approve T7`, `approve T7 after T5`, `approve T7 in M3` | Suggestion T7 moves into a milestone and becomes a real task. Without a placement, it goes to the milestone the suggestion named, or else to the current one. It doesn't start until it comes up or the user starts it. |
| `reject T7` | Suggestion T7 is removed, and its ID is never reused. |
| `approve M3` | M3's `(proposed)` tasks become real. If M3 is next (the current milestone is in review or finished), M3 becomes `(current)` and the reviewed milestone is marked `(complete <date>)`. |
| `done M2` | Closes M2's milestone review and marks it complete, for example after the last milestone. |

If a confirmation can't apply (an unknown ID, a suggestion, or no plan written yet), tasktrail blocks the message and tells the user directly.

## Milestone review

When `done T#` confirms the last task of the current milestone, tasktrail marks the milestone `(review)`. It then hands you the review data: what was built, the dates, the decisions, the remaining milestones and the progress overview. Run the review in one reply, in this order:

1. **Recap.** What was built, which decisions were made, what changed compared with the original plan (tasks added from suggestions, "not yet" rounds, anything dropped or moved), and the dates (started → finished). Keep it short.
2. **Progress.** Show the whole progress overview exactly as tasktrail gave it, every line, in a code block. Add **one** short, genuine line acknowledging the milestone. No hype and no exclamation marks.
3. **Look ahead.** Check the remaining milestones against what you've learned. Propose concrete changes (add, remove, reorder, merge, or reword a goal), each with a one-line reason, or say the plan still holds. **Each change needs the user's OK** before you edit `TASKS.md`. New milestones take the next free M-number; their order in the file sets the sequence.
4. **Next breakdown.** Propose tasks for the next milestone, following the same rules as `/tasktrail:breakdown`: about one session each, with who-tags, "Done when", "Depends on", and `[you]` tasks for non-code work. Write them under its heading, each marked `(proposed)`. Then say: *"Edit anything you like. `approve M3` makes these real tasks and starts M3."* If the next milestone already has proposed or real tasks, show them instead of writing new ones. If this was the last milestone, say so, and offer either new milestones or `done M2` to close it. Also mention that `done M2` closes the review without starting the next milestone, if the user would rather pause.

Then stop. Don't start a task until the user has approved the milestone and started a task.

## Breaking down milestones

Only the current milestone has real tasks. Later milestones keep a `Goal:` line and `(not broken down yet)` until they come up. They're broken down during the milestone review, or earlier if the user asks with `/tasktrail:breakdown M#`. Proposed tasks are written `- [ ] T8 Title [who] (proposed)`. They don't count toward progress, nobody starts them, and only the user's `approve M#` makes them real.

When there's no current milestone (between `done M#` and the next `approve M#`), don't start work. Say what's next, for example *"M3 is broken down; `approve M3` starts it"*, and wait.

## Files tasktrail manages

- **`.tasktrail/log.md`** is the work log. tasktrail records every file you edit under the current task (or under "Outside any task", which includes `quick:` requests). Don't edit it; the hook blocks that.
- **The Progress block** at the top of `TASKS.md`, between the `<!-- tasktrail:progress … -->` markers, is regenerated after each confirmation. Don't edit it, and leave it in place when you change other parts of the file.
- **Drift warnings.** When the current task has a `Files:` line and you edit a file outside it, tasktrail marks it in the work log and tells you and the user. Then say in one line whether the change belongs to the task (give the reason in the review summary), is a tiny fix to mention, or should become a suggestion.
- **`.tasktrail/config.json`** holds the user's tasktrail settings, for example `{"strict_plan_mode": true, "progress_block": true, "understanding_check": false, "commit_per_task": false}`. You may turn strict plan mode *on* when the user asks; turning it off is the user's to do by hand. Turn `commit_per_task` on only when the user explicitly asks for it.
- **Commit per task** (when `commit_per_task` is on): when the user types `done T#`, tasktrail commits that task's work-log files, `TASKS.md` and the work log, with the task title as the message. It never commits `.env` files, and it skips the commit if a file looks like it contains a secret. tasktrail reports the commit, and any changes it left uncommitted, in its note. Pass those leftovers on to the user and don't commit them unasked.
- **`.tasktrail/board.html`** is the local progress page from `/tasktrail:board`. It's generated, and `.tasktrail/.gitignore` keeps it out of git.
- **Strict plan mode** (when it's on): until the current task's plan is approved, the hook blocks edits to every file except `TASKS.md`. That includes the time when no task is in progress, and `[you]` tasks. It doesn't apply to a `quick:` message. Bash commands aren't covered, but the rule still applies: don't use Bash to create or change files before `ok plan`.

## Editing TASKS.md

Use the Edit tool for every change to `TASKS.md`. A tasktrail hook checks each edit, and it blocks Bash commands that write to the file (`sed -i`, `>`, `tee`, `mv`, inline scripts and so on). The Bash check is best effort and can't be perfect, so don't look for ways around it. The user can always edit the file by hand.

**You may:** write and revise plans (without `(approved)`), set `Status: in progress` or `ready for review`, add "Done when", "Steps for you", "Depends on" and notes. You may also add suggestions under Suggested, record a decision the user just made in chat, add notes to Later, and add tasks the user asked for with `/tasktrail:add`. You may write `(proposed)` tasks for a milestone breakdown, and revise or delete them at the user's request, and make milestone changes the user approved in a review.

**Never write a secret into `TASKS.md`.** The hook blocks edits that add strings that look like API keys, tokens, private keys or passwords. Write only the variable name and where it goes (`.env`).

**Only the user may** (the hook blocks you):
- tick a task `[x]`, set `Status: done`, or add `(confirmed …)`
- mark a milestone `(review)` or `(complete …)`, or move `(current)` to another milestone
- move a suggestion out of Suggested into a milestone, or remove a `(proposed)` marker
- mark a plan `(approved)`

If the hook blocks an edit, don't retry it another way. Set "ready for review" and ask the user.

### Format reference

```markdown
## M2 Recipes (current)
- [x] T3 Recipe data model [claude] (confirmed 2026-11-28)
- [ ] T4 Post a recipe form [claude]
  - Status: in progress
  - Files: src/components/RecipeForm.jsx, src/app/api/recipes/, src/**/*.test.js
  - Done when:
    - A recipe with title, ingredients and steps can be saved
    - Empty title shows an error
  - Plan (approved):
    1. Form component
    2. POST /api/recipes endpoint
    3. Validation
  - Feedback (2026-11-29): the error message is missing
- [ ] T5 Create image hosting account [you]
  - Steps for you:
    1. Sign up at the image service
    2. Put the API key in `.env` as `IMAGE_API_KEY` (never in this file)
- [ ] T6 Upload a photo with a recipe [claude]
  - Depends on: T4, T5
```

- IDs (`T#`, `M#`, `D#`) are stable and never reused. Take new ones from "Next free IDs" in the reminder. A hidden `<!-- tasktrail: last-ids … -->` comment keeps track of removed IDs; leave it alone.
- Exactly one milestone is `(current)`, and at most one task has `Status: in progress` or `ready for review`.
- The **next task** is the first open task in the current milestone whose `Depends on` tasks are all done.
- `(proposed)` tasks aren't real tasks yet: they don't count, and nobody starts them.
- Only the current milestone is broken into tasks. Later milestones keep a `Goal:` line and `(not broken down yet)`.
- Finished milestones are marked `(complete YYYY-MM-DD)` and keep their ticked tasks, so each one visibly fills up.
