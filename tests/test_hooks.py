import os
import unittest

from helpers import M3_GOAL, T6_LINE, TODAY, ProjectCase, fixture, strip_block, tf


def ctx(out):
    return out["hookSpecificOutput"]["additionalContext"]


class Confirmations(ProjectCase):
    def prompt(self, text):
        out, err, code = self.hook("on_prompt.py", {"hook_event_name": "UserPromptSubmit", "prompt": text})
        self.assertEqual(code, 0, err)
        return out

    def test_done_ticks_and_names_next(self):
        out = self.prompt("done T4")
        d = self.doc()
        t4 = d.task("T4")
        self.assertTrue(t4.checked)
        self.assertEqual(t4.confirmed_date, TODAY)  # from the log
        self.assertEqual(t4.fields, [])  # one line again
        self.assertIn("- [x] T4 Post a recipe form\n- [ ] T5", self.read())
        self.assertNotIn(TODAY, self.read())
        with open(os.path.join(self.dir, ".tasktrail", "log.md")) as f:
            log = f.read()
        self.assertIn(f"## T4 Post a recipe form\n\nDone {TODAY} (M2 Recipes)\n- Done when:\n", log)
        self.assertIn("- Plan (approved):\n  1. Form component", log)
        self.assertNotIn("Status:", log)
        c = ctx(out)
        self.assertIn("The user confirmed T4", c)
        self.assertIn("The next task is T5", c)
        self.assertEqual(out["systemMessage"], "tasktrail: T4 done.")

    def test_done_case_insensitive_with_trailing_text(self):
        self.prompt("Done t4, nice work!")
        self.assertTrue(self.doc().task("T4").is_done)

    def test_done_last_task_starts_milestone_review(self):
        self.prompt("done T4")
        self.prompt("done T5")
        out = self.prompt("done T6")
        d = self.doc()
        self.assertIn("## M2 Recipes (review)", self.read())
        self.assertTrue(d.milestone("M2").review)
        self.assertIn("milestone review comes next", ctx(out))

    def test_done_errors_block(self):
        cases = {
            "done T99": "there's no task T99",
            "done T7": "T7 is still a suggestion",
            "done T1": "T1 is already done.",
        }
        for text, msg in cases.items():
            with self.subTest(text=text):
                out = self.prompt(text)
                self.assertEqual(out["decision"], "block")
                self.assertIn(msg, out["reason"])
        self.assertEqual(self.read(), fixture())

    def test_done_proposed_blocks(self):
        self.write(fixture().replace(M3_GOAL, M3_GOAL + "- [ ] T8 Sign-up form (proposed)\n", 1))
        out = self.prompt("done T8")
        self.assertIn("only proposed for M3", out["reason"])

    def test_not_yet(self):
        self.write(fixture().replace("Status: in progress", "Status: ready for review"))
        out = self.prompt("not yet T4: the error message is missing")
        t4 = self.doc().task("T4")
        self.assertEqual(t4.status, "in progress")
        self.assertEqual(t4.feedback[-1].value, "the error message is missing")
        self.assertIn("the error message is missing", ctx(out))
        self.assertIn("  - Feedback: the error message is missing", self.read())

    def test_done_archives_feedback_rounds(self):
        self.prompt("not yet T4: the error message is missing")
        self.prompt("done T4")
        d = self.doc()
        self.assertEqual(d.task("T4").rounds, 1)
        with open(os.path.join(self.dir, ".tasktrail", "log.md")) as f:
            self.assertIn("- Feedback: the error message is missing", f.read())

    def test_not_yet_after_done_points_to_the_log(self):
        self.prompt("done T4")
        out = self.prompt("not yet T4: broken on mobile")
        t4 = self.doc().task("T4")
        self.assertEqual(t4.status, "in progress")
        self.assertIsNone(t4.confirmed_date)
        self.assertIn("archived in .tasktrail/log.md under T4", ctx(out))

    def test_not_yet_reopens_done_task_and_milestone(self):
        self.prompt("done T4")
        self.prompt("done T5")
        self.prompt("done T6")
        self.prompt("not yet T6 - the upload fails for PNG files")
        d = self.doc()
        self.assertFalse(d.task("T6").is_done)
        self.assertEqual(d.task("T6").status, "in progress")
        self.assertIn("## M2 Recipes (current)", self.read())

    def test_not_yet_without_feedback(self):
        out = self.prompt("not yet T4")
        self.assertIn("asking the user what's missing", ctx(out))

    def test_ok_plan(self):
        self.write(fixture().replace("Plan (approved):", "Plan:"))
        out = self.prompt("ok plan")
        self.assertTrue(self.doc().task("T4").plan_approved)
        self.assertIn("Implementation can start now", ctx(out))
        self.assertEqual(strip_block(self.read()), fixture())

    def test_ok_plan_without_plan_or_task(self):
        self.write(fixture().replace("  - Status: in progress\n", ""))
        out = self.prompt("ok plan")
        self.assertIn("no task is in progress", out["reason"])
        self.write(fixture().replace(T6_LINE, T6_LINE + "  - Status: in progress\n"))
        out = self.prompt("ok plan T6")
        self.assertIn("T6 has no plan", out["reason"])

    def test_normal_prompt_is_untouched(self):
        out = self.prompt("please mark T4 as done")
        self.assertNotIn("decision", out)
        self.assertEqual(self.read(), fixture())
        self.assertIn("Current task: T4 Post a recipe form, status: in progress", ctx(out))


