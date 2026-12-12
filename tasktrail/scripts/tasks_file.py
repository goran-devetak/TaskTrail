#!/usr/bin/env python3
"""Parser and line-level writer for tasktrail's TASKS.md.

Python 3 standard library only.

- parse() never raises on odd input. It always returns a Document and
  collects problems in Document.warnings.
- The writers change single lines and re-parse, so the user's own
  formatting (spacing, extra notes, blank lines) survives script edits.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

FILENAME = "TASKS.md"
WHO_TAGS = ("claude", "you", "together")
MAX_BYTES = 2_000_000

_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$")
_TASK = re.compile(
    r"^(?P<indent>[ \t]*)(?P<bullet>[-*+])[ \t]+\[(?P<mark>[ xX])\][ \t]*(?P<rest>.*?)[ \t]*$"
)
_TASK_ID = re.compile(r"^(?P<id>[Tt]\d+)\b[ \t]*[:.\-–—]?[ \t]*")
_WHO = re.compile(r"\[[ \t]*(claude|you|together)[ \t]*\]", re.I)
_TAIL_PAREN = re.compile(r"[ \t]*\(([^()]*)\)[ \t]*$")
_FIELD = re.compile(
    r"^(?P<indent>[ \t]*)(?P<bullet>[-*+])[ \t]+(?P<label>[A-Za-z][A-Za-z \t\-]{0,30}?)"
    r"[ \t]*(?:\((?P<qual>[^()]*)\))?[ \t]*:(?P<value>.*)$"
)
_LIST_MARK = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+(?:\[[ xX]\][ \t]*)?")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_MILESTONE = re.compile(
    r"^(?:[Mm](?P<n1>\d+)|[Mm]ilestone[ \t]+(?P<n2>\d+))\b[ \t]*[:.\-–—]?[ \t]*(?P<rest>.*)$"
)
_DECISION = re.compile(
    r"^[ \t]*[-*+][ \t]+(?P<id>[Dd]\d+)\b[ \t]*[:.\-–—]?[ \t]*(?P<rest>.*)$"
)
_ANY_DECISION = re.compile(r"^[ \t]*[-*+][ \t]+[Dd](\d+)\b[ \t]*[:.\-\u2013\u2014]?[ \t]*\S")
_BULLET = re.compile(r"^[ \t]*[-*+][ \t]+(?P<text>.*)$")
_HIGH_WATER = re.compile(r"<!--\s*tasktrail:\s*last[- ]ids?\b(?P<body>.*?)-->", re.I | re.S)
_ID_TOKEN = re.compile(r"\b([TMDtmd])(\d+)\b")
_TASK_REF = re.compile(r"\b[Tt](\d+)\b")

TASK_SECTIONS = ("milestone", "suggested", "other", "preamble")

# Strings that look like secrets. Only the kind is ever reported, never the value.
SECRET_PATTERNS = [
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("an AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("a GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("a GitLab token", re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}")),
    ("a Slack token", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}")),
    ("a Slack webhook URL", re.compile(r"hooks\.slack\.com/services/[A-Za-z0-9/]{20,}")),
    ("a Stripe key", re.compile(r"\b(?:sk|rk)_(?:live|test)_[A-Za-z0-9]{10,}")),
    ("an API key", re.compile(r"\bsk-(?:proj-|ant-[a-z0-9]+-)?[A-Za-z0-9_\-]{20,}")),
    ("a Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}")),
    ("a SendGrid key", re.compile(r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}")),
    ("an npm token", re.compile(r"\bnpm_[A-Za-z0-9]{36}\b")),
    ("a JSON web token", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    (
        "a password inside a URL",
        re.compile(r"\b[a-z][a-z0-9+.\-]*://[^\s/:@]+:(?![$<{*]|(?:password|pass|secret|x+)@)[^\s/@]{3,}@", re.I),
    ),
    (
        "a secret value",
        re.compile(
            r"\b[A-Za-z0-9_]*(?:api[_-]?key|secret|token|password|passwd|private[_-]?key)[A-Za-z0-9_]*"
            r"[ \t]*[=:][ \t]*['\"]?(?=[A-Za-z0-9/+_\-.]*\d)(?=[A-Za-z0-9/+_\-.]*[A-Za-z])[A-Za-z0-9/+_\-.]{12,}",
            re.I,
        ),
    ),
]


def matches_expected(rel_path: str, patterns: List[str]) -> bool:
    """Does a project-relative path match a task's `Files:` list?
    Entries can be exact paths, folders ('src/api/' or 'src/api') or globs ('src/*.test.js')."""
    import fnmatch

    rel = rel_path.replace(os.sep, "/")
    for pat in patterns:
        pat = pat.replace(os.sep, "/")
        if pat.startswith("./"):
            pat = pat[2:]
        if not pat:
            continue
        if any(ch in pat for ch in "*?["):
            if fnmatch.fnmatch(rel, pat):
                return True
            if pat.endswith("/**") and rel.startswith(pat[:-3] + "/"):
                return True
        elif rel == pat.rstrip("/") or rel.startswith(pat.rstrip("/") + "/"):
            return True
    return False


def secret_kinds(text: str) -> List[str]:
    """Kinds of secret-looking strings in the text (never the values)."""
    found: List[str] = []
    for kind, rx in SECRET_PATTERNS:
        if rx.search(text or "") and kind not in found:
            found.append(kind)
    return found


# The old generated Progress block (removed in 0.5). Still recognized so it isn't read as plan content.
BLOCK_START = "<!-- tasktrail:progress -->"
BLOCK_END = "<!-- /tasktrail:progress -->"
_BLOCK_START_RX = re.compile(r"^\s*<!--\s*tasktrail:progress\b")
_BLOCK_END_RX = re.compile(r"^\s*<!--\s*/tasktrail:progress\s*-->")


def block_span(lines: List[str]) -> Optional[Tuple[int, int]]:
    """(start, end) line indexes of the generated block, end inclusive."""
    start = None
    for i, line in enumerate(lines):
        if start is None and _BLOCK_START_RX.match(line):
            start = i
        elif start is not None and _BLOCK_END_RX.match(line):
            return start, i
    return None


def block_text(text: str) -> Optional[str]:
    lines = (text or "").replace("\r\n", "\n").split("\n")
    span = block_span(lines)
    return "\n".join(lines[span[0]:span[1] + 1]) if span else None

STATUS_ALIASES = {
    "in progress": "in progress",
    "doing": "in progress",
    "wip": "in progress",
    "started": "in progress",
    "current": "in progress",
    "ready for review": "ready for review",
    "ready to review": "ready for review",
    "review": "ready for review",
    "in review": "ready for review",
    "done": "done",
    "complete": "done",
    "completed": "done",
    "confirmed": "done",
    "to do": None,
    "todo": None,
    "open": None,
    "not started": None,
    "": None,
}

FIELD_ALIASES = {
    "status": "status",
    "state": "status",
    "done when": "done when",
    "done-when": "done when",
    "acceptance": "done when",
    "acceptance criteria": "done when",
    "plan": "plan",
    "depends on": "depends on",
    "depends": "depends on",
    "dependencies": "depends on",
    "after": "depends on",
    "blocked by": "depends on",
    "steps for you": "steps for you",
    "steps": "steps for you",
    "feedback": "feedback",
    "files": "files",
    "expected files": "files",
    "touches": "files",
}


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------


@dataclass
class Field:
    key: str
    label: str
    qual: Optional[str]
    value: str
    line: int
    end: int
    indent: str
    bullet: str
    items: List[str] = field(default_factory=list)

    @property
    def text_items(self) -> List[str]:
        out = [self.value] if self.value else []
        return out + [i for i in self.items if i]


@dataclass
class Task:
    id: Optional[str]
    title: str
    who: Optional[str]
    checked: bool
    line: int
    end: int
    indent: str
    indent_width: int
    bullet: str
    body: str
    markers: List[Tuple[str, Optional[str]]]
    section: "Section"
    fields: List[Field] = field(default_factory=list)
    done_date: Optional[str] = None  # from the log (.tasktrail/log.md)
    feedback_rounds: int = 0  # archived "not yet" rounds, from the log
    ext_done_when: List[str] = field(default_factory=list)  # from .tasktrail/tasks/T#.md
    ext_files: List[str] = field(default_factory=list)  # from .tasktrail/tasks/T#.md

    # -- fields ------------------------------------------------------------
    def field(self, key: str) -> Optional[Field]:
        for f in self.fields:
            if f.key == key:
                return f
        return None

    def fields_named(self, key: str) -> List[Field]:
        return [f for f in self.fields if f.key == key]

    # -- derived state -----------------------------------------------------
    @property
    def num(self) -> Optional[int]:
        return int(self.id[1:]) if self.id else None

    @property
    def proposed(self) -> bool:
        return any(k == "proposed" for k, _ in self.markers)

    @property
    def confirmed_date(self) -> Optional[str]:
        for k, v in self.markers:
            if k == "confirmed" and v:
                return v
        return self.done_date if self.is_done else None

    def marker(self, kind: str) -> Optional[str]:
        for k, v in self.markers:
            if k == kind:
                return v
        return None

    @property
    def status(self) -> Optional[str]:
        f = self.field("status")
        if not f:
            return None
        return normalize_status(f.value)

    @property
    def raw_status(self) -> str:
        f = self.field("status")
        return f.value.strip() if f else ""

    @property
    def is_done(self) -> bool:
        return self.checked or self.status == "done"

    @property
    def is_current(self) -> bool:
        return not self.is_done and self.status in ("in progress", "ready for review")

    @property
    def is_suggestion(self) -> bool:
        return self.section.kind == "suggested"

    @property
    def is_real(self) -> bool:
        """A real task: lives in a milestone and isn't (proposed)."""
        return self.section.kind == "milestone" and not self.proposed

    @property
    def milestone(self) -> Optional["Section"]:
        return self.section if self.section.kind == "milestone" else None

    @property
    def depends(self) -> List[str]:
        out: List[str] = []
        texts = [v for k, v in self.markers if k == "after" and v]
        for f in self.fields_named("depends on"):
            texts.extend(f.text_items)
        for text in texts:
            for n in _TASK_REF.findall(text):
                tid = "T" + n
                if tid not in out and tid != self.id:
                    out.append(tid)
        return out

    @property
    def plan(self) -> Optional[Field]:
        return self.field("plan")

    @property
    def plan_approved(self) -> bool:
        p = self.plan
        if not p:
            return False
        text = ((p.qual or "") + " " + p.label).lower()
        return "approved" in text and "not approved" not in text and "unapproved" not in text

    @property
    def done_when(self) -> List[str]:
        out: List[str] = []
        for f in self.fields_named("done when"):
            out.extend(f.text_items)
        return out + [c for c in self.ext_done_when if c not in out]

    @property
    def feedback(self) -> List[Field]:
        return self.fields_named("feedback")

    @property
    def rounds(self) -> int:
        """'not yet' rounds: feedback still under the task plus archived ones."""
        return len(self.feedback) + self.feedback_rounds

    @property
    def expected_files(self) -> List[str]:
        """Paths or globs from a `Files:` field (v3 drift warning)."""
        out: List[str] = []
        for f in self.fields_named("files"):
            for text in f.text_items:
                for part in re.split(r"[,;]", text):
                    token = part.strip().strip("`'\"").split()
                    if token:
                        p = token[0].strip("`'\"")
                        if p and p not in out:
                            out.append(p)
        return out + [p for p in self.ext_files if p not in out]

    def label(self, tag: bool = True) -> str:
        parts = [p for p in (self.id, self.title) if p]
        text = " ".join(parts) if parts else "(untitled task)"
        if tag and self.who and self.who != "claude":  # Claude's tasks are the default, untagged
            text += f" [{self.who}]"
        return text


