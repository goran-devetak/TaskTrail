# TaskTrail

**You write the code. Claude helps.**

A Claude Code plugin for people who miss actually coding. Your project becomes a short list of milestones and tasks. You take them one at a time and write the code yourself. Claude explains, gives hints, reviews your work, and writes a small piece only when you ask.

## Why

With AI agents, coding can turn into writing prompts and approving code you don't fully understand. It's fast, but you stop learning and it stops being fun.

TaskTrail flips that around. You stay in control and know how every part of your project works. You always have a clear next goal, and you get the small satisfaction of ticking it off.

## How it works

```
/tasktrail:init a web app where people share recipes
```

Claude plans the project with you and writes `TASKS.md` after you say OK:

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

Then you work through this loop:

1. **`/tasktrail:start`** gives you the next task's goal, the concepts worth knowing, and where to begin.
2. **You code.** If you're stuck, ask. You get the idea and a hint first, and the full solution only if you ask for it.
3. **`/tasktrail:review`** checks your code against the goal. You fix what it finds.
4. **`done T4`** ticks the task:

   ```
   ✓ T4 Post a recipe form done · M2 Recipes █████░░░░░ 2/4 · Next: T5 Upload a photo with a recipe
   ```

`TASKS.md` is plain markdown, so you can edit it by hand at any time. `/tasktrail:board` makes a progress page you open in your browser.

## Install

In Claude Code:

```
/plugin marketplace add goran-devetak/TaskTrail
/plugin install tasktrail@tasktrail
```

You only need to install it once, and it then works in all your projects. It needs Python 3.9 or newer, available as `python3`. It doesn't use the network and has no dependencies.

The full list of commands and the one setting are in the [plugin README](tasktrail/README.md).

## Update

Run in a terminal, then restart Claude Code:

```bash
claude plugin marketplace update tasktrail
claude plugin update tasktrail@tasktrail
```

## Turn it off

To turn it off in one project, run this in that project's folder:

```bash
claude plugin disable tasktrail@tasktrail --scope local
```

To remove it everywhere:

```bash
claude plugin uninstall tasktrail@tasktrail
```

## Development

| Folder | What's in it |
|---|---|
| [`tasktrail/`](tasktrail/) | The plugin: skills, hooks, and Python scripts (standard library only) |
| [`tests/`](tests/) | Unit tests |
| [`playground/`](playground/) | A sample project to try the plugin on |

```bash
cd tests && python3 -m unittest                     # run the tests
claude plugin validate ./tasktrail && claude plugin validate .
cd playground && claude --plugin-dir ../tasktrail   # try your local copy
```

## License

MIT
