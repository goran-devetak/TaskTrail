# tasktrail

A Claude Code plugin for building a project one task at a time, with you in the loop. The plan lives in `TASKS.md` in your project root. Claude always has it in view and follows it: one current task, a plan you approve before any code, and a review summary when the work is done. Only you mark a task done.

Version 2. It covers the kickoff, planning milestone by milestone, and working through tasks. It also keeps a work log, shows progress at the top of `TASKS.md`, and has an optional strict plan mode.

## Requirements

- Claude Code with plugin support
- `python3` on your `PATH` (standard library only, nothing to install)

## Try it

```bash
claude plugin validate ./tasktrail
cd your-project            # a folder with a TASKS.md (see templates/TASKS.md)
claude --plugin-dir /path/to/tasktrail
```

After editing the plugin's files, run `/reload-plugins` in the session.

## Commands

| Command | What it does |
|---|---|
| `/tasktrail:init [idea]` | Kickoff: a short interview, 2–3 stack options with a recommendation, then 4–7 milestones with only M1 broken into tasks. Everything is shown as a draft first, and `TASKS.md` is written only after you say ok. Refuses if `TASKS.md` already exists. |
| `/tasktrail:breakdown <M#>` | Proposes tasks for a later milestone, marked `(proposed)`, until you type `approve M#` |
| `/tasktrail:status` | Progress overview: milestone bars, current task, what's waiting on you, next task, suggestions |
| `/tasktrail:start [T#]` | Makes a task current (default: the next one), writes a plan and waits for `ok plan`. Refuses a task whose dependencies aren't done and names what's blocking it. |
| `/tasktrail:add [M#:] <description>` | Adds your tasks (split if you list several) with who-tags and "Done when" conditions |
| `/tasktrail:later <note>` | Parks an idea under "Later" without interrupting anything |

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
| PostToolUse (Edit, Write, MultiEdit, NotebookEdit) | `log_edit.py` | Records each file Claude changes under the current task in `.tasktrail/log.md` |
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

## Settings

| Setting | Default | Effect |
|---|---|---|
| `strict_plan_mode` | `false` | Until the current task's plan is approved, Claude can't edit any file except `TASKS.md`. This includes the time when no task is in progress, and `[you]` tasks. A `quick:` message is exempt. |
| `progress_block` | `true` | Keeps the generated Progress block at the top of `TASKS.md` |
| `understanding_check` | `false` | Review summaries end with one or two short questions that check you understand the change |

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