@dataclass
class Decision:
    id: Optional[str]
    text: str
    line: int

    @property
    def date(self) -> Optional[str]:
        m = _DATE.search(self.text)
        return m.group(0) if m else None


@dataclass
class Section:
    kind: str
    title: str
    level: int
    line: int
    end: int = 0
    tasks: List[Task] = field(default_factory=list)
    # milestones only
    mid: Optional[str] = None
    num: Optional[int] = None
    name: str = ""
    base: str = ""
    hashes: str = "##"
    markers: List[Tuple[str, Optional[str]]] = field(default_factory=list)
    goal: str = ""
    goal_line: int = -1
    goal_explicit: bool = False
    not_broken_down: bool = False
    nbd_lines: List[int] = field(default_factory=list)
    # generic content of the section, outside task blocks: (line, text)
    text_lines: List[Tuple[int, str]] = field(default_factory=list)

    def has_marker(self, kind: str) -> bool:
        return any(k == kind for k, _ in self.markers)

    @property
    def complete(self) -> bool:
        return self.has_marker("complete")

    @property
    def complete_date(self) -> Optional[str]:
        for k, v in self.markers:
            if k == "complete" and v:
                return v
        return self.end_date if self.complete else None

    @property
    def review(self) -> bool:
        return not self.complete and self.has_marker("review")

    @property
    def marked_current(self) -> bool:
        return not self.complete and (self.has_marker("current") or self.has_marker("review"))

    @property
    def real_tasks(self) -> List[Task]:
        return [t for t in self.tasks if not t.proposed]

    @property
    def proposed_tasks(self) -> List[Task]:
        return [t for t in self.tasks if t.proposed]

    @property
    def done_count(self) -> int:
        return sum(1 for t in self.real_tasks if t.is_done)

    @property
    def all_done(self) -> bool:
        real = self.real_tasks
        return bool(real) and all(t.is_done for t in real)

    @property
    def start_date(self) -> Optional[str]:
        dates = [t.confirmed_date for t in self.real_tasks if t.confirmed_date]
        return min(dates) if dates else None

    @property
    def end_date(self) -> Optional[str]:
        dates = [t.confirmed_date for t in self.real_tasks if t.confirmed_date]
        return max(dates) if dates else None

    @property
    def label(self) -> str:
        return f"{self.mid} {self.name}".strip()


