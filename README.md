# TaskTrail

A Claude Code plugin for building a project one task at a time, with the developer in the loop. The plan lives in a `TASKS.md` file that grows from an idea into milestones and tasks. Claude follows it one task at a time and writes a plan you approve before any code. Only you mark a task done.

## Install

In Claude Code:

```
/plugin marketplace add goran-devetak/TaskTrail
/plugin install tasktrail@tasktrail
```

Then run `/tasktrail:init` in a project. Usage, settings and what the plugin runs are in the [plugin README](tasktrail/README.md).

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
