# tasktrail

A Claude Code plugin for building a project one task at a time, with you in the loop. The plan lives in `TASKS.md` in your project root. Claude always has it in view and follows it: one current task, a plan you approve before any code, and a review summary when the work is done. Only you mark a task done.

Version 3. It covers the kickoff, planning milestone by milestone, and working through tasks. It also keeps a work log, warns when Claude strays from a task's files, shows progress at the top of `TASKS.md` and on a local board page, and can commit each confirmed task. Strict plan mode and commit-per-task are optional.

## Requirements

- Claude Code with plugin support
- Python 3.9 or newer available as `python3` (standard library only, nothing to install)
- `git`, only if you turn on `commit_per_task`

## Install

In Claude Code:

```
/plugin marketplace add goran-devetak/TaskTrail
/plugin install tasktrail@tasktrail
```

From a terminal, run `claude plugin marketplace add goran-devetak/TaskTrail`, then `claude plugin install tasktrail@tasktrail`.

Then open your project and run `/tasktrail:init` to start a plan, or `/tasktrail:status` if the project already has a `TASKS.md`.

To try a local copy without installing, run `claude --plugin-dir ./tasktrail` from a checkout of the repo. After editing the plugin's files, run `/reload-plugins`.

## What it runs, reads and writes

- **Runs:** only the Python scripts in `scripts/`, started by Claude Code's hooks (session start, each message you send, before and after Claude's file edits and shell commands, and when Claude finishes a reply) and by the skills. It runs `git` only when `commit_per_task` is on, and then only in your project.
- **Reads:** your project's `TASKS.md` and `.tasktrail/` folder. When a hook fires, it also reads the file Claude is about to edit, so it can check the change. With `commit_per_task` on, it reads the task's changed files once, to make sure none of them looks like a secret.
- **Writes:**
  - `TASKS.md`, only when you type a confirmation such as `done T4`
  - `.tasktrail/log.md`, `.tasktrail/board.html` and `.tasktrail/.gitignore`
  - git commits, only with `commit_per_task` on
  - a small per-session state file (how the current turn started) in the plugin's data folder
- **Network:** none. It sends and fetches nothing, and the board page loads no external files.
- **Blocks:** some of Claude's tool calls, as described below. It never changes Claude's permission settings.

## Commands

| Command | What it does |
|---|---|
| `/tasktrail:init [idea]` | Kickoff: a short interview, 2–3 stack options with a recommendation, then 4–7 milestones with only M1 broken into tasks. Everything is shown as a draft first, and `TASKS.md` is written only after you say ok. Refuses if `TASKS.md` already exists. |
| `/tasktrail:breakdown <M#>` | Proposes tasks for a later milestone, marked `(proposed)`, until you type `approve M#` |
| `/tasktrail:status` | Progress overview: milestone bars, current task, what's waiting on you, next task, suggestions |
| `/tasktrail:start [T#]` | Makes a task current (default: the next one), writes a plan and waits for `ok plan`. Refuses a task whose dependencies aren't done and names what's blocking it. |
| `/tasktrail:add [M#:] <description>` | Adds your tasks (split if you list several) with who-tags and "Done when" conditions |
| `/tasktrail:later <note>` | Parks an idea under "Later" without interrupting anything |
| `/tasktrail:board` | Writes a local HTML progress page, `.tasktrail/board.html`, with milestone progress bars, what's happening now, and a timeline of finished tasks and milestones. It's kept out of git. |

## Confirmations (type these as plain messages)

| You type | Effect |
|---|---|
| `done T4` | Ticks T4 with today's date. After the last task of a milestone, the milestone is marked `(review)` and Claude runs the milestone review: a recap, progress, a check of the remaining milestones, and proposed tasks for the next one. |
| `not yet T4: <feedback>` | Puts T4 back in progress and records your feedback under it |
| `ok plan` | Approves the current task's plan, so Claude can start coding |
| `approve T7` / `approve T7 after T5` / `approve T7 in M3` | Moves a suggestion into a milestone as a real task |
| `reject T7` | Removes a suggestion; its ID is never reused |
| `approve M3` | Makes M3's proposed tasks real. If M3 is next, it becomes current and the reviewed milestone is marked complete. |
| `done M2` | Closes a milestone review without starting another milestone (for example, the last one) |
| `quick: <request>` | Handles a one-off request outside the plan's rules |

tasktrail applies these to `TASKS.md` itself. A confirmation that can't apply (for example, an unknown ID) is blocked with a short message, and the message doesn't reach Claude.

## How it works

