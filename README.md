# TaskTrail

A Claude Code plugin for building a project one task at a time, with the developer in the loop. The plan lives in a `TASKS.md` file that grows from an idea into milestones and tasks. Claude follows it one task at a time and writes a plan you approve before any code. Only you mark a task done.

| Folder | What's in it |
|---|---|
| [`tasktrail/`](tasktrail/) | The plugin: skills, hooks and Python scripts (standard library only). Usage is in [its README](tasktrail/README.md). |
| [`tests/`](tests/) | Unit tests for the parser, hooks and guard |
| [`playground/`](playground/) | A sample `TASKS.md` to try the plugin on |

```bash
claude plugin validate ./tasktrail              # check the plugin
cd tests && python3 -m unittest                 # run the tests
cd playground && claude --plugin-dir ../tasktrail   # try it
```
