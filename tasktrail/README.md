# tasktrail

A Claude Code plugin that keeps coding fun. **You write the code** and know how all of it works. Claude is a small helper beside you: it explains, gives hints, reviews, and writes a small piece only when you ask. A short `TASKS.md` gives you clear goals and shows your progress.

## Install

You need Python 3.9 or newer, available as `python3`.

```
/plugin marketplace add goran-devetak/TaskTrail
/plugin install tasktrail@tasktrail
```

To try a local copy, run `claude --plugin-dir ./tasktrail` (and `/reload-plugins` after editing it).

## How you work with it

1. **`/tasktrail:init`** turns your idea into milestones and small tasks.
2. **`/tasktrail:start`** gives you the next task's goal, the concepts worth knowing, and where to begin.
3. **You code.** Ask anything. If you're stuck you get the idea and a hint first, and the full solution only if you ask for it.
4. **`/tasktrail:review`** checks your code against the goal and points out real problems. You fix them.
5. **`done T4`** ticks the task and shows how far you've come:

   ```
   ✓ T4 Post a recipe form done · M2 Recipes █████░░░░░ 2/4 · Next: T5 Upload a photo with a recipe
   ```

**When you want Claude to write something,** ask for that piece. It explains the approach, waits for your OK, writes it, and walks you through it. Claude Code asks you before any change to your files, so nothing changes without you seeing it.

## TASKS.md

```markdown
# Recipe-sharing app

A web app where people share and search recipes.

## M1 Setup (done)
- [x] T1 Create GitHub repo
- [x] T2 Project skeleton

## M2 Recipes (current)
- [x] T3 Recipe data model
- [ ] T4 Post a recipe form
  - Status: in progress
- [ ] T5 Upload a photo with a recipe (after T4)

## M3 User accounts
People can sign up and only edit their own recipes.
```

You can edit it by hand at any time. The current task's goal is in `.tasktrail/tasks/`, and finished tasks are kept in `.tasktrail/log.md`.

## Commands

| Command | What it does |
|---|---|
| `/tasktrail:init [idea]` | Plans the project with you, and writes `TASKS.md` after your OK |
| `/tasktrail:start [T#]` | Starts a task (default: the next one) |
| `/tasktrail:review [focus]` | Reviews your code for the current task |
| `/tasktrail:status` | Shows your progress |
| `/tasktrail:board` | Makes a progress page, `.tasktrail/board.html` (kept out of git) |
| `/tasktrail:add [M#:] <task>` | Adds your own tasks |
| `/tasktrail:breakdown <M#>` | Proposes tasks for a later milestone |
| `/tasktrail:later <note>` | Parks an idea |

| You type | Effect |
|---|---|
| `done T4` | Finishes T4. A milestone's last task starts a short milestone review. |
| `reopen T4: <why>` | Opens T4 again |
| `approve T7` (also `after T5` or `in M3`), `reject T7` | Turns a suggestion into a task, or removes it |
| `approve M3` | Makes M3's proposed tasks real, and starts M3 if it's next |
| `done M2` | Closes a milestone review |

## Setting

`commit_per_task` (off by default): `done T4` commits everything you changed, with the task as the message. It leaves out `.env` files and doesn't commit if a file looks like it contains a secret. Turn it on per project in `.tasktrail/config.json` (`{"commit_per_task": true}`), or everywhere with `/plugin configure`.

## What it runs, reads and writes

- **Hooks:** one adds the plan to Claude's context, one applies what you type, and one checks Claude's edits. They're Python scripts that use only the standard library, plus `git` if `commit_per_task` is on.
- **Writes:** `TASKS.md` (when you type a command above) and files in `.tasktrail/`.
- **Network:** none.

## Limits

- **The question before file edits** is asked through Claude Code's permission prompt, so it follows Claude Code's rules for hook prompts in each permission mode. **Shell commands** that write files are caught on a best-effort basis, so an unusual one can get through.
- **How Claude helps** (hints first, small pieces, explaining) comes from instructions, not a hard block.
- **The secrets check** knows common key formats, so an unusual one can get through.