class Reminder(ProjectCase):
    def prompt(self, text="hello"):
        out, err, code = self.hook("on_prompt.py", {"hook_event_name": "UserPromptSubmit", "prompt": text})
        self.assertEqual(code, 0, err)
        return out

    def test_contents(self):
        c = ctx(self.prompt())
        for needle in (
            "Current task: T4 Post a recipe form, status: in progress",
            "Done when: A recipe with title, ingredients and steps can be saved | Empty title shows an error",
            "Plan (approved): Form component | POST /api/recipes endpoint | Validation",
            "Next: T6 Upload a photo with a recipe (after T4, T5)",
            "D1 Stack: Next.js + PostgreSQL",
            "Rules: Write tests for every new function",
            "Next free IDs: T8, M5, D3",
        ):
            self.assertIn(needle, c)
        self.assertLess(len(c), 2500)

    def test_hand_edit_picked_up(self):
        # Reorder: T6 above T5 and drop its dependencies.
        text = fixture().replace(T6_LINE, "")
        text = text.replace("- [ ] T5 Create", "- [ ] T6 Upload a photo with a recipe\n- [ ] T5 Create")
        self.write(text)
        c = ctx(self.prompt())
        self.assertIn("Next: T6 Upload a photo with a recipe\n", c)

    def test_quick_prefix(self):
        c = ctx(self.prompt("quick: what does slugify do?"))
        self.assertIn("starts with `quick:`", c)

    def test_unapproved_plan_note(self):
        self.write(fixture().replace("Plan (approved):", "Plan:"))
        self.assertIn("Code changes wait until the user types `ok plan`", ctx(self.prompt()))

    def test_no_file_is_silent(self):
        os.remove(self.path)
        out, err, code = self.hook("on_prompt.py", {"prompt": "hi"})
        self.assertEqual((out, code), (None, 0))

    def test_malformed_file_warns(self):
        self.write("\n".join(l for l in fixture().splitlines() if not l.startswith("#")))
        out = self.prompt()
        self.assertIn("no milestone headings", ctx(out))

    def test_binary_garbage_does_not_crash(self):
        with open(self.path, "wb") as f:
            f.write(b"\xff\xfe\x00## M1 \x80 (current)\n- [ ] T1 \xc3")
        out = self.prompt("done T1")
        self.assertEqual(out["decision"], "block")
        self.assertIn("isn't valid UTF-8", out["reason"])


class SessionStart(ProjectCase):
    def start(self, source="startup"):
        out, err, code = self.hook("inject_context.py", {"hook_event_name": "SessionStart", "source": source})
        self.assertEqual(code, 0, err)
        return out

    def test_contents(self):
        out = self.start()
        c = ctx(out)
        self.assertIn("Only the user marks tasks done", c)
        self.assertIn("M2 Recipes        ███░░░░░░░  1/4 tasks", c)
        self.assertIn("already saw this orientation", c)
        self.assertEqual(len(out["systemMessage"].split("\n")), 2)
        self.assertLess(len(c), 3000)

    def test_compact_skips_orientation(self):
        out = self.start("compact")
        self.assertNotIn("systemMessage", out)
        self.assertNotIn("already saw this orientation", ctx(out))

    def test_no_file(self):
        os.remove(self.path)
        self.assertIn("/tasktrail:init", ctx(self.start()))

    def test_unreadable_garbage(self):
        self.write("")
        out = self.start()
        self.assertIn("no milestone headings", ctx(out))


if __name__ == "__main__":
    unittest.main()