| Hook | Script | Purpose |
|---|---|---|
| SessionStart | `inject_context.py` | Gives Claude the working rules and progress overview, and shows you a two-line orientation |
| UserPromptSubmit | `on_prompt.py` | Applies your confirmations (`handle_confirm.py`), then adds a compact reminder built from a fresh read of `TASKS.md` (`inject_context.py`). Running both in one process avoids a race, because hooks run in parallel. |
| PreToolUse (Edit, Write, MultiEdit, NotebookEdit, Bash) | `guard_done.py` | Blocks Claude from ticking tasks, completing or reviewing milestones, moving the current milestone, approving plans, moving suggestions into milestones, or removing `(proposed)`. Also blocks: secrets going into `TASKS.md`, edits to the generated Progress block or the work log, and code edits before `ok plan` in strict mode. |
| PostToolUse (Edit, Write, MultiEdit, NotebookEdit) | `log_edit.py` | Records each file Claude changes under the current task in `.tasktrail/log.md`. If the task has a `Files:` list, an edit outside it is marked, and both you and Claude get a one-line note (once per file). |
| Stop | `review_check.py` | If a reply set a task to "ready for review" without a review summary, asks Claude for one, once. It never blocks twice in a row (`stop_hook_active`). |

Planning grows as you go: only the current milestone has tasks, and the next one is broken down at the milestone review, when what you've learned can shape it. A hidden `<!-- tasktrail: last-ids … -->` comment at the end of `TASKS.md` records the highest IDs once something has been removed, so IDs are never reused.

`tasks_file.py` is the shared parser and writer. It tolerates hand-editing mistakes, never crashes a hook, and changes only the lines it must. `progress.py` builds the overview and orientation and also feeds the skills.

## Files in your project

| File | Who writes it | What it is |
|---|---|---|
| `TASKS.md` | You and Claude (within the guard's rules) | The plan |
| The Progress block at the top of `TASKS.md` | tasktrail, after each confirmation | A progress overview that also shows on GitHub. Don't edit it. |
| `.tasktrail/log.md` | tasktrail, after each edit | The work log: which files changed, per task, with times. Commit it or add it to `.gitignore`, as you prefer. |
| `.tasktrail/config.json` | You | Settings for this project (below) |
| `.tasktrail/board.html` | `/tasktrail:board` | The local progress page; `.tasktrail/.gitignore` keeps it out of git |

A task can list the files it expects to touch. Claude writes this line when it plans the task:

```markdown
- [ ] T4 Post a recipe form [claude]
  - Files: src/components/RecipeForm.jsx, src/app/api/recipes/, src/**/*.test.js
```

Entries can be paths, folders or globs. Edits outside the list show up as drift warnings, and the review summary has to explain them.

## Settings

| Setting | Default | Effect |
|---|---|---|
| `strict_plan_mode` | `false` | Until the current task's plan is approved, Claude can't edit any file except `TASKS.md`. This includes the time when no task is in progress, and `[you]` tasks. A `quick:` message is exempt. |
| `progress_block` | `true` | Keeps the generated Progress block at the top of `TASKS.md` |
| `understanding_check` | `false` | Review summaries end with one or two short questions that check you understand the change |
| `commit_per_task` | `false` | When you type `done T#`, tasktrail makes one git commit with the task title as the message. It contains the task's files from the work log, plus `TASKS.md` and the log. Anything else you've changed or staged stays as it is and is listed instead. It never commits `.env` files, and it skips the commit if a file looks like it contains a secret. Your git hooks run as usual, with a 40-second limit. |

Set them per project in `.tasktrail/config.json`, for example `{"strict_plan_mode": true}`. Claude may turn strict mode on when you ask, but only you can turn it off. For an installed plugin, `/plugin configure` sets your defaults for every project, and a project's `config.json` overrides them. Plugins loaded with `--plugin-dir` don't receive plugin settings, so use `config.json` there.

### Limits of the guard

- **File edits** are checked exactly: the proposed edit is applied in memory and compared with the current file.
- **Bash** is checked on a best-effort basis. Commands that mention `TASKS.md` and look like writes are blocked: `sed -i`, `perl -i`, redirects, `tee`, `mv`, `cp` onto it, `rm`, editors, inline interpreter code, `git checkout` and so on. This can't be perfect. A script file that writes the file, a path built from variables or globs, or other indirect routes won't be caught.
- **Strict plan mode** covers file-edit tools only. A Bash command that creates or changes files isn't blocked by it, but the instructions still forbid it.
- **The secrets check** matches common key formats (Stripe, GitHub, AWS, Slack, Google, JSON web tokens, private keys, passwords in URLs) and `NAME_KEY=value`-style assignments. A secret in an unusual format can get through. It only reports the kind of secret, never the value.
- **Claude adding tasks** isn't blocked. The hook can't tell a task you asked for with `/tasktrail:add` from one Claude adds on its own, so "Claude only suggests" is enforced by the instructions. "Only you mark done and approve" is enforced by the hook.

## Tests

```bash
cd tests && python3 -m unittest
```
