# TaskTrail

A Claude Code plugin that keeps coding fun: you write the code and know how all of it works, and Claude is a small helper beside you. It explains, gives hints, reviews, and writes a small piece only when you ask. Your project is a short `TASKS.md` of milestones and tasks, so you always know your next goal and see your progress.

## Install

In Claude Code:

```
/plugin marketplace add goran-devetak/TaskTrail
/plugin install tasktrail@tasktrail
```

You only do this once; it then works in all your projects. You need Python 3.9 or newer, available as `python3`.

## Use it in a project

Open Claude Code in the project's folder, then:

1. `/tasktrail:init <your idea>` plans the project with you and writes `TASKS.md` after your OK.
2. `/tasktrail:start` gives you the next task.
3. Write the code. Ask when you're stuck.
4. `/tasktrail:review` checks your code.
5. `done T1` finishes the task. Then go back to step 2.

All commands and settings are in the [plugin README](tasktrail/README.md).

## Update

In a terminal, then restart Claude Code:

```bash
claude plugin marketplace update tasktrail
claude plugin update tasktrail@tasktrail
```

To turn it off in one project, run `claude plugin disable tasktrail@tasktrail --scope local` in its folder.

## Repository layout

| Folder | What's in it |
|---|---|
| [`tasktrail/`](tasktrail/) | The plugin: skills, hooks and Python scripts (standard library only). Usage is in [its README](tasktrail/README.md). |
| [`tests/`](tests/) | Unit tests for the parser, hooks and guard |
| [`playground/`](playground/) | A sample `TASKS.md` to try the plugin on |

## Development

```bash
claude plugin validate ./tasktrail              # check the plugin
claude plugin validate .                        # check the marketplace
cd tests && python3 -m unittest                 # run the tests
cd playground && claude --plugin-dir ../tasktrail   # try a local copy
```

When you release a change, raise `version` in `tasktrail/.claude-plugin/plugin.json`. Installed copies only update when the version changes.

MIT licensed.
