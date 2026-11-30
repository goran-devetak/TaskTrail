import json
import os
import unittest

from helpers import T6_LINE, TODAY, ProjectCase, fixture, strip_block, tf

import progress  # noqa: E402
import settings  # noqa: E402
import worklog  # noqa: E402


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

    def src(self, name="app.js", text="console.log(1)\n"):
        path = os.path.join(self.dir, "src", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path


class Settings(V2Case):
    def test_defaults_env_and_project(self):
        values, source, warn = settings.load(self.dir)
        self.assertEqual(values, settings.DEFAULTS)
        os.environ["CLAUDE_PLUGIN_OPTION_STRICT_PLAN_MODE"] = "true"
        try:
            self.assertTrue(settings.get(self.dir, "strict_plan_mode"))
            self.config(strict_plan_mode=False)
            values, source, _ = settings.load(self.dir)
            self.assertFalse(values["strict_plan_mode"])
            self.assertEqual(source["strict_plan_mode"], "project")
        finally:
            del os.environ["CLAUDE_PLUGIN_OPTION_STRICT_PLAN_MODE"]

    def test_bad_config_warns(self):
        os.makedirs(os.path.join(self.dir, ".tasktrail"))
        with open(os.path.join(self.dir, ".tasktrail", "config.json"), "w") as f:
            f.write("{nope")
        values, _, warn = settings.load(self.dir)
        self.assertEqual(values, settings.DEFAULTS)
        self.assertIn("couldn't be read", warn)


class ProgressBlock(V2Case):
    def test_written_after_confirmation_and_replaced(self):
        self.config(progress_block=True)
        self.prompt("done T4")
        text = self.read()
        lines = text.split("\n")
        self.assertEqual(lines[0], "# Recipe-sharing app")
        self.assertEqual(lines[1], "")
        self.assertEqual(lines[2], "<!-- tasktrail:progress -->")
        self.assertEqual(lines[3], "```text")
        self.assertIn("M2 Recipes        █████░░░░░  2/4 tasks", text)
        self.assertNotIn(TODAY, text)
        self.prompt("done T5")
        text = self.read()
        self.assertEqual(text.count("<!-- tasktrail:progress"), 1)
        self.assertIn("3/4 tasks", text)
        # The rest of the file is untouched apart from the confirmations.
        d = self.doc()
        self.assertEqual(d.warnings, [])
        self.assertEqual([t.id for t in d.tasks], ["T1", "T2", "T3", "T4", "T5", "T6", "T7"])
        self.assertEqual(d.goal, tf.parse(fixture()).goal)
        self.assertEqual(strip_block(text).split("\n")[2], "A web app where people share and search recipes.")

    def test_off_by_default(self):
        self.prompt("done T4")
        self.assertNotIn("tasktrail:progress", self.read())

    def test_claude_cannot_edit_it(self):
        self.config(progress_block=True)
        self.prompt("done T4")
        out = self.edit(self.path, "2/4 tasks", "4/4 tasks")
        self.assertTrue(denied(out))
        self.assertIn("Progress block", out["hookSpecificOutput"]["permissionDecisionReason"])
        # Other edits stay allowed.
        self.assertIsNone(self.edit(self.path, "## Later\n", "## Later\n- an idea\n"))

    def test_no_title(self):
        d = tf.parse(fixture().replace("# Recipe-sharing app\n\n", ""))
        d = progress.with_progress_block(d, TODAY)
        self.assertTrue(d.lines[0].startswith("<!-- tasktrail:progress"))
        self.assertEqual(d.current_milestone.mid, "M2")


class WorkLog(V2Case):
    def post(self, path, tool="Edit", response=None):
        return self.hook(
            "log_edit.py",
            {"tool_name": tool, "tool_input": {"file_path": path}, "tool_response": response or {}, "session_id": self.session},
        )

    def log(self):
        with open(os.path.join(self.dir, ".tasktrail", "log.md")) as f:
            return f.read()

    def test_logs_under_current_task(self):
        a = self.src("a.js")
        self.post(a, "Write", {"type": "create"})
        self.post(a)
        self.post(self.src("b.js"))
        log = self.log()
        self.assertIn("## T4 Post a recipe form", log)
        self.assertRegex(log, r"- `src/a\.js` · created · 2 changes · " + TODAY + r" \d\d:\d\d → " + TODAY)
        self.assertRegex(log, r"- `src/b\.js` · edited · 1 change · " + TODAY)
        self.assertEqual(worklog.files_for(self.dir, "T4"), ["src/a.js", "src/b.js"])
        out = self.prompt("hello")
        self.assertIn("Files changed for T4 so far (work log): src/a.js | src/b.js", ctx(out))

    def test_outside_any_task_and_skips(self):
        self.write(fixture().replace("  - Status: in progress\n", ""))
        self.post(self.src("c.js"))
        self.post(self.path)  # TASKS.md itself isn't logged
        log = self.log()
        self.assertIn("## Outside any task", log)
        self.assertNotIn("TASKS.md", log)

    def test_no_tasks_file_no_log(self):
        os.remove(self.path)
        self.post(self.src("d.js"))
        self.assertFalse(os.path.exists(os.path.join(self.dir, ".tasktrail")))

    def test_update_keeps_other_sections(self):
        lines = worklog.update([], "T1", "One", "x.js", True, "2026-01-01 10:00")
        lines = worklog.update(lines, "T2", "Two", "y.js", False, "2026-01-02 10:00")
        lines = worklog.update(lines, "T1", "One (renamed)", "x.js", False, "2026-01-03 10:00")
        text = "\n".join(lines)
        self.assertEqual(text.count("## T1"), 1)
        self.assertIn("- `x.js` · created · 2 changes · 2026-01-01 10:00 → 2026-01-03 10:00", text)

    def test_claude_cannot_edit_log(self):
        self.post(self.src("a.js"))
        out = self.edit(os.path.join(self.dir, ".tasktrail", "log.md"), "src/a.js", "src/z.js")
        self.assertTrue(denied(out))


class StrictMode(V2Case):
    def unapproved(self):
        self.write(fixture().replace("Plan (approved):", "Plan:"))

    def test_off_by_default(self):
        self.unapproved()
        self.assertIsNone(self.edit(self.src(), "1", "2"))

    def test_blocks_until_ok_plan(self):
        self.config(strict_plan_mode=True)
        self.unapproved()
        path = self.src()
        out = self.edit(path, "1", "2")
        self.assertTrue(denied(out))
        self.assertIn("T4's plan isn't approved yet", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.edit(self.path, "## Later\n", "## Later\n- x\n"))  # TASKS.md stays editable
        self.prompt("ok plan")
        self.assertIsNone(self.edit(path, "1", "2"))

    def test_no_current_task_and_you_task(self):
        self.config(strict_plan_mode=True)
        self.write(fixture().replace("  - Status: in progress\n", ""))
        out = self.edit(self.src(), "1", "2")
        self.assertIn("no task is in progress", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.write(fixture().replace("  - Status: in progress\n", "").replace(
            "- [ ] T5 Create image hosting account [you]", "- [ ] T5 Create image hosting account [you]\n  - Status: in progress"))
        out = self.edit(self.src(), "1", "2")
        self.assertIn("[you] task", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_quick_message_and_outside_project(self):
        self.config(strict_plan_mode=True)
        self.unapproved()
        path = self.src()
        self.prompt("quick: rename the variable in src/app.js")
        self.assertIsNone(self.edit(path, "1", "2"))
        self.prompt("thanks, back to T4")
        self.assertTrue(denied(self.edit(path, "1", "2")))
        outside = os.path.join(os.path.dirname(self.dir), "elsewhere.txt")
        self.assertIsNone(self.edit(outside, "a", "b"))

    def test_config_cannot_be_loosened_by_claude(self):
        self.config(strict_plan_mode=True)
        cfg = os.path.join(self.dir, ".tasktrail", "config.json")
        out = self.tool("guard_done.py", "Write", {"file_path": cfg, "content": '{"strict_plan_mode": false}'})
        self.assertTrue(denied(out))
        out = self.tool("guard_done.py", "Write", {"file_path": cfg, "content": "garbage"})
        self.assertTrue(denied(out))
        self.assertIsNone(
            self.tool("guard_done.py", "Write", {"file_path": cfg, "content": '{"strict_plan_mode": true, "progress_block": false}'})
        )

    def test_config_can_be_tightened(self):
        cfg = os.path.join(self.dir, ".tasktrail", "config.json")
        self.assertIsNone(self.tool("guard_done.py", "Write", {"file_path": cfg, "content": '{"strict_plan_mode": true}'}))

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
        new = "- [ ] T5 Create image hosting account [you]\n  - Steps for you:\n    1. Put the key in `.env` as `STRIPE_API_KEY`\n"
        self.assertIsNone(self.edit(self.path, "- [ ] T5 Create image hosting account [you]\n", new))

    def test_existing_secret_does_not_block_other_edits_but_warns(self):
        self.write(fixture().replace("## Later\n", "## Later\n- old note token" ": abcdef1234567890xyz\n"))
        self.assertIsNone(self.edit(self.path, "Status: in progress", "Status: ready for review"))
        d = self.doc()
        warning = next(w for w in d.warnings if "secret" in w)
        line_no = self.read().split("\n").index("- old note token" ": abcdef1234567890xyz") + 1
        self.assertIn(f"line {line_no}", warning)
        self.assertNotIn("abcdef1234567890xyz", warning)


class ReviewCheck(V2Case):
    def stop(self, message, active=False):
        return self.hook(
            "review_check.py",
            {"hook_event_name": "Stop", "session_id": self.session, "stop_hook_active": active,
             "last_assistant_message": message},
        )[0]

    def set_ready(self):
        self.write(self.read().replace("Status: in progress", "Status: ready for review"))

    def test_reminds_once_when_summary_missing(self):
        self.prompt("finish T4")  # turn starts with T4 in progress
        self.set_ready()
        out = self.stop("Done! T4 is ready for review.")
        self.assertEqual(out["decision"], "block")
        self.assertIn("no review summary", out["reason"])
        self.assertIn("`done T4`", out["reason"])
        self.assertIsNone(self.stop("still no summary", active=True))  # never loops

    def test_summary_present(self):
        self.prompt("finish T4")
        self.set_ready()
        msg = "**What changed:** src/a.js (form)\n**How to test it:** 1. run npm test\n**Uncertain:** none"
        self.assertIsNone(self.stop(msg))

    def test_short_summary_headings(self):
        import review_check

        self.assertTrue(review_check.has_summary("**Changed:**\n- src/a.js: the form\n\n**How to test:**\n1. npm test"))
        self.assertFalse(review_check.has_summary("Nothing changed yet. How to test comes later."))

    def test_only_on_the_transition(self):
        self.set_ready()
        self.prompt("what's a slug?")  # turn starts with T4 already ready for review
        self.assertIsNone(self.stop("A slug is the URL-friendly title."))

    def test_lists_logged_files_and_understanding_check(self):
        self.config(understanding_check=True)
        self.prompt("finish T4")
        self.hook("log_edit.py", {"tool_name": "Edit", "tool_input": {"file_path": self.src("form.js")}})
        self.set_ready()
        out = self.stop("ready for review")
        self.assertIn("src/form.js", out["reason"])
        self.assertIn("questions that check the user understands", out["reason"])

    def test_no_current_task(self):
        self.write(fixture().replace("  - Status: in progress\n", ""))
        self.assertIsNone(self.stop("anything"))


class SessionFacts(V2Case):
    def test_settings_in_session_context(self):
        self.config(strict_plan_mode=True, understanding_check=True)
        out, err, code = self.hook("inject_context.py", {"hook_event_name": "SessionStart", "source": "startup"})
        c = ctx(out)
        self.assertIn("Strict plan mode is on", c)
        self.assertIn("Understanding check is on", c)
        self.assertIn(".tasktrail/log.md", c)


if __name__ == "__main__":
    unittest.main()
