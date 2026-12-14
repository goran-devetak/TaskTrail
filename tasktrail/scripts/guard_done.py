#!/usr/bin/env python3
"""PreToolUse guard: the user writes the code, and only the user ticks tasks.

Project files: in a project with a TASKS.md, any edit by Claude to a file that
isn't tasktrail's own asks the user first (permissionDecision "ask"), so
code never changes without them seeing it. Bash commands that write files get
the same question, on a best-effort basis.

TASKS.md: Claude can't mark tasks done or approve things.

For Edit / MultiEdit / Write on a file named TASKS.md, the proposed change is
applied in memory and compared with the current file. The call is denied if:
  - a task goes from [ ] to [x], gets "Status: done" or a "(confirmed …)" marker
  - a milestone gets "(done)" / "(complete …)" or "(review)", or (except when the file
    is being created) becomes "(current)"
  - a suggestion moves out of "Suggested" into a milestone
  - a "(proposed)" marker is removed from a task that stays
Everything else is allowed.

For Bash this is best effort: commands that mention TASKS.md and look like
they write to it are denied, and Claude is pointed to the Edit tool, which
the guard can check. It can't catch everything (a script file that writes
TASKS.md, a path built from variables or globs, and so on).

Also denied:
  - secrets: an edit that would add an API key, token or password to
    TASKS.md is denied (only the kind is reported, never the value)
  - .tasktrail/log.md (the work log) can't be edited by Claude

Allowed calls produce no output, so normal permission handling applies.
Any internal error allows the call and prints a warning to stderr.
"""
from __future__ import annotations

import os
import re
import shlex
import sys
from typing import List, Optional

sys.dont_write_bytecode = True  # keep the plugin folder free of __pycache__
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings  # noqa: E402
import tasks_file as tf  # noqa: E402

DENY_REASON = (
    "Only the user can mark tasks done or approve suggestions. "
    "They type `done T#` when they're happy with it."
)
BASH_REASON = (
    "tasktrail blocks Bash commands that write to TASKS.md or its own files in .tasktrail/, because "
    "it can't check what they change. Use the Edit tool for allowed changes to TASKS.md "
    "(starting a task, suggestions, Later notes). Only the user marks tasks done, by typing `done T#`."
)
SECRET_REASON = (
    "tasktrail blocked this edit: it would put {kinds} into TASKS.md. Secrets never go in TASKS.md "
    "or any committed file. Put the value in .env (gitignored) and write only the variable name here."
)
LOG_REASON = (
    "tasktrail blocked this edit: .tasktrail/log.md is written by tasktrail only, so it stays a faithful record."
)

ASK_REASON = (
    "tasktrail: you write the code here. Claude wants to change {what}. "
    "Allow it only if you asked for this piece."
)

_MENTION = re.compile(r"tasks\.md|\.tasktrail/(?:log\.md|config\.json)", re.I)
_QUOTE_FOLD = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


def is_tasks_file(path: Optional[str]) -> bool:
    return bool(path) and os.path.basename(str(path)).lower() == "tasks.md"


# --------------------------------------------------------------------------
# File tools
# --------------------------------------------------------------------------


def _apply_one(content: str, old: str, new: str, replace_all: bool) -> Optional[str]:
    if old == "":
        return new if content == "" else None
    if old in content:
        return content.replace(old, new) if replace_all else content.replace(old, new, 1)
    # The Edit tool tolerates curly vs straight quotes; try the same.
    folded = content.translate(_QUOTE_FOLD)
    fold_old = old.translate(_QUOTE_FOLD)
    if fold_old and fold_old in folded:
        fold_new = new.translate(_QUOTE_FOLD)
        return folded.replace(fold_old, fold_new) if replace_all else folded.replace(fold_old, fold_new, 1)
    return None