@dataclass
class Document:
    lines: List[str]
    crlf: bool = False
    bom: bool = False
    lossy: bool = False
    title: Optional[str] = None
    title_line: int = -1
    sections: List[Section] = field(default_factory=list)
    decisions: List[Decision] = field(default_factory=list)
    rules: List[str] = field(default_factory=list)
    goal: str = ""
    later: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    high_water: Dict[str, int] = field(default_factory=dict)
    current_milestone: Optional[Section] = None
    current_milestone_inferred: bool = False
    current_task: Optional[Task] = None
    # From the log: {task id: done date} and {task id: archived "not yet" rounds}.
    done_dates: Dict[str, str] = field(default_factory=dict)
    archived_rounds: Dict[str, int] = field(default_factory=dict)

    # -- text --------------------------------------------------------------
    def to_text(self) -> str:
        text = "\n".join(self.lines)
        if self.crlf:
            text = text.replace("\n", "\r\n")
        return ("﻿" if self.bom else "") + text

    # -- lookups -----------------------------------------------------------
    @property
    def tasks(self) -> List[Task]:
        return [t for s in self.sections for t in s.tasks]

    @property
    def milestones(self) -> List[Section]:
        return [s for s in self.sections if s.kind == "milestone"]

    @property
    def suggestions(self) -> List[Task]:
        return [t for t in self.tasks if t.is_suggestion and not t.is_done]

    def task(self, tid: str) -> Optional[Task]:
        tid = (tid or "").upper()
        for t in self.tasks:
            if t.id == tid:
                return t
        return None

    def milestone(self, mid: str) -> Optional[Section]:
        mid = (mid or "").upper()
        for m in self.milestones:
            if m.mid == mid:
                return m
        return None

    def section(self, kind: str) -> Optional[Section]:
        for s in self.sections:
            if s.kind == kind:
                return s
        return None

    # -- planning helpers --------------------------------------------------
    def unmet_deps(self, task: Task) -> List[str]:
        out = []
        for dep in task.depends:
            d = self.task(dep)
            if d is None or not d.is_done:
                out.append(dep)
        return out

    def dep_state(self, tid: str) -> str:
        d = self.task(tid)
        if d is None:
            return "not found in TASKS.md"
        if d.is_done:
            return "done"
        if d.is_suggestion:
            return "still a suggestion"
        if d.proposed:
            return "proposed, not approved yet"
        s = d.status or "to do"
        return f"{s}, [{d.who}]" if d.who == "you" else s

    def open_tasks(self, ms: Optional[Section]) -> List[Task]:
        if ms is None:
            return []
        return [t for t in ms.tasks if not t.proposed and not t.is_done]

    def next_task(self, skip_you: bool = False) -> Tuple[Optional[Task], List[str]]:
        """First open task (not the current one) whose dependencies are done.

        If every candidate is blocked, returns the first one together with
        its unmet dependencies.
        """
        ms = self.current_milestone
        cur = self.current_task
        cands = [t for t in self.open_tasks(ms) if t is not cur and t.id]
        if skip_you:
            cands = [t for t in cands if t.who != "you"]
        for t in cands:
            if not self.unmet_deps(t):
                return t, []
        if cands:
            return cands[0], self.unmet_deps(cands[0])
        return None, []

    def next_milestone(self) -> Optional[Section]:
        """The first milestone after the current one that isn't complete
        (with no current milestone: the first one that isn't complete)."""
        ms_all = self.milestones
        cur = self.current_milestone
        start = ms_all.index(cur) + 1 if cur in ms_all else 0
        for m in ms_all[start:]:
            if not m.complete and m is not cur:
                return m
        return None

    def waiting_on_you(self) -> List[Task]:
        cur = self.current_task
        return [
            t for t in self.open_tasks(self.current_milestone) if t.who == "you" and t is not cur
        ]

    def next_ids(self) -> Dict[str, str]:
        highest = {"T": 0, "M": 0, "D": 0}
        for t in self.tasks:
            if t.num is not None:
                highest["T"] = max(highest["T"], t.num)
        for m in self.milestones:
            if m.num is not None:
                highest["M"] = max(highest["M"], m.num)
        for d in self.decisions:
            if d.id:
                highest["D"] = max(highest["D"], int(d.id[1:]))
        # Decision lines outside a "## Decisions" heading (e.g. a deleted heading)
        # still hold their IDs, so a new decision never reuses one.
        for line in self.lines:
            m = _ANY_DECISION.match(line)
            if m:
                highest["D"] = max(highest["D"], int(m.group(1)))
        for k, v in self.high_water.items():
            highest[k] = max(highest.get(k, 0), v)
        return {k: f"{k}{v + 1}" for k, v in highest.items()}


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------


