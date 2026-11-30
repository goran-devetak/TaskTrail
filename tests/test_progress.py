import unittest

import progress
from helpers import fixture, tf

SPEC_OVERVIEW = """\
Recipe-sharing app: milestone 2 of 4
M1 Setup          ██████████  done
M2 Recipes        ███░░░░░░░  1/4 tasks
M3 User accounts  not broken down yet
M4 Online         not broken down yet

Now:             T4 Post a recipe form, in progress
Next:            T6 Upload a photo with a recipe (after T4, T5)
Waiting on you:  T5 Create image hosting account
Suggestions:     1 waiting for your OK"""


class Overview(unittest.TestCase):
    def test_matches_spec_example(self):
        self.assertEqual(progress.overview(tf.parse(fixture())), SPEC_OVERVIEW)

    def test_legacy_file_reads_the_same(self):
        self.assertEqual(progress.overview(tf.parse(fixture("legacy.md"))), SPEC_OVERVIEW)

    def test_empty_lines_are_left_out(self):
        text = fixture().replace("- [ ] T5 Create image hosting account [you]\n", "")
        text = text[: text.index("## Suggested")]
        ov = progress.overview(tf.parse(text))
        self.assertNotIn("Waiting on you", ov)
        self.assertNotIn("Suggestions", ov)

    def test_bar(self):
        self.assertEqual(progress.bar(0, 4), "░" * 10)
        self.assertEqual(progress.bar(1, 4), "███░░░░░░░")
        self.assertEqual(progress.bar(19, 20), "█" * 9 + "░")  # never full until done
        self.assertEqual(progress.bar(1, 20), "█" + "░" * 9)
        self.assertEqual(progress.bar(4, 4), "█" * 10)

    def test_ready_for_review_and_unapproved_plan(self):
        d = tf.parse(fixture().replace("Status: in progress", "Status: ready for review"))
        self.assertIn("ready for review (`done T4` or `not yet T4: …`)", progress.overview(d))
        d = tf.parse(fixture().replace("Plan (approved):", "Plan:"))
        self.assertIn("plan waiting for your `ok plan`", progress.overview(d))

    def test_warnings_are_listed(self):
        d = tf.parse(fixture().replace("## M2 Recipes (current)", "## M2 Recipes"))
        self.assertIn("! No milestone is marked (current)", progress.overview(d))


class Orientation(unittest.TestCase):
    def test_two_lines(self):
        l1, l2 = progress.orientation(tf.parse(fixture()))
        self.assertEqual(l1, "tasktrail · M2 Recipes · 1/4 done · Now: T4 Post a recipe form, in progress")
        self.assertEqual(l2, "Next: T6 Upload a photo with a recipe (after T4, T5) · Waiting on you: T5 · 1 suggestion")


class StartReport(unittest.TestCase):
    def test_blocked_task_is_named(self):
        r = progress.start_report(tf.parse(fixture()))
        self.assertIn("T6 Upload a photo with a recipe: BLOCKED by T4 (in progress), T5 (to do, [you])", r)
        self.assertIn("Default task (no ID given): T5 Create image hosting account [you], can start", r)
        self.assertIn("T7 Handle very long ingredient lists", r)
        self.assertIn("Already done: T1, T2, T3", r)

    def test_all_blocked(self):
        text = fixture().replace("  - Status: in progress\n", "  - Depends on: T5\n")
        text = text.replace("- [ ] T5 Create image hosting account [you]", "- [ ] T5 Create image hosting account [you] (after T4)")
        r = progress.start_report(tf.parse(text))
        self.assertIn("none can start. First open task T4 is blocked by T5 (to do, [you])", r)


if __name__ == "__main__":
    unittest.main()
