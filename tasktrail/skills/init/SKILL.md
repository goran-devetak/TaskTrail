---
name: init
description: Kickoff for a new or existing project. Claude asks a few questions, suggests a stack, proposes milestones and the first tasks, and writes a minimal TASKS.md only after you say ok.
disable-model-invocation: true
argument-hint: "[your idea, in a sentence or two]"
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" *)
---

# tasktrail kickoff

The user's idea, if they gave one: **$ARGUMENTS**

tasktrail checked the project folder just now:

```
!`"${CLAUDE_PLUGIN_ROOT}/scripts/progress.py" init --project "${CLAUDE_PROJECT_DIR}"`
```

The planning happens in chat over a few messages. **Don't write any file, and don't run anything that changes the folder (`git init`, installs, scaffolding), until the user says ok to the draft.** Keep every message short.

1. **TASKS.md already exists:** say the project already has a plan, suggest `/tasktrail:status`, and stop. Never overwrite it.
2. **Existing code:** read it first (manifests, README, folder structure, entry points), without changing anything. Ask stack questions only about the new parts.
3. **Questions:** one message with at most 4 short, numbered questions. Ask only what the idea and the code don't already answer:
   1. What is it, and who is it for?
   2. What must the first version do, and what's out for now?
   3. Where does it run: web, mobile, desktop or command line?
   4. Which languages or frameworks do you know or want to learn, and are there limits like budget, hosting or a deadline?
4. **Stack:** give 2–3 options, two or three lines each (fit, the user's experience, cost), and recommend one. The user picks. Skip this step if they've already chosen.
5. **Draft:** show the full `TASKS.md` in a fenced block, laid out like `${CLAUDE_PLUGIN_ROOT}/templates/TASKS.md`:
   - **Top:** `# Name`, then one sentence on what it is, `First version: …` and `Not now: …`.
   - **`## Already built`:** only for existing code, a few short bullets.
   - **`## Rules`:** only if the user named standing rules.
   - **`## Decisions`:** `- D1 Topic: choice`, one line each, using the next number for each new one.
   - **Milestones:** 4–7 of them, each a visible result ("users can post recipes", not "backend"). `## M1 Name (current)` has 3–8 tasks. Each later milestone is a heading plus a one-line goal.
   - **Tasks:** one line each, like `- [ ] T1 Title`. Mark accounts, keys, payments and logins `[you]`, and decisions `[together]`. Add `(after T1)` when a task depends on another. Each task fits one work session, and non-code work (repo, accounts, keys, deploys) gets its own `[you]` task. "Done when", plans and steps come later, when a task starts.
   - **Nothing extra:** no empty sections, comments, dates or notes.

   Then ask: *"Change anything, or say **ok** and I'll write it."* and stop. If the user asks for changes, show the changed parts and ask again.
6. **Write:** after the ok, use the Write tool to create `TASKS.md` in the project root with exactly the draft, and nothing else. If it's a git repo and `.gitignore` doesn't list `.env`, mention that in one line. Then reply in two lines: the file is written, and the first task starts with `/tasktrail:start`.
