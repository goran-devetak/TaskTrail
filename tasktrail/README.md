# tasktrail

A Claude Code plugin for building a project one task at a time, with you in the loop. The plan lives in a short `TASKS.md` in your project root. Claude follows it: one current task, a plan you approve before any code, and a short review summary when the work is done. Only you mark a task done.

## Requirements

- Claude Code with plugin support
- Python 3.9 or newer, available as `python3` (standard library only)
- `git`, only if you turn on `commit_per_task`

## Install

```
/plugin marketplace add goran-devetak/TaskTrail
/plugin install tasktrail@tasktrail
```

Then run `/tasktrail:init` in your project, or `/tasktrail:status` if it already has a `TASKS.md`. To try a local copy, run `claude --plugin-dir ./tasktrail` (and `/reload-plugins` after editing it).

## What TASKS.md looks like

```markdown
# Recipe-sharing app

A web app where people share and search recipes.
First version: post a recipe, browse, search by ingredient.
Not now: comments, mobile app.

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
  - Plan (approved):
    1. Form component
    2. POST /api/recipes endpoint
- [ ] T5 Create image hosting account [you]
- [ ] T6 Upload a photo with a recipe (after T4, T5)

## M3 User accounts
People can sign up and only edit their own recipes.
```

- **Tasks are one line.** Only the task being worked on shows its details. When you confirm a task, its details move to `.tasktrail/log.md`.
- **Who-tags.** An untagged task is Claude's. `[you]` marks yours (accounts, keys, payments), and `[together]` marks a decision you make together.
- **Milestones.** Only the current milestone is broken into tasks. The next one is planned at the milestone review.
- **Other sections.** `## Rules`, `## Suggested` and `## Later` show up only when they have something in them.

## Commands

| Command | What it does |
|---|---|
| `/tasktrail:init [idea]` | Kickoff: a few questions, stack options, milestones and the first tasks, shown as a draft before anything is written |
| `/tasktrail:start [T#]` | Starts a task (default: the next one) with its "Done when" and a plan, then waits for `ok plan` |
| `/tasktrail:status` | Progress overview |
| `/tasktrail:add [M#:] <description>` | Adds your own tasks |
| `/tasktrail:breakdown <M#>` | Proposes tasks for a later milestone, marked `(proposed)` |
| `/tasktrail:later <note>` | Parks an idea under Later |
| `/tasktrail:board` | Writes a local HTML progress page, `.tasktrail/board.html` (kept out of git) |

## What you type

| You type | Effect |
|---|---|
| `ok plan` | Approves the current plan, so Claude can start coding |
| `done T4` | Ticks T4 and moves its details to the log. After a milestone's last task, Claude runs a short milestone review. |
| `not yet T4: <feedback>` | Sends T4 back, with your feedback under it |
| `approve T7` (also `after T5` or `in M3`) | Turns a suggestion into a task |
| `reject T7` | Removes a suggestion |
| `approve M3` | Makes M3's proposed tasks real and starts M3 if it's next |
| `done M2` | Closes a milestone review |
| `quick: <request>` | A one-off request outside the plan's rules |

tasktrail applies these to `TASKS.md` itself. If one can't apply (an unknown ID, for example), it's blocked with a one-line message.

## How it works

| Hook | Script | Purpose |
|---|---|---|
| SessionStart | `inject_context.py` | Gives Claude the rules and progress, and shows you a two-line orientation |
| UserPromptSubmit | `on_prompt.py` | Applies your confirmations, then adds a short reminder from a fresh read of `TASKS.md` |
| PreToolUse | `guard_done.py` | Stops Claude from marking things done or approved, writing secrets into `TASKS.md`, or editing the log. In strict mode, also blocks code edits before `ok plan`. |
| PostToolUse | `log_edit.py` | Records each changed file under the current task in the log, and warns when an edit falls outside the task's `Files:` list |
| Stop | `review_check.py` | Asks Claude once for a review summary if it set "ready for review" without one |

`tasks_file.py` parses and writes `TASKS.md`. It tolerates hand edits, never crashes a hook, and changes only the lines it must. Files in the older, wordier format still work.

## What it runs, reads and writes

- **Runs** only its own Python scripts, plus `git` when `commit_per_task` is on.
- **Reads** `TASKS.md`, `.tasktrail/`, and the file Claude is about to edit (to check the change).
- **Writes** `TASKS.md` (only when you type a confirmation), `.tasktrail/log.md`, `.tasktrail/board.html`, `.tasktrail/.gitignore`, and a small per-session state file in the plugin's data folder. With `commit_per_task` on, it also makes git commits.
- **Network:** none.

## Settings

Set these per project in `.tasktrail/config.json`, for example `{"strict_plan_mode": true}`. For an installed plugin, `/plugin configure` sets your defaults for every project.

| Setting | Default | Effect |
|---|---|---|
| `strict_plan_mode` | `false` | Only `TASKS.md` can change until the current plan is approved. Claude may turn this on when you ask, but only you can turn it off. |
| `progress_block` | `false` | Keeps a progress overview at the top of `TASKS.md`, so it shows on GitHub |
| `understanding_check` | `false` | Review summaries end with one or two questions about the change |
| `commit_per_task` | `false` | `done T#` commits that task's files, `TASKS.md` and the log, with the task title as the message. It never commits `.env` files, and it skips anything that looks like a secret. |

## Limits

- **File edits** are checked exactly. **Bash** commands are checked on a best-effort basis: obvious writes to `TASKS.md` are blocked, but indirect ones (a script file, paths built from variables) can get through.
- **The secrets check** matches common key formats and `NAME_KEY=value` assignments, so a secret in an unusual format can get through.
- **"Claude only suggests" is enforced by instructions.** "Only you mark done and approve" is enforced by the hook.

## Tests

```bash
cd tests && python3 -m unittest
```
