import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "tasktrail", "scripts")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
sys.path.insert(0, SCRIPTS)

import tasks_file as tf  # noqa: E402

TODAY = "2026-11-30"

# Lines of tests/fixtures/example.md that tests anchor their edits to.
T6_LINE = "- [ ] T6 Upload a photo with a recipe (after T4, T5)\n"
T7_LINE = "- [ ] T7 Handle very long ingredient lists (M2)"
M3_GOAL = "People can sign up and only edit their own recipes.\n"


def strip_block(text):
    """TASKS.md text without tasktrail's generated Progress block."""
    lines = text.split("\n")
    span = tf.block_span(lines)
    if not span:
        return text
    end = span[1] + 1
    if end < len(lines) and not lines[end].strip():
        end += 1
    return "\n".join(lines[: span[0]] + lines[end:])


def fixture(name="example.md"):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


class ProjectCase(unittest.TestCase):
    """Each test gets a scratch project folder with a TASKS.md."""

    initial = "example.md"

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="tasktrail-test-")
        self.path = os.path.join(self.dir, "TASKS.md")
        if self.initial:
            shutil.copy(os.path.join(FIXTURES, self.initial), self.path)
        self.env = dict(
            os.environ,
            CLAUDE_PROJECT_DIR=self.dir,
            TASKTRAIL_TODAY=TODAY,
            CLAUDE_PLUGIN_DATA=os.path.join(self.dir, ".plugin-data"),
        )
        for k in list(self.env):
            if k.startswith("CLAUDE_PLUGIN_OPTION_"):
                del self.env[k]

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def read(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def doc(self):
        """The plan as the hooks see it, with the log's history (done dates)."""
        return tf.load(self.path)[0]

    def hook(self, script, payload):
        """Run a hook script like Claude Code does; returns (parsed stdout or text, stderr, code)."""
        p = subprocess.run(
            [sys.executable, "-B", os.path.join(SCRIPTS, script)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            env=self.env,
            cwd=self.dir,
            timeout=20,
        )
        out = p.stdout.strip()
        try:
            parsed = json.loads(out) if out else None
        except ValueError:
            parsed = out
        return parsed, p.stderr, p.returncode
