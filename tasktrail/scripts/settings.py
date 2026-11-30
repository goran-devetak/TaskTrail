#!/usr/bin/env python3
"""tasktrail settings and per-session state.

Settings, from strongest to weakest:
  1. the project's .tasktrail/config.json, e.g. {"strict_plan_mode": true}
  2. the plugin's userConfig (CLAUDE_PLUGIN_OPTION_<KEY>, set with /plugin configure
     for an installed plugin; plugins loaded with --plugin-dir don't get these)
  3. the defaults below

Session state (what the current turn started with, whether it's a `quick:`
message) lives in the plugin's data directory, keyed by session id.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from typing import Dict, Optional, Tuple

DEFAULTS: Dict[str, bool] = {
    "strict_plan_mode": False,
    "progress_block": False,
    "understanding_check": False,
    "commit_per_task": False,
}
DIRNAME = ".tasktrail"
CONFIG_NAME = "config.json"
LOG_NAME = "log.md"


def parse_bool(value) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("true", "1", "yes", "on"):
            return True
        if v in ("false", "0", "no", "off", ""):
            return False if v else None
    return None


def tasktrail_dir(project: str) -> str:
    return os.path.join(project, DIRNAME)


def config_path(project: str) -> str:
    return os.path.join(tasktrail_dir(project), CONFIG_NAME)


def log_path(project: str) -> str:
    return os.path.join(tasktrail_dir(project), LOG_NAME)


def load(project: str) -> Tuple[Dict[str, bool], Dict[str, str], Optional[str]]:
    """Returns (values, where each value came from, warning)."""
    values = dict(DEFAULTS)
    source = {k: "default" for k in DEFAULTS}
    for k in DEFAULTS:
        b = parse_bool(os.environ.get("CLAUDE_PLUGIN_OPTION_" + k.upper()))
        if b is not None:
            values[k], source[k] = b, "plugin settings"
    warning = None
    try:
        with open(config_path(project), encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except FileNotFoundError:
        data = {}
    except (OSError, ValueError) as e:
        data = {}
        warning = f"{DIRNAME}/{CONFIG_NAME} couldn't be read ({type(e).__name__}), so tasktrail used its default settings."
    for k in DEFAULTS:
        if k in data:
            b = parse_bool(data[k])
            if b is not None:
                values[k], source[k] = b, "project"
    return values, source, warning


def get(project: str, key: str) -> bool:
    return load(project)[0][key]


# --------------------------------------------------------------------------
# Session state
# --------------------------------------------------------------------------


def _state_dir() -> str:
    base = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not base:
        uid = os.getuid() if hasattr(os, "getuid") else "user"
        base = os.path.join(tempfile.gettempdir(), f"tasktrail-{uid}")
    return os.path.join(base, "sessions")


def _state_file(session_id: Optional[str]) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "unknown")[:120]
    return os.path.join(_state_dir(), safe + ".json")


def load_state(session_id: Optional[str]) -> dict:
    try:
        with open(_state_file(session_id), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(session_id: Optional[str], state: dict) -> None:
    d = _state_dir()
    os.makedirs(d, exist_ok=True)
    path = _state_file(session_id)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, path)
    _cleanup(d)


def _cleanup(d: str, max_age_days: int = 14) -> None:
    cutoff = time.time() - max_age_days * 86400
    try:
        for name in os.listdir(d):
            p = os.path.join(d, name)
            if os.path.getmtime(p) < cutoff:
                os.remove(p)
    except OSError:
        pass
