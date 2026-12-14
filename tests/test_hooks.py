import os
import unittest

from helpers import M3_GOAL, T6_LINE, TODAY, ProjectCase, fixture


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
        self.assertIn("The user finished T4", c)
        self.assertIn("The next task is T5", c)
        self.assertEqual(out["systemMessage"], "✓ T4 Post a recipe form done · M2 Recipes █████░░░░░ 2/4 · Next: T5 Create image hosting account")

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
        self.assertIn("finishes M2 Recipes (milestone 2 of 4)!", out["systemMessage"])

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

    def test_reopen(self):
        for t in ("done T4", "done T5", "done T6"):
            self.prompt(t)
        out = self.prompt("reopen T6: the upload fails for PNG files")
        t6 = self.doc().task("T6")
        self.assertEqual((t6.is_done, t6.status, t6.confirmed_date), (False, "in progress", None))
        self.assertIn("## M2 Recipes (current)", self.read())
        self.assertIn("  - Note: the upload fails for PNG files", self.read())
        self.assertIn(".tasktrail/log.md under T6", ctx(out))

    def test_reopen_keeps_the_current_task(self):
        self.prompt("reopen T3")
        d = self.doc()
        self.assertEqual(d.current_task.id, "T4")
        self.assertFalse(d.task("T3").is_done)

    def test_reopen_open_task_blocks(self):
        self.assertIn("nothing to reopen", self.prompt("reopen T4")["reason"])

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
            "The user writes the code.",
            "Next: T5 Create image hosting account",
            "Rules: Write tests for every new function",
            "Next free IDs: T8, M5",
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
