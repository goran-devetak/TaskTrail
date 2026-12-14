import json
import os
import unittest

from helpers import T6_LINE, ProjectCase, fixture, tf

import settings  # noqa: E402


def ctx(out):
    return out["hookSpecificOutput"]["additionalContext"]


def denied(out):
    return isinstance(out, dict) and out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


class V2Case(ProjectCase):
    session = "sess-1"

    def prompt(self, text):
        out, err, code = self.hook(
            "on_prompt.py", {"hook_event_name": "UserPromptSubmit", "prompt": text, "session_id": self.session}
        )
        self.assertEqual(code, 0, err)
        return out

    def config(self, **values):
        os.makedirs(os.path.join(self.dir, ".tasktrail"), exist_ok=True)
        with open(os.path.join(self.dir, ".tasktrail", "config.json"), "w") as f:
            json.dump(values, f)

    def tool(self, script, tool_name, tool_input, **extra):
        payload = {"tool_name": tool_name, "tool_input": tool_input, "session_id": self.session, **extra}
        return self.hook(script, payload)[0]

    def edit(self, path, old, new):
        return self.tool("guard_done.py", "Edit", {"file_path": path, "old_string": old, "new_string": new})

class Settings(V2Case):
    def test_defaults_env_and_project(self):
        values, source, warn = settings.load(self.dir)
        self.assertEqual(values, {"commit_per_task": False})
        os.environ["CLAUDE_PLUGIN_OPTION_COMMIT_PER_TASK"] = "true"
        try:
            self.assertTrue(settings.get(self.dir, "commit_per_task"))
            self.config(commit_per_task=False, strict_plan_mode=True)  # removed settings are ignored
            values, source, _ = settings.load(self.dir)
            self.assertEqual(values, {"commit_per_task": False})
            self.assertEqual(source["commit_per_task"], "project")
        finally:
            del os.environ["CLAUDE_PLUGIN_OPTION_COMMIT_PER_TASK"]

    def test_bad_config_warns(self):
        os.makedirs(os.path.join(self.dir, ".tasktrail"))
        with open(os.path.join(self.dir, ".tasktrail", "config.json"), "w") as f:
            f.write("{nope")
        values, _, warn = settings.load(self.dir)
        self.assertEqual(values, settings.DEFAULTS)
        self.assertIn("couldn't be read", warn)


class OldProgressBlock(V2Case):
    def test_removed_on_next_confirmation(self):
        block = "<!-- tasktrail:progress -->\n```text\nM2 Recipes 1/4\n```\n<!-- /tasktrail:progress -->\n\n"
        self.write(fixture().replace("# Recipe-sharing app\n\n", "# Recipe-sharing app\n\n" + block))
        self.assertEqual(len(self.doc().tasks), len(tf.parse(fixture()).tasks))
        self.prompt("done T4")
        text = self.read()
        self.assertNotIn("tasktrail:progress", text)
        self.assertEqual(text.split("\n")[2], "A web app where people share and search recipes.")

    def test_claude_may_edit_it(self):
        self.assertIsNone(self.edit(self.path, "## Later\n", "## Later\n- an idea\n"))


class TasktrailFiles(V2Case):
    def test_claude_cannot_edit_log(self):
        self.prompt("done T4")
        out = self.edit(os.path.join(self.dir, ".tasktrail", "log.md"), "T4", "T5")
        self.assertTrue(denied(out))

    def test_config_and_task_details_are_editable(self):
        cfg = os.path.join(self.dir, ".tasktrail", "config.json")
        self.assertIsNone(self.tool("guard_done.py", "Write", {"file_path": cfg, "content": '{"commit_per_task": true}'}))
        det = os.path.join(self.dir, ".tasktrail", "tasks", "T4.md")
        self.assertIsNone(self.tool("guard_done.py", "Write", {"file_path": det, "content": "Done when:\n- x\n"}))

    def test_bash_writes_to_tasktrail_files(self):
        import guard_done as g

        for cmd in ("echo '{}' > .tasktrail/config.json", "rm .tasktrail/log.md", "sed -i '' 's/a/b/' .tasktrail/log.md"):
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(g.bash_write_reason(cmd))
        self.assertIsNone(g.bash_write_reason("cat .tasktrail/log.md"))


class Secrets(V2Case):
    def test_blocks_keys_in_tasks_file(self):
        cases = [
            "  - Key: IMAGE_API_KEY=" "sk_" "live_abc123DEF456ghi789",
            "  - Token: ghp_" + "a1B2" * 9,
            "  - DB: postgres://app:" "Sup3rS3cret@db.example.com/app",
            "  - AWS: " "AKIA" "ABCDEFGHIJKLMNOP",
        ]
        for line in cases:
            with self.subTest(line=line):
                out = self.edit(self.path, T6_LINE, T6_LINE + line + "\n")
                self.assertTrue(denied(out))
                reason = out["hookSpecificOutput"]["permissionDecisionReason"]
                self.assertIn("into TASKS.md", reason)
                value = line.split(":", 1)[1].strip().split("=")[-1].split("//")[-1]
                self.assertNotIn(value, reason)

    def test_variable_names_are_fine(self):
        new = "- [ ] T5 Create image hosting account\n  - Steps for you:\n    1. Put the key in `.env` as `STRIPE_API_KEY`\n"
        self.assertIsNone(self.edit(self.path, "- [ ] T5 Create image hosting account\n", new))

    def test_existing_secret_does_not_block_other_edits_but_warns(self):
        self.write(fixture().replace("## Later\n", "## Later\n- old note token" ": abcdef1234567890xyz\n"))
        self.assertIsNone(self.edit(self.path, "Status: in progress", "Status: ready for review"))
        d = self.doc()
        warning = next(w for w in d.warnings if "secret" in w)
        line_no = self.read().split("\n").index("- old note token" ": abcdef1234567890xyz") + 1
        self.assertIn(f"line {line_no}", warning)
        self.assertNotIn("abcdef1234567890xyz", warning)


class SessionFacts(V2Case):
    def test_files_in_session_context(self):
        out, err, code = self.hook("inject_context.py", {"hook_event_name": "SessionStart", "source": "startup"})
        c = ctx(out)
        self.assertIn(".tasktrail/log.md", c)
        self.assertIn(".tasktrail/tasks/T#.md", c)
        self.assertNotIn("Strict plan mode", c)


if __name__ == "__main__":
    unittest.main()
