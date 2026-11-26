---
name: init
description: Kickoff for a new or existing project. Claude interviews you, suggests a tech stack, proposes milestones and the first tasks, and writes TASKS.md only after you say ok.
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

This is a conversation over several messages. **Don't write `TASKS.md` or any other file, and don't run commands that change anything (`git init`, installs, scaffolding), until the user says ok to the full draft.** Planning happens in chat. The building happens later, task by task.

## 1. Stop if TASKS.md exists

If the check says `TASKS.md: ALREADY EXISTS`, say the project already has a plan, suggest `/tasktrail:status`, and stop. Never overwrite or "merge into" an existing `TASKS.md`.

## 2. Blank folder or existing code?

- **Blank:** go straight to the interview.
- **Existing code:** first read the codebase (read only: manifests, README, the folder structure, the main entry points). Write a short summary of what's already there. It goes in the draft as `## Already built`: plain notes, not tasks and not checkboxes. In the interview, ask stack questions only about the new parts.

## 3. Interview (one message, at most 6 questions)

Ask only what the idea above and the code don't already answer. Number the questions so they're easy to answer, keep each one short, and then stop and wait.

1. What is it, and who is it for?
2. Where does it run: web, mobile, desktop, or command line?
3. What must the first usable version do?
4. What's explicitly out of scope for now?
5. Any constraints, such as budget, hosting, or a deadline?
6. Which languages or frameworks do you know, or want to learn?

## 4. Stack proposal

Once the user answers, give **2–3 stack options**. For each one, cover its fit for this project, the user's experience, hosting cost and learning value, in a few lines. Then **recommend one** and say why in a sentence. Let the user decide; don't pick for them. If hosting or the database is a separate choice, include it here or ask about it as well. Each choice the user makes becomes a Decision.

If the user has already said what they want ("go with your recommendation", or a named stack), move straight on to the draft.

## 5. The draft (show it in chat, as Markdown)

Show the complete planned `TASKS.md` in a fenced block. It follows the layout of `${CLAUDE_PLUGIN_ROOT}/templates/TASKS.md`:

- `# <Project name>`
- `## Goal`: one paragraph on what it is, then `First usable version: …` and `Out of scope for now: …`
- `## Already built`: only for existing projects
- `## Rules`: empty except for a comment, unless the user named standing rules
- `## Decisions`: one line for each choice, such as `- D1 Stack: Next.js + PostgreSQL (YYYY-MM-DD; one-line reason)`, using today's date from the check above
- **4–7 milestones**, each `## M# Name` and each a **visible result** ("users can post recipes", "the app is online"), never a technical layer like "backend". Every milestone gets a one-line `Goal:`. Include the non-code work, such as accounts, domains, API keys, servers and deploys, as part of the milestones that need it.
- **M1 only** is broken into tasks and marked `(current)`. The other milestones get `Goal: …` and `(not broken down yet)`, with an optional hint of what they'll include.
- M1's tasks: each one should take about one work session. Give each a who-tag (`[claude]` for code; `[you]` for accounts, purchases, API keys, payments or logins; `[together]` for decisions), `Done when:` with 1–5 observable conditions, and `Depends on:` where it's needed. Include a `[you]` task wherever one fits, such as creating the repo or an account, with `Steps for you:`. **Secrets never go in the file:** a `[you]` task says *where* a key goes (`.env`, gitignored), never its value.
- `## Suggested (waiting for your OK)` and `## Later`, both empty

Format of a task:

```markdown
- [ ] T1 Create GitHub repo [you]
  - Done when:
    - The repo exists and this folder has it as `origin`
  - Steps for you:
    1. Create an empty repo on GitHub (no README)
    2. Run `git remote add origin <url>` here, or tell me the URL and I'll check it
- [ ] T2 Project skeleton [claude]
  - Done when:
    - `npm run dev` shows a start page
  - Depends on: T1
```

Number tasks `T1, T2, …`, milestones `M1, M2, …` and decisions `D1, D2, …`. No task is ticked, and nothing has a status yet.

After the draft, ask: *"Change anything you like. Say **ok** when it's right, and I'll write TASKS.md."* Then stop. If the user asks for changes, show the updated draft, or just the changed parts if they're small, and ask again.

## 6. Write it (only after the user says ok)

Use the Write tool to create `TASKS.md` in the project root with exactly the approved draft. M1 is marked `(current)`. Don't create any other files. If the folder is a git repository and `.gitignore` doesn't list `.env`, mention it, because the first `[you]` task with a key will need it.

Then reply briefly: the file is written, followed by a two-line orientation (where things stand, what's next). Name the first task, and say it starts when the user types `/tasktrail:start`. If it's a `[you]` task, say you'll give the steps then.