def normalize_status(value: str) -> Optional[str]:
    v = re.sub(r"[\s_\-]+", " ", (value or "").lower()).strip(" .!*`\"'")
    v = re.sub(r"\s*\(.*\)$", "", v).strip()
    if v in STATUS_ALIASES:
        return STATUS_ALIASES[v]
    if v.startswith("ready for review") or v.startswith("ready to review"):
        return "ready for review"
    if v.startswith("in progress"):
        return "in progress"
    if v.startswith("done") or v.startswith("complete"):
        return "done"
    return v or None


def _indent_width(s: str) -> int:
    w = 0
    for ch in s:
        if ch == " ":
            w += 1
        elif ch == "\t":
            w += 4
        else:
            break
    return w


def _split_tail_parens(text: str) -> Tuple[str, List[str]]:
    groups: List[str] = []
    while True:
        m = _TAIL_PAREN.search(text)
        if not m:
            break
        groups.insert(0, m.group(1).strip())
        text = text[: m.start()]
    return text.rstrip(), groups


_AFTER = re.compile(
    r"(?:after|depends on|needs|blocked by)[ \t]*:?[ \t]*(T\d+(?:[ \t]*(?:,|and|&|\+)[ \t]*T\d+)*)", re.I
)
_FOR_MS = re.compile(r"(?:for[ \t]+)?(M\d+)", re.I)


def _task_markers(group: str) -> Optional[List[Tuple[str, Optional[str]]]]:
    g = group.strip()
    low = g.lower()
    if low == "proposed" or low.startswith("proposed "):
        return [("proposed", None)]
    m = _AFTER.fullmatch(g)
    if m:
        return [("after", ", ".join(x.upper() for x in re.findall(r"T\d+", m.group(1), re.I)))]
    m = _FOR_MS.fullmatch(g)
    if m:
        return [("for", m.group(1).upper())]
    m = re.fullmatch(r"(confirmed|done|completed|complete)\b[ \t:,]*(\d{4}-\d{2}-\d{2})?", g, re.I)
    if m:
        return [("confirmed", m.group(2))]
    return None


def _milestone_markers(group: str) -> Optional[List[Tuple[str, Optional[str]]]]:
    out: List[Tuple[str, Optional[str]]] = []
    for tok in re.split(r"[,;]", group):
        t = tok.strip()
        low = t.lower()
        if not t:
            continue
        if low in ("current", "now", "in progress", "active"):
            out.append(("current", None))
        elif low in ("review", "in review", "ready for review", "milestone review"):
            out.append(("review", None))
        elif re.fullmatch(r"not broken down( yet)?", low):
            out.append(("nbd", None))
        else:
            m = re.fullmatch(r"(complete|completed|done|finished)\b[ \t:]*(\d{4}-\d{2}-\d{2})?", t, re.I)
            if not m:
                return None
            out.append(("complete", m.group(2)))
    return out or None


def _rebuild(base: str, groups: List[str], classify):
    known: List[Tuple[str, Optional[str]]] = []
    unknown: List[str] = []
    for g in groups:
        k = classify(g)
        if k:
            known.extend(k)
        else:
            unknown.append(g)
    body = base + "".join(f" ({u})" for u in unknown)
    return body.strip(), known


def _classify_heading(text: str) -> str:
    t = text.lower().strip()
    if t.startswith("goal"):
        return "goal"
    if t.startswith("rule"):
        return "rules"
    if t.startswith("decision"):
        return "decisions"
    if t.startswith("suggest"):
        return "suggested"
    if t.startswith("later") or t.startswith("ideas"):
        return "later"
    if t.startswith("already built"):
        return "already_built"
    if t.startswith("progress"):
        return "progress"
    return "other"