def proposed_content(tool: str, ti: dict, current: str) -> Optional[str]:
    """New file content, or None if it can't be computed exactly."""
    if tool == "Write":
        c = ti.get("content")
        return c if isinstance(c, str) else None
    if tool == "Edit":
        return _apply_one(
            current, str(ti.get("old_string", "")), str(ti.get("new_string", "")), bool(ti.get("replace_all"))
        )
    if tool == "MultiEdit":
        content = current
        for e in ti.get("edits") or []:
            if not isinstance(e, dict):
                return None
            content = _apply_one(
                content, str(e.get("old_string", "")), str(e.get("new_string", "")), bool(e.get("replace_all"))
            )
            if content is None:
                return None
        return content
    return None


def violations(old: tf.Document, new: tf.Document, creating: bool) -> List[str]:
    out: List[str] = []
    for t in new.tasks:
        if not t.id:
            if t.is_done and t.section.kind in ("milestone", "suggested"):
                out.append(f"a task without an ID ('{tf.clip(t.title, 40)}') would be ticked done")
            continue
        a = old.task(t.id)
        if t.is_done and (a is None or not a.is_done):
            how = "ticked [x]" if t.checked else "set to 'Status: done'"
            out.append(f"{t.id} would be {how}")
        elif t.confirmed_date is not None and (a is None or a.confirmed_date is None) and not t.checked:
            out.append(f"{t.id} would get a '(confirmed …)' marker")
        if a is not None and a.is_suggestion and t.section.kind == "milestone":
            out.append(f"suggestion {t.id} would move into {t.section.mid}")
        if a is not None and a.proposed and not t.proposed:
            out.append(f"the '(proposed)' marker would be removed from {t.id}")
    for m in new.milestones:
        a = old.milestone(m.mid)
        if m.complete and (a is None or not a.complete):
            out.append(f"{m.mid} would be marked complete")
        if m.review and (a is None or not a.review):
            out.append(f"{m.mid} would be marked ready for review")
        if not creating and m.has_marker("current") and not m.complete and (a is None or not a.marked_current):
            out.append(f"{m.mid} would become the current milestone (the user types `approve {m.mid}`)")
    return out


def _count(pattern: str, text: str) -> int:
    return len(re.findall(pattern, text, re.I | re.M))


def fragment_violations(ti: dict, tool: str) -> List[str]:
    """Fallback when the edit can't be applied exactly: compare the fragments."""
    pairs = []
    if tool == "Edit":
        pairs.append((str(ti.get("old_string", "")), str(ti.get("new_string", ""))))
    elif tool == "MultiEdit":
        for e in ti.get("edits") or []:
            if isinstance(e, dict):
                pairs.append((str(e.get("old_string", "")), str(e.get("new_string", ""))))
    checks = [
        (r"^\s*[-*+]\s+\[[xX]\]", "a task would be ticked [x]"),
        (r"status\s*:\s*(done|complete|completed|confirmed)\b", "a task would be set to 'Status: done'"),
        (r"\(\s*(confirmed|complete|completed)\b", "a '(confirmed …)' or '(complete …)' marker would be added"),
        (r"^#{1,6}\s+.*\((?:[^()]*,\s*)?\s*(review|current|done|finished)\s*(?:,[^()]*)?\)", "a milestone marker would change"),
    ]
    out = []
    for old, new in pairs:
        for pat, msg in checks:
            if _count(pat, new) > _count(pat, old) and msg not in out:
                out.append(msg)
        if _count(r"\(\s*proposed\s*\)", new) < _count(r"\(\s*proposed\s*\)", old):
            out.append("a '(proposed)' marker would be removed")
    return out


def _read(path: str):
    try:
        with open(path, "rb") as f:
            return f.read().decode("utf-8", errors="replace"), True
    except FileNotFoundError:
        return "", False


def _pairs(tool: str, ti: dict):
    if tool == "Edit":
        return [(str(ti.get("old_string", "")), str(ti.get("new_string", "")))]
    if tool == "MultiEdit":
        return [
            (str(e.get("old_string", "")), str(e.get("new_string", "")))
            for e in ti.get("edits") or [] if isinstance(e, dict)
        ]
    return []


