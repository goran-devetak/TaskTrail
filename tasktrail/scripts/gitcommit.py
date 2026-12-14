#!/usr/bin/env python3
"""One git commit per finished task (off unless the user turns it on).

When the user types `done T4` and `commit_per_task` is on, tasktrail commits
everything that changed in the project with the message "T4 <title>". The user
works on one task at a time, so the open changes are that task. It never
commits .env files, and it doesn't commit at all when a changed file looks
like it contains a secret.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import List, Tuple

import tasks_file as tf

GIT_TIMEOUT = 40
MAX_SCAN_BYTES = 1_000_000
_ENV_FILE = re.compile(r"^\.env(\..+)?$")
_ENV_OK = re.compile(r"^\.env\.(example|sample|template|dist)$")


@dataclass
class CommitResult:
    ok: bool
    note: str  # for Claude's context
    short: str = ""  # for the user's one-line message


def _git(args: List[str], cwd: str) -> Tuple[int, str, str]:
    try:
        p = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, timeout=GIT_TIMEOUT,
            env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LITERAL_PATHSPECS="1"),
        )
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", f"git {args[0]} took longer than {GIT_TIMEOUT} seconds"
    except OSError as e:
        return 127, "", str(e)


def _last_line(text: str) -> str:
    lines = [l.strip() for l in (text or "").strip().splitlines() if l.strip()]
    return tf.clip(lines[-1], 200) if lines else "no details"


def _changed(project: str) -> List[str]:
    """Changed, new, deleted and staged paths under the project, without ignored files."""
    out: List[str] = []
    for args in (["ls-files", "-z", "-m", "-o", "-d", "--exclude-standard"],
                 ["diff", "--cached", "--name-only", "--no-renames", "--relative", "-z"]):
        out += [p for p in _git(args, project)[1].split("\0") if p]
    return list(dict.fromkeys(out))


def commit_task(project: str, task: tf.Task) -> CommitResult:
    tid = task.id or "?"
    if shutil.which("git") is None:
        return CommitResult(False, f"{tid} wasn't committed: git isn't installed.", "not committed (no git)")
    code, _, _ = _git(["rev-parse", "--show-toplevel"], project)
    if code != 0:
        return CommitResult(False, f"{tid} wasn't committed: this folder isn't a git repository.", "not committed (no git repo)")

    candidates = _changed(project)
    paths, skipped_env = [], []
    for rel in candidates:
        name = os.path.basename(rel)
        if _ENV_FILE.match(name) and not _ENV_OK.match(name):
            skipped_env.append(rel)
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

    if paths:
        # -N makes new files known to git; the commit itself takes each path's current content.
        new = [p for p in paths if os.path.lexists(os.path.join(project, p))]
        c, _, err = _git(["add", "-N", "--", *new], project) if new else (0, "", "")
        if c != 0:
            return CommitResult(False, f"{tid} wasn't committed: git add failed ({_last_line(err)}).", "not committed (git add failed)")
    else:
        return CommitResult(False, f"{tid} wasn't committed: nothing has changed.", "nothing to commit")

    subject = tf.clip(f"{tid} {task.title}", 120)
    c, _, err = _git(["commit", "-q", "-m", subject, "--", *paths], project)
    if c != 0:
        return CommitResult(False, f"{tid} is done, but the commit failed: {_last_line(err)}.", "commit failed")
    _, sha, _ = _git(["rev-parse", "--short", "HEAD"], project)
    sha = sha.strip()

    note = f"tasktrail committed {tid} as {sha} (“{subject}”): {', '.join(paths[:10])}."
    if skipped_env:
        note += f" Left out on purpose: {', '.join(skipped_env)} (secrets files)."
    return CommitResult(True, note, f"committed {sha}")