def _new_section(level: int, hashes: str, htext: str, line: int) -> Section:
    mm = _MILESTONE.match(htext)
    if not mm:
        return Section(kind=_classify_heading(htext), title=htext, level=level, line=line)
    num = int(mm.group("n1") or mm.group("n2"))
    base, groups = _split_tail_parens(htext)
    body, markers = _rebuild(base, groups, _milestone_markers)
    m2 = _MILESTONE.match(body)
    name = (m2.group("rest") if m2 else body).strip()
    sec = Section(
        kind="milestone",
        title=htext,
        level=level,
        line=line,
        mid=f"M{num}",
        num=num,
        name=name,
        base=body,
        hashes=hashes,
        markers=markers,
    )
    if any(k == "nbd" for k, _ in markers):
        sec.not_broken_down = True
    return sec


def _new_task(m: "re.Match", line: int, sec: Section) -> Task:
    rest = m.group("rest")
    base, groups = _split_tail_parens(rest)
    body, markers = _rebuild(base, groups, _task_markers)
    idm = _TASK_ID.match(body)
    tid = idm.group("id").upper() if idm else None
    after = body[idm.end():] if idm else body
    whom = _WHO.search(after)
    who = whom.group(1).lower() if whom else None
    title = re.sub(r"\s+", " ", _WHO.sub(" ", after)).strip()
    return Task(
        id=tid,
        title=title,
        who=who,
        checked=m.group("mark") in "xX",
        line=line,
        end=line + 1,
        indent=m.group("indent"),
        indent_width=_indent_width(m.group("indent")),
        bullet=m.group("bullet"),
        body=body,
        markers=markers,
        section=sec,
    )


def _field_key(label: str) -> str:
    low = re.sub(r"\s+", " ", label.lower()).strip()
    if low.startswith("plan"):
        return "plan"
    return FIELD_ALIASES.get(low, low)


def parse(text: str) -> Document:
    bom = text.startswith("﻿")
    if bom:
        text = text[1:]
    crlf = "\r\n" in text
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    doc = Document(lines=lines, crlf=crlf, bom=bom)

    sec = Section(kind="preamble", title="", level=0, line=-1)
    doc.sections.append(sec)
    task: Optional[Task] = None
    fld: Optional[Field] = None
    detail_indent: Optional[int] = None
    in_fence = False
    in_comment = False
    block = block_span(lines)
    intro: List[str] = []

    for i, line in enumerate(lines):
        stripped = line.strip()

        # The generated Progress block is tasktrail's own output, not plan content.
        if block and block[0] <= i <= block[1]:
            continue

        # HTML comments are ignored (but may hold the ID high-water mark).
        if in_comment:
            if "-->" in stripped:
                in_comment = False
            continue
        if stripped.startswith("<!--"):
            if "-->" not in stripped[4:]:
                in_comment = True
            continue

        # Fenced code blocks: never headings or tasks.
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            if task is not None and _indent_width(line) > task.indent_width:
                task.end = i + 1
            continue
        if in_fence:
            if task is not None and stripped and _indent_width(line) > task.indent_width:
                task.end = i + 1
            continue

        if not stripped:
            continue
        ind = _indent_width(line)

        # Detail lines of the current task.
        if task is not None:
            if ind > task.indent_width:
                task.end = i + 1
                if detail_indent is None:
                    detail_indent = ind
                fm = _FIELD.match(line)
                if fm and ind <= detail_indent:
                    fld = Field(
                        key=_field_key(fm.group("label")),
                        label=re.sub(r"\s+", " ", fm.group("label")).strip(),
                        qual=(fm.group("qual") or "").strip() or None,
                        value=fm.group("value").strip(),
                        line=i,
                        end=i + 1,
                        indent=fm.group("indent"),
                        bullet=fm.group("bullet"),
                    )
                    task.fields.append(fld)
                elif fld is not None and ind > detail_indent:
                    fld.items.append(_LIST_MARK.sub("", line).strip())
                    fld.end = i + 1
                else:
                    fld = None
                continue
            task, fld, detail_indent = None, None, None

        hm = _HEADING.match(line)
        if hm:
            level = len(hm.group(1))
            htext = hm.group(2).strip()
            if level == 1 and doc.title is None:
                doc.title = htext
                doc.title_line = i
                continue
            if level <= 2 or _MILESTONE.match(htext):
                sec.end = i
                sec = _new_section(level, hm.group(1), htext, i)
                doc.sections.append(sec)
            continue

        tm = _TASK.match(line)
        if tm and sec.kind in TASK_SECTIONS:
            task = _new_task(tm, i, sec)
            sec.tasks.append(task)
            continue

        sec.text_lines.append((i, stripped))
        if sec.kind == "milestone":
            gm = re.match(r"^(?:[-*+][ \t]+)?goal[ \t]*:[ \t]*(.*)$", stripped, re.I)
            if "not broken down" in stripped.lower():
                sec.not_broken_down = True
                sec.nbd_lines.append(i)
            elif gm and not sec.goal_explicit:
                sec.goal, sec.goal_line, sec.goal_explicit = gm.group(1).strip(), i, True
            elif not sec.goal and not sec.tasks and not _BULLET.match(line):
                # New format: the first plain line under the heading is the goal.
                sec.goal, sec.goal_line = stripped, i
        elif sec.kind == "preamble" and doc.title is not None:
            intro.append(stripped)
        elif sec.kind == "decisions":
            dm = _DECISION.match(line)
            if dm:
                doc.decisions.append(Decision(dm.group("id").upper(), dm.group("rest").strip(), i))
            else:
                bm = _BULLET.match(line)
                if bm and bm.group("text").strip():
                    doc.decisions.append(Decision(None, bm.group("text").strip(), i))
        elif sec.kind == "rules":
            bm = _BULLET.match(line)
            text_ = bm.group("text").strip() if bm else stripped
            if text_:
                doc.rules.append(text_)
        elif sec.kind == "goal":
            doc.goal = (doc.goal + "\n" + stripped).strip()
        elif sec.kind == "later":
            bm = _BULLET.match(line)
            doc.later.append(bm.group("text").strip() if bm else stripped)

    sec.end = len(lines)
    if not doc.goal and intro:
        doc.goal = "\n".join(intro)
    _finalize(doc, text)
    return doc