def _added_lines(old: str, new: str) -> List[str]:
    """Lines of `new` that aren't in `old` (as a multiset)."""
    pool: dict = {}
    for line in old.split("\n"):
        pool[line] = pool.get(line, 0) + 1
    out = []
    for line in new.split("\n"):
        if pool.get(line, 0):
            pool[line] -= 1
        else:
            out.append(line)
    return out


def check_tasks_edit(tool: str, ti: dict, path: str) -> Optional[str]:
    current, exists = _read(path)
    new_text = proposed_content(tool, ti, current)

    if tool == "Write":
        added = _added_lines(current, str(ti.get("content") or ""))
    else:
        added = [line for old, new in _pairs(tool, ti) for line in _added_lines(old, new)]
    kinds = tf.secret_kinds("\n".join(added))
    if kinds:
        return SECRET_REASON.format(kinds=" and ".join(kinds))

    if new_text is None:
        found = fragment_violations(ti, tool)
    else:
        old_doc = tf.parse(current)
        new_doc = tf.parse(new_text)
        creating = not exists or (not old_doc.milestones and not old_doc.tasks)
        found = violations(old_doc, new_doc, creating)
    if found:
        return f"{DENY_REASON} (tasktrail blocked this edit: {'; '.join(found)}.)"
    return None


def _inside(path: str, project: str) -> Optional[str]:
    """Path relative to the project, or None if it's outside."""
    ap, pr = os.path.realpath(path), os.path.realpath(project)
    if ap == pr or ap.startswith(pr + os.sep):
        return os.path.relpath(ap, pr)
    return None


def check_file_tool(tool: str, ti: dict, data: Optional[dict] = None) -> Optional[str]:
    data = data or {}
    path = ti.get("file_path") or ti.get("notebook_path")
    if not path:
        return None
    path = str(path)
    if is_tasks_file(path):
        return check_tasks_edit(tool, ti, path)
    project = tf.project_dir(data)
    rel = _inside(path, project)
    if rel == os.path.join(settings.DIRNAME, settings.LOG_NAME):
        return LOG_REASON
    return None


# --------------------------------------------------------------------------
# Bash (best effort)
# --------------------------------------------------------------------------

_SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", "|&", ";;"}
_REDIRECTS = {">", ">>", ">|", "&>", "&>>", "<>"}
_WRAPPERS = {"sudo", "doas", "env", "command", "builtin", "nohup", "time", "exec", "nice", "timeout",
             "watch", "xargs", "caffeinate", "stdbuf"}
_INTERPRETERS = re.compile(
    r"^(python[0-9.]*|pypy[0-9.]*|node|nodejs|deno|bun|ruby|perl|php|lua|osascript|"
    r"sh|bash|zsh|dash|ksh|fish|eval|source|\.|parallel)$"
)
_EDITORS = re.compile(r"^(ed|ex|vi|vim|nvim|nano|emacs|pico|micro|code|subl)$")
_ALWAYS_WRITES = re.compile(r"^(mv|rm|unlink|truncate|touch|shred|chmod|chown|patch|split)$")
_COPIES = re.compile(r"^(cp|ln|install|rsync|ditto|scp)$")
_GIT_WRITES = {"checkout", "restore", "apply", "am", "mv", "rm", "reset", "stash", "cherry-pick",
               "revert", "merge", "pull", "switch"}
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_RAW_CHECKS = [
    (re.compile(r"(?:^|[^<>\-])(?:&?>{1,2}\|?)\s*['\"]?[^\s'\";|&<>()]*(?:tasks\.md|\.tasktrail/(?:log\.md|config\.json))", re.I),
     "redirects output into TASKS.md"),
    (re.compile(r"\bg?sed\b[^;&|\n]*?\s(?:-[A-Za-z]*i|--in-place)"), "edits TASKS.md in place with sed -i"),
    (re.compile(r"\bperl\b[^;&|\n]*?\s-[A-Za-z]*i"), "edits TASKS.md in place with perl -i"),
    (re.compile(r"-i\s*inplace\b"), "edits TASKS.md in place with awk"),
]


