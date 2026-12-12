"""v0.5: task details in .tasktrail/tasks/T#.md, a one-sentence header, the board redesign."""
import os
import subprocess
import sys
import unittest

from helpers import ProjectCase, fixture, tf

import board  # noqa: E402
import details  # noqa: E402

# The example fixture with T4's "Done when" taken out of TASKS.md.
SLIM = fixture().replace(
    "  - Done when:\n"
    "    - A recipe with title, ingredients and steps can be saved\n"
    "    - Empty title shows an error\n",
    "",
)
DETAIL = """# T4 Post a recipe form

Done when:
- A recipe can be saved
- Empty title shows an error

Files: src/form.js, src/api/
"""


class V5Case(ProjectCase):
    session = "sess-5"

    def setUp(self):
        super().setUp()
        self.write(SLIM)

    def detail(self, text=DETAIL, tid="T4"):
        p = details.path(self.dir, tid)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        return p

    def prompt(self, text):
        out, err, code = self.hook(
            "on_prompt.py", {"hook_event_name": "UserPromptSubmit", "prompt": text, "session_id": self.session}
        )
        self.assertEqual(code, 0, err)
        return out


class DetailFile(V5Case):
    def test_fixture_has_no_done_when(self):
        self.assertNotIn("Done when", SLIM)
        self.assertEqual(self.doc().task("T4").done_when, [])

    def test_parse(self):
        dw, files = details.parse("Done when:\n- a\n* b\n\nFiles:\n- `x.js`\n- y/, z/**/*.py\n")
        self.assertEqual(dw, ["a", "b"])
        self.assertEqual(files, ["x.js", "y/", "z/**/*.py"])
        self.assertEqual(details.read(self.dir, "../etc"), ([], []))

    def test_loaded_into_task_and_reminder(self):
        self.detail()
        t = self.doc().task("T4")
        self.assertEqual(t.done_when, ["A recipe can be saved", "Empty title shows an error"])
        self.assertEqual(t.expected_files, ["src/form.js", "src/api/"])
        c = self.prompt("hi")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Done when: A recipe can be saved | Empty title shows an error", c)
        self.assertIn("T4 expects to touch: src/form.js | src/api/", c)

    def test_drift_uses_detail_files(self):
        self.detail()
        os.makedirs(os.path.join(self.dir, "src"))
        other = os.path.join(self.dir, "src", "other.js")
        open(other, "w").close()
        out = self.hook("log_edit.py", {"tool_name": "Edit", "tool_input": {"file_path": other}, "session_id": self.session})[0]
        self.assertIn("isn't in T4's Files list", out["systemMessage"])

    def test_done_archives_and_removes(self):
        p = self.detail()
        self.prompt("done T4")
        self.assertFalse(os.path.exists(p))
        with open(os.path.join(self.dir, ".tasktrail", "log.md")) as f:
            log = f.read()
        self.assertIn("- Done when:\n  - A recipe can be saved", log)
        self.assertIn("- Files: src/form.js, src/api/", log)
        self.assertIn("Plan (approved):", log)


class Header(unittest.TestCase):
    def test_template_is_one_sentence(self):
        with open(os.path.join(os.path.dirname(tf.__file__), "..", "templates", "TASKS.md")) as f:
            text = f.read()
        self.assertNotIn("First version", text)
        self.assertNotIn("Not now", text)
        self.assertEqual(tf.parse(text).goal, "What it is and who it's for, in one sentence.")


class BoardPage(V5Case):
    def render(self):
        return board.render(self.doc(), self.dir, "2026-11-30 10:00")

    def test_current_task_card(self):
        self.detail()
        page = self.render()
        self.assertIn("T4 Post a recipe form</p>", page)
        self.assertIn('<span class="pill">In progress</span>', page)
        self.assertIn("<span>Empty title shows an error</span>", page)
        self.assertIn("<li>POST /api/recipes endpoint</li>", page)
        self.assertNotIn("class=\"banner\"", page)

    def test_ready_for_review_ticks_conditions(self):
        self.detail()
        self.write(SLIM.replace("Status: in progress", "Status: ready for review"))
        page = self.render()
        self.assertIn("Ready for your review", page)
        self.assertEqual(page.count('<li class="met">'), 2)

    def test_journey_and_celebration(self):
        text = SLIM.replace("## M2 Recipes (current)", "## M2 Recipes (done 2026-11-29)").replace(
            "## M3 User accounts", "## M3 User accounts (current)")
        text = text.replace("- [ ] T4", "- [x] T4").replace("- [ ] T5", "- [x] T5").replace("- [ ] T6", "- [x] T6")
        self.write(text)
        doc = self.doc()
        self.assertAlmostEqual(board.journey(doc), 0.5)
        page = self.render()
        self.assertIn("class=\"banner\" data-celebrate", page)
        self.assertIn("M2 Recipes is complete", page)
        page_later = board.render(doc, self.dir, "2026-12-20 10:00")
        self.assertNotIn("class=\"banner\"", page_later)

    def test_cli(self):
        p = subprocess.run(
            [sys.executable, "-B", os.path.join(os.path.dirname(tf.__file__), "progress.py"), "board", "--project", self.dir],
            capture_output=True, text=True, env=self.env,
        )
        self.assertIn("Open: file://", p.stdout)


if __name__ == "__main__":
    unittest.main()
