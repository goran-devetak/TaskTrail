import os
import subprocess
import unittest

from helpers import ROOT, tf


class RepoHygiene(unittest.TestCase):
    """Checks the plugin directory runs too: no secret-looking strings, no junk files."""

    def files(self):
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True)
        if out.returncode != 0:
            self.skipTest("not a git checkout")
        return [f for f in out.stdout.split("\n") if f and os.path.exists(os.path.join(ROOT, f))]

    def test_no_secret_looking_strings(self):
        hits = []
        for f in self.files():
            with open(os.path.join(ROOT, f), encoding="utf-8", errors="ignore") as fh:
                for n, line in enumerate(fh, 1):
                    if tf.secret_kinds(line):
                        hits.append(f"{f}:{n}")
        self.assertEqual(hits, [])

    def test_no_junk_files(self):
        junk = [f for f in self.files() if os.path.basename(f) in (".DS_Store", "Thumbs.db", "desktop.ini") or "__pycache__" in f]
        self.assertEqual(junk, [])

    def test_hook_commands_start_at_plugin_root(self):
        import json

        with open(os.path.join(ROOT, "tasktrail", "hooks", "hooks.json")) as fh:
            hooks = json.load(fh)["hooks"]
        for event, groups in hooks.items():
            for g in groups:
                for h in g["hooks"]:
                    cmd = h["command"]
                    self.assertTrue(cmd.startswith('"${CLAUDE_PLUGIN_ROOT}/scripts/'), cmd)
                    script = cmd.strip('"').replace("${CLAUDE_PLUGIN_ROOT}", os.path.join(ROOT, "tasktrail"))
                    self.assertTrue(os.access(script, os.X_OK), f"{script} isn't executable")