def _tokens(cmd: str) -> Optional[List[str]]:
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|()<>")
        lex.whitespace_split = True
        lex.commenters = ""
        return list(lex)
    except ValueError:
        return None


def _segments(tokens: List[str]) -> List[List[str]]:
    segs, cur = [], []
    for tok in tokens:
        if tok in _SEPARATORS:
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(tok)
    if cur:
        segs.append(cur)
    return segs


def _unwrap(seg: List[str]):
    """Strip leading VAR=x assignments and wrappers like sudo/env/xargs."""
    via_xargs = False
    while True:
        while seg and _ASSIGN.match(seg[0]):
            seg = seg[1:]
        if not seg:
            return seg, via_xargs
        prog = os.path.basename(seg[0])
        if prog not in _WRAPPERS:
            return seg, via_xargs
        via_xargs = via_xargs or prog == "xargs"
        seg = seg[1:]
        while seg and (seg[0].startswith("-") or _ASSIGN.match(seg[0])
                       or (prog == "timeout" and re.match(r"^\d", seg[0]))):
            seg = seg[1:]


def _segment_reason(seg: List[str], whole_mentions: bool) -> Optional[str]:
    seg, via_xargs = _unwrap(seg)
    if not seg:
        return None
    prog = os.path.basename(seg[0])
    for i, tok in enumerate(seg):
        if tok in _REDIRECTS and i + 1 < len(seg) and _MENTION.search(seg[i + 1]):
            return "redirects output into TASKS.md"
    mentioned = any(_MENTION.search(t) for t in seg) or (via_xargs and whole_mentions)
    if not mentioned:
        return None
    args = seg[1:]
    if prog in ("sed", "gsed"):
        if any(re.match(r"^-[A-Za-z]*i", t) or t.startswith("--in-place") for t in args):
            return "edits TASKS.md in place with sed -i"
        return None
    if prog == "tee":
        return "writes TASKS.md with tee"
    if prog == "dd":
        return "writes TASKS.md with dd" if any(t.lower().startswith("of=") and _MENTION.search(t) for t in args) else None
    if prog in ("awk", "gawk", "mawk", "nawk"):
        return "edits TASKS.md in place with awk" if "inplace" in args else None
    if prog == "find":
        risky = {"-exec", "-execdir", "-ok", "-okdir", "-delete", "-fprint", "-fprintf", "-fls"}
        return "changes TASKS.md through find" if risky.intersection(args) else None
    if _ALWAYS_WRITES.match(prog):
        return f"changes TASKS.md with `{prog}`"
    if _COPIES.match(prog):
        plain = [t for t in args if not t.startswith("-")]
        if plain and _MENTION.search(plain[-1]):
            return f"overwrites TASKS.md with `{prog}`"
        return None
    if _EDITORS.match(prog):
        return f"opens TASKS.md in `{prog}`"
    if _INTERPRETERS.match(prog):
        return f"runs `{prog}` with code that mentions TASKS.md"
    if prog == "git":
        sub = next((t for t in args if not t.startswith("-")), "")
        if sub in _GIT_WRITES:
            return f"changes TASKS.md with `git {sub}`"
    return None


def bash_write_reason(cmd: str, depth: int = 0) -> Optional[str]:
    if not isinstance(cmd, str) or not _MENTION.search(cmd) or depth > 3:
        return None
    for rx, why in _RAW_CHECKS:
        if rx.search(cmd):
            return why
    heredoc = "<<" in cmd
    # Without a here-document, a newline separates commands.
    text = cmd if heredoc else cmd.replace("\n", " ; ")
    tokens = _tokens(text)
    if tokens is None:
        if re.search(r"\b(tee|mv|cp|rm|python[0-9.]*|node|ruby|perl|truncate|dd)\b", cmd):
            return "looks like it writes to TASKS.md"
        return None
    if heredoc and any(_INTERPRETERS.match(os.path.basename(t)) for t in tokens):
        return "feeds a here-document that mentions TASKS.md to an interpreter"
    for seg in _segments(tokens):
        why = _segment_reason(seg, True)
        if why:
            return why
    # Command substitutions inside quoted words: $( … ) and backticks.
    for tok in tokens:
        for inner in re.findall(r"\$\((.*)\)", tok, re.S) + re.findall(r"`([^`]*)`", tok):
            why = bash_write_reason(inner, depth + 1)
            if why:
                return why
    return None