def apply_history(doc: Document, done_dates: Dict[str, str], rounds: Dict[str, int]) -> Document:
    """Attach what the log knows (done dates, archived 'not yet' rounds) to the tasks."""
    doc.done_dates = dict(done_dates)
    doc.archived_rounds = dict(rounds)
    for t in doc.tasks:
        if t.id:
            t.done_date = doc.done_dates.get(t.id)
            t.feedback_rounds = doc.archived_rounds.get(t.id, 0)
    return doc


def _finalize(doc: Document, text: str) -> None:
    w = doc.warnings

    for m in _HIGH_WATER.finditer(text):
        for letter, n in _ID_TOKEN.findall(m.group("body")):
            k = letter.upper()
            doc.high_water[k] = max(doc.high_water.get(k, 0), int(n))

    milestones = doc.milestones
    if not milestones:
        w.append("TASKS.md has no milestone headings (like '## M1 Setup'), so tasktrail can't tell where things stand.")

    # Duplicate IDs.
    seen: Dict[str, int] = {}
    for t in doc.tasks:
        if t.id:
            seen[t.id] = seen.get(t.id, 0) + 1
    dups = sorted((k for k, v in seen.items() if v > 1), key=lambda s: int(s[1:]))
    if dups:
        w.append(f"Duplicate task IDs: {', '.join(dups)}. The first one of each is used.")
    mseen: Dict[str, int] = {}
    for m in milestones:
        mseen[m.mid] = mseen.get(m.mid, 0) + 1
    mdups = [k for k, v in mseen.items() if v > 1]
    if mdups:
        w.append(f"Duplicate milestone IDs: {', '.join(mdups)}.")

    no_id = [t for t in doc.tasks if not t.id and t.section.kind in ("milestone", "suggested")]
    if no_id:
        names = "; ".join((t.title or "(untitled)")[:40] for t in no_id[:3])
        w.append(f"{len(no_id)} task(s) without an ID (e.g. {names}). They need the next free T-number.")

    stray = [t for t in doc.tasks if t.section.kind in ("other", "preamble") and t.id]
    if stray:
        ids = ", ".join(t.id for t in stray[:6])
        w.append(f"Tasks outside any milestone or 'Suggested' heading: {ids}. A heading may be missing.")

    # Current milestone.
    marked = [m for m in milestones if m.marked_current]
    if len(marked) > 1:
        w.append(
            f"More than one milestone is marked current ({', '.join(m.mid for m in marked)}); using {marked[0].mid}."
        )
    if marked:
        doc.current_milestone = marked[0]
    else:
        cands = [m for m in milestones if not m.complete and m.real_tasks]
        if cands:
            doc.current_milestone = cands[0]
            doc.current_milestone_inferred = True
            w.append(f"No milestone is marked (current); treating {cands[0].mid} as current.")

    # Current task.
    real_current = [t for t in doc.tasks if t.is_current and t.section.kind == "milestone" and not t.proposed]
    if real_current:
        ms = doc.current_milestone
        in_ms = [t for t in real_current if t.section is ms]
        doc.current_task = (in_ms or real_current)[0]
        if len(real_current) > 1:
            ids = ", ".join(t.id or "?" for t in real_current)
            w.append(f"More than one task is in progress or ready for review ({ids}); using {doc.current_task.id}.")

    # Secrets that ended up in the file (only line numbers and kinds are reported).
    hits = []
    for i, line in enumerate(doc.lines):
        kinds = secret_kinds(line)
        if kinds:
            hits.append((i + 1, kinds[0]))
    if hits:
        where = ", ".join(f"line {n} ({k})" for n, k in hits[:3])
        w.append(f"TASKS.md seems to contain a secret: {where}. Move it to .env (gitignored) and keep only the variable name here.")

    # Dependencies on unknown IDs.
    missing = []
    for t in doc.tasks:
        for dep in t.depends:
            if doc.task(dep) is None and dep not in missing:
                missing.append(dep)
    if missing:
        w.append(f"'Depends on' names tasks that don't exist: {', '.join(missing)}.")


# --------------------------------------------------------------------------
# Writing (line-level edits, then re-parse)
# --------------------------------------------------------------------------


class EditError(Exception):
    pass


def _with_lines(doc: Document, lines: List[str]) -> Document:
    new = parse("\n".join(lines))
    new.crlf, new.bom, new.lossy = doc.crlf, doc.bom, doc.lossy
    return apply_history(new, doc.done_dates, doc.archived_rounds)


def _need_task(doc: Document, tid: str) -> Task:
    t = doc.task(tid)
    if t is None:
        raise EditError(f"no task {tid}")
    return t


def _marker_text(kind: str, value: Optional[str]) -> str:
    if kind == "confirmed":
        return f"confirmed {value}" if value else "done"
    if kind == "complete":
        return "done"
    if kind == "nbd":
        return "not broken down yet"
    if kind == "after":
        return f"after {value}"
    if kind == "for":
        return value or ""
    return kind


def render_task_line(t: Task, checked: bool, markers: List[Tuple[str, Optional[str]]]) -> str:
    s = f"{t.indent}{t.bullet} [{'x' if checked else ' '}] {t.body}".rstrip()
    for k, v in markers:
        s += f" ({_marker_text(k, v)})"
    return s


def _detail_indent(doc: Document, t: Task) -> str:
    if t.fields:
        return t.fields[0].indent
    for j in range(t.line + 1, t.end):
        line = doc.lines[j]
        if line.strip():
            return line[: len(line) - len(line.lstrip())]
    return t.indent + "  "


