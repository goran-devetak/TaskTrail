#!/usr/bin/env python3
"""One git commit per confirmed task (v3, off unless the user turns it on).

When the user types `done T4` and `commit_per_task` is on, tasktrail commits:
  - the files in T4's work log (.tasktrail/log.md)
  - TASKS.md and the work log itself
with the message "T4 <title>". Only those paths are committed, so anything
else the user has staged or changed stays as it is; those other changes are
reported instead. It never commits .env files, and it doesn't commit at all
when one of the files looks like it contains a secret.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import settings
import tasks_file as tf
import worklog

GIT_TIMEOUT = 40
MAX_SCAN_BYTES = 1_000_000
_ENV_FILE = re.compile(r"^\.env(\..+)?$")
_ENV_OK = re.compile(r"^\.env\.(example|sample|template|dist)$")


@dataclass
class CommitResult:
    ok: bool
    note: str  # for Claude's context
    short: str = ""  # for the user's one-line message
    sha: Optional[str] = None
    committed: List[str] = field(default_factory=list)
    leftovers: List[str] = field(default_factory=list)


def _git(args: List[str], cwd: str) -> Tuple[int, str, str]:
    try:
        p = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=GIT_TIMEOUT,
            env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
        )
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", f"git {args[0]} took longer than {GIT_TIMEOUT} seconds"
    except OSError as e:
        return 127, "", str(e)


def _last_line(text: str) -> str:
    lines = [l.strip() for l in (text or "").strip().splitlines() if l.strip()]
    return tf.clip(lines[-1], 200) if lines else "no details"


def commit_task(project: str, task: tf.Task, today: str) -> CommitResult:
    tid = task.id or "?"
    if shutil.which("git") is None:
        return CommitResult(False, f"{tid} wasn't committed: git isn't installed.", "not committed (no git)")
    code, top, err = _git(["rev-parse", "--show-toplevel"], project)
    if code != 0:
        return CommitResult(False, f"{tid} wasn't committed: this folder isn't a git repository.", "not committed (no git repo)")
    top = top.strip()

    rel_task_paths = worklog.files_for(project, task.id)
    candidates = list(dict.fromkeys(rel_task_paths + [tf.FILENAME, os.path.join(settings.DIRNAME, settings.LOG_NAME)]))
    paths, skipped_env = [], []
    for rel in candidates:
        if os.path.isabs(rel):
            continue  # outside the project
        name = os.path.basename(rel)
        if _ENV_FILE.match(name) and not _ENV_OK.match(name):
            skipped_env.append(rel)
            continue
        full = os.path.realpath(os.path.join(project, rel))
        if not (full == top or full.startswith(os.path.realpath(top) + os.sep)):
            continue
        paths.append(rel)

    # Never commit something that looks like a secret.
    for rel in paths:
        full = os.path.join(project, rel)
        try:
            if os.path.getsize(full) > MAX_SCAN_BYTES:
                continue
            with open(full, "rb") as f:
                text = f.read().decode("utf-8", errors="ignore")
        except OSError:
            continue  # deleted files are fine
        kinds = tf.secret_kinds(text)
        if kinds:
            return CommitResult(
                False,
                f"{tid} wasn't committed: {rel} seems to contain {kinds[0]}. Move the secret to .env (gitignored) "
                "and commit by hand once it's gone.",
                f"not committed ({rel} may contain a secret)",
            )

    tracked = []
    for rel in paths:
        c, _, _ = _git(["check-ignore", "-q", "--", rel], project)
        if c != 0:  # 0 means ignored
            tracked.append(rel)
    if tracked:
        c, _, err = _git(["add", "-A", "--", *tracked], project)
        if c != 0:
            return CommitResult(False, f"{tid} wasn't committed: git add failed ({_last_line(err)}).", "not committed (git add failed)")
    c, staged, _ = _git(["diff", "--cached", "--name-only", "--relative", "--", *tracked], project) if tracked else (0, "", "")
    staged_paths = [l for l in staged.splitlines() if l.strip()]
    if not staged_paths:
        return CommitResult(False, f"{tid} wasn't committed: none of its files has changes.", "nothing to commit")

    subject = tf.clip(f"{tid} {task.title}", 120)
    body = f"Confirmed by the user on {today} with tasktrail."
    c, _, err = _git(["commit", "-q", "-m", subject, "-m", body, "--", *staged_paths], project)
    if c != 0:
        return CommitResult(False, f"{tid} is done, but the commit failed: {_last_line(err)}.", "commit failed")
    _, sha, _ = _git(["rev-parse", "--short", "HEAD"], project)
    sha = sha.strip()

    _, status, _ = _git(["status", "--porcelain", "--untracked-files=all"], project)
    leftovers = [line[3:] for line in status.splitlines() if len(line) > 3]
    note = f"tasktrail committed {tid} as {sha} (“{subject}”): {', '.join(staged_paths[:10])}."
    if skipped_env:
        note += f" Left out on purpose: {', '.join(skipped_env)} (secrets files)."
    if leftovers:
        shown = ", ".join(leftovers[:8]) + (f" and {len(leftovers) - 8} more" if len(leftovers) > 8 else "")
        note += (
            f" Still uncommitted, because they aren't in {tid}'s work log: {shown}. If they belong to {tid} "
            "(for example files a command generated), the user can commit them separately."
        )
    return CommitResult(True, note, f"committed {sha}", sha, staged_paths, leftovers)