# --------------------------------------------------------------------------
# The user's code: ask before Claude changes it
# --------------------------------------------------------------------------

_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?(?:\n[ \t]*\2[ \t]*(?=\n|$)|\Z)", re.S)
_CODE_WRITES = re.compile(r"open\([^)]*,\s*['\"][wax]|write_text|write_bytes|writeFile|appendFile|File\.write")


def code_target(path: str, data: dict) -> Optional[str]:
    """Project-relative path if this is one of the user's files, else None."""
    project = tf.project_dir(data)
    if not os.path.exists(tf.tasks_path(project)):
        return None
    full = os.path.join(str(data.get("cwd") or project), os.path.expanduser(path))
    rel = _inside(full, project)
    if rel is None or is_tasks_file(rel) or rel.split(os.sep)[0] == settings.DIRNAME:
        return None
    return rel


def bash_code_write(cmd: str, data: dict) -> Optional[str]:
    """What a command would write in the project (best effort), or None."""
    if not isinstance(cmd, str) or code_target("x", dict(data, cwd=None)) is None:
        return None
    bare = _HEREDOC.sub(lambda m: m.group(3) + "\n", cmd)
    tokens = _tokens(bare.replace("\n", " ; "))
    if tokens is None:
        return None
    for seg in _segments(tokens):
        for i, tok in enumerate(seg[:-1]):
            if tok in _REDIRECTS and not seg[i + 1].startswith("/dev/"):
                rel = code_target(seg[i + 1], data)
                if rel:
                    return rel
        seg, _ = _unwrap(seg)
        if not seg:
            continue
        prog, args = os.path.basename(seg[0]), seg[1:]
        plain = [a for a in args if not a.startswith("-")]
        if prog in ("sed", "gsed", "perl") and any(re.match(r"^-[A-Za-z]*i", a) or a.startswith("--in-place") for a in args):
            rel = code_target(plain[-1], data) if plain else None
            if rel:
                return rel
        elif prog == "tee":
            rel = next((r for r in (code_target(a, data) for a in plain if not a.startswith("/dev/")) if r), None)
            if rel:
                return rel
        elif prog == "patch" or (prog == "git" and plain[:1] == ["apply"]):
            return "files with a patch"
        elif _INTERPRETERS.match(prog) and _CODE_WRITES.search(cmd):
            return "files with a script"
    return None


# --------------------------------------------------------------------------


def ask(what: str) -> None:
    tf.emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": ASK_REASON.format(what=what),
            }
        }
    )


def deny(reason: str) -> None:
    tf.emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }
    )


def main() -> int:
    data = tf.read_hook_input()
    tool = data.get("tool_name") or ""
    ti = data.get("tool_input") or {}
    if not isinstance(ti, dict):
        return 0
    try:
        if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            reason = check_file_tool(tool, ti, data)
            if reason:
                deny(reason)
                return 0
            path = ti.get("file_path") or ti.get("notebook_path")
            rel = code_target(str(path), data) if path else None
            if rel:
                ask(rel)
        elif tool == "Bash":
            why = bash_write_reason(ti.get("command", ""))
            if why:
                deny(f"{BASH_REASON} (This command {why}.)")
                return 0
            rel = bash_code_write(ti.get("command", ""), data)
            if rel:
                ask(rel)
    except Exception as e:
        sys.stderr.write(f"tasktrail guard skipped a check ({type(e).__name__}: {e}).\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