def set_checked(doc: Document, tid: str, checked: bool, date: Optional[str] = None) -> Document:
    """Tick or untick a task. The date goes to doc.done_dates (and the log), not
    into TASKS.md; a ticked task also drops its '(after …)' and '(M#)' markers."""
    t = _need_task(doc, tid)
    drop = ("confirmed", "after", "for") if checked else ("confirmed",)
    markers = [(k, v) for k, v in t.markers if k not in drop]
    lines = list(doc.lines)
    lines[t.line] = render_task_line(t, checked, markers)
    dates = dict(doc.done_dates)
    if checked and date:
        dates[t.id] = date
    elif not checked:
        dates.pop(t.id, None)
    return apply_history(_with_lines(doc, lines), dates, doc.archived_rounds)


def task_details(doc: Document, tid: str) -> List[str]:
    """The task's detail lines (Status, Done when, Plan, notes …), without the task's own indent."""
    t = _need_task(doc, tid)
    out = []
    for line in doc.lines[t.line + 1:t.end]:
        out.append(line[len(t.indent):] if line.startswith(t.indent) else line)
    while out and not out[-1].strip():
        out.pop()
    return out


def collapse_task(doc: Document, tid: str) -> Document:
    """Remove a task's detail lines, so it's one line again. Its feedback
    rounds are kept in the history (they're archived in the log)."""
    t = _need_task(doc, tid)
    if t.end <= t.line + 1:
        return doc
    rounds = dict(doc.archived_rounds)
    if t.rounds:
        rounds[t.id] = t.rounds
    new = _with_lines(doc, doc.lines[: t.line + 1] + doc.lines[t.end:])
    return apply_history(new, doc.done_dates, rounds)


def drop_empty_section(doc: Document, kind: str) -> Document:
    """Remove a section heading (e.g. '## Suggested') once nothing is left under it."""
    sec = doc.section(kind)
    if sec is None or sec.tasks or sec.text_lines or sec.line < 0:
        return doc
    end = sec.line + 1
    while end < sec.end and not doc.lines[end].strip():
        end += 1
    lines = doc.lines[: sec.line] + doc.lines[end:]
    # Don't leave a blank line dangling at the end of the file.
    while len(lines) > 1 and not lines[-1].strip() and not lines[-2].strip():
        lines.pop()
    return _with_lines(doc, lines)


def drop_markers(doc: Document, tid: str, kinds: Tuple[str, ...]) -> Document:
    t = _need_task(doc, tid)
    markers = [(k, v) for k, v in t.markers if k not in kinds]
    if markers == t.markers:
        return doc
    lines = list(doc.lines)
    lines[t.line] = render_task_line(t, t.checked, markers)
    return _with_lines(doc, lines)


def set_status(doc: Document, tid: str, status: Optional[str]) -> Document:
    t = _need_task(doc, tid)
    lines = list(doc.lines)
    existing = t.fields_named("status")
    if existing:
        first = existing[0]
        # Remove duplicates (bottom-up), then set or remove the first one.
        for f in reversed(existing[1:]):
            del lines[f.line:f.end]
        if status is None:
            del lines[first.line:first.end]
        else:
            lines[first.line] = f"{first.indent}{first.bullet} {first.label}: {status}"
    elif status is not None:
        lines.insert(t.line + 1, f"{_detail_indent(doc, t)}- Status: {status}")
    return _with_lines(doc, lines)


def add_field(doc: Document, tid: str, label: str, value: str) -> Document:
    t = _need_task(doc, tid)
    lines = list(doc.lines)
    value = " ".join(value.split())
    lines.insert(t.end, f"{_detail_indent(doc, t)}- {label}: {value}".rstrip())
    return _with_lines(doc, lines)


def approve_plan(doc: Document, tid: str) -> Document:
    t = _need_task(doc, tid)
    p = t.plan
    if p is None:
        raise EditError(f"{tid} has no plan")
    label = re.sub(r"(?i)\s*approved\s*", " ", p.label).strip() or "Plan"
    value = f" {p.value}" if p.value else ""
    lines = list(doc.lines)
    lines[p.line] = f"{p.indent}{p.bullet} {label} (approved):{value}"
    return _with_lines(doc, lines)


def set_milestone_state(doc: Document, mid: str, state: Optional[str], date: Optional[str] = None) -> Document:
    """state: 'current', 'review', 'complete' or None (planned)."""
    ms = doc.milestone(mid)
    if ms is None:
        raise EditError(f"no milestone {mid}")
    markers = [(k, v) for k, v in ms.markers if k not in ("current", "review", "complete")]
    if state in ("current", "review"):
        markers.append((state, None))
    elif state == "complete":
        markers.append(("complete", date))
    heading = f"{ms.hashes} {ms.base}" + "".join(f" ({_marker_text(k, v)})" for k, v in markers)
    lines = list(doc.lines)
    lines[ms.line] = heading
    return _with_lines(doc, lines)


def _insert_point(doc: Document, sec: Section) -> int:
    """Line index just after the section's last task (or last content line)."""
    if sec.tasks:
        return max(t.end for t in sec.tasks)
    last = sec.line + 1
    for i in range(sec.line + 1, sec.end):
        if doc.lines[i].strip():
            last = i + 1
    return last


def _reindent(block: List[str], old: str, new: str) -> List[str]:
    if old == new:
        return list(block)
    return [new + line[len(old):] if line.startswith(old) else line for line in block]


def move_task(doc: Document, tid: str, target_mid: str, after_tid: Optional[str] = None) -> Document:
    """Move a task block (with its details) into a milestone, optionally after another task."""
    t = _need_task(doc, tid)
    block = doc.lines[t.line:t.end]
    old_indent = t.indent
    rest = _with_lines(doc, doc.lines[: t.line] + doc.lines[t.end:])
    target = rest.milestone(target_mid)
    if target is None:
        raise EditError(f"no milestone {target_mid}")
    if after_tid:
        anchor = rest.task(after_tid)
        if anchor is None:
            raise EditError(f"no task {after_tid}")
        pos, indent = anchor.end, anchor.indent
    else:
        pos = _insert_point(rest, target)
        indent = target.tasks[0].indent if target.tasks else ""
    lines = rest.lines[:pos] + _reindent(block, old_indent, indent) + rest.lines[pos:]
    return _with_lines(doc, lines)


def remove_task(doc: Document, tid: str) -> Document:
    t = _need_task(doc, tid)
    return _with_lines(doc, doc.lines[: t.line] + doc.lines[t.end:])


def set_proposed(doc: Document, tid: str, proposed: bool) -> Document:
    t = _need_task(doc, tid)
    markers = [(k, v) for k, v in t.markers if k != "proposed"]
    if proposed:
        markers.append(("proposed", None))
    lines = list(doc.lines)
    lines[t.line] = render_task_line(t, t.checked, markers)
    return _with_lines(doc, lines)


_NBD = re.compile(r"not\s+broken\s+down(?:\s+yet)?\s*[;,:.\-\u2013\u2014]*\s*", re.I)


def clear_not_broken_down(doc: Document, mid: str) -> Document:
    """Remove '(not broken down yet)' from a milestone's heading and notes.
    Extra words in the note are kept: '(not broken down yet; will include X)'
    becomes '(will include X)'."""
    ms = doc.milestone(mid)
    if ms is None:
        raise EditError(f"no milestone {mid}")
    lines = list(doc.lines)
    if ms.has_marker("nbd"):
        markers = [(k, v) for k, v in ms.markers if k != "nbd"]
        lines[ms.line] = f"{ms.hashes} {ms.base}" + "".join(f" ({_marker_text(k, v)})" for k, v in markers)
    for i in sorted(ms.nbd_lines, reverse=True):
        new = _NBD.sub("", lines[i], count=1)
        new = re.sub(r"\(\s*\)\s*", "", new)
        if re.fullmatch(r"[\s()\[\].;,:*_\-]*", new):
            del lines[i]
        else:
            lines[i] = re.sub(r"\(\s+", "(", new).rstrip()
    return _with_lines(doc, lines)


def drop_generated_block(doc: Document) -> Document:
    """Remove the old generated Progress block (a setting tasktrail no longer has)."""
    lines = list(doc.lines)
    span = block_span(lines)
    if not span:
        return doc
    end = span[1] + 1
    if end < len(lines) and not lines[end].strip():
        end += 1
    del lines[span[0]:end]
    return _with_lines(doc, lines)


def set_high_water(doc: Document) -> Document:
    """Record the highest IDs in a hidden comment so removed IDs are never reused."""
    nxt = doc.next_ids()
    body = " ".join(f"{k}{int(v[1:]) - 1}" for k, v in nxt.items() if int(v[1:]) > 1)
    comment = f"<!-- tasktrail: last-ids {body} -->"
    lines = list(doc.lines)
    for i, line in enumerate(lines):
        if _HIGH_WATER.search(line):
            lines[i] = comment
            return _with_lines(doc, lines)
    end = len(lines)
    while end > 0 and not lines[end - 1].strip():
        end -= 1
    tail = lines[end:] or [""]
    lines = lines[:end] + ["", comment] + tail
    return _with_lines(doc, lines)


# --------------------------------------------------------------------------
# Files and hook plumbing
# --------------------------------------------------------------------------


def today() -> str:
    v = os.environ.get("TASKTRAIL_TODAY", "")
    if _DATE.fullmatch(v):
        return v
    return datetime.date.today().isoformat()


def project_dir(hook_input: Optional[dict] = None) -> str:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return env
    if hook_input and isinstance(hook_input.get("cwd"), str) and hook_input["cwd"]:
        return hook_input["cwd"]
    return os.getcwd()


def tasks_path(base: Optional[str] = None) -> str:
    return os.path.join(base or project_dir(), FILENAME)


def load(path: str) -> Tuple[Optional[Document], Optional[str]]:
    """Returns (doc, error). (None, None) means the file doesn't exist."""
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None, None
    except OSError as e:
        return None, f"tasktrail couldn't read TASKS.md ({e.strerror or e})."
    if len(raw) > MAX_BYTES:
        return None, "TASKS.md is larger than 2 MB, so tasktrail skipped it."
    text = raw.decode("utf-8", errors="replace")
    try:
        doc = parse(text)
    except Exception as e:  # never let a hook crash on a parse bug
        return None, f"tasktrail couldn't parse TASKS.md ({type(e).__name__}); it ignored the file this time."
    if "�" in text:
        doc.lossy = True
        doc.warnings.append("TASKS.md isn't valid UTF-8, so tasktrail won't write to it.")
    try:
        import worklog

        apply_history(doc, *worklog.history(os.path.dirname(os.path.abspath(path))))
    except Exception:
        pass  # dates are nice to have; never fail a hook over the log
    try:
        import details

        project = os.path.dirname(os.path.abspath(path))
        for t in doc.tasks:
            if t.id and not t.is_done:
                t.ext_done_when, t.ext_files = details.read(project, t.id)
    except Exception:
        pass
    return doc, None


def save(path: str, doc: Document) -> None:
    if doc.lossy:
        raise EditError("TASKS.md isn't valid UTF-8")
    text = doc.to_text()
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".TASKS.", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        try:
            shutil.copymode(path, tmp)
        except OSError:
            pass
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_hook_input() -> dict:
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.stdout.write("\n")


def clip(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"
