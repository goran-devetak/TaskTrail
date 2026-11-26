import random
import unittest

from helpers import fixture, tf


class ParseExample(unittest.TestCase):
    def setUp(self):
        self.doc = tf.parse(fixture())

    def test_round_trip_is_exact(self):
        self.assertEqual(self.doc.to_text(), fixture())

    def test_no_warnings(self):
        self.assertEqual(self.doc.warnings, [])

    def test_title_goal_rules_decisions(self):
        d = self.doc
        self.assertEqual(d.title, "Recipe-sharing app")
        self.assertIn("search by ingredient", d.goal)
        self.assertEqual(d.rules, ["Write tests for every new function"])
        self.assertEqual([x.id for x in d.decisions], ["D1", "D2"])

    def test_milestones(self):
        ms = self.doc.milestones
        self.assertEqual([m.mid for m in ms], ["M1", "M2", "M3", "M4"])
        self.assertEqual(ms[0].name, "Setup")
        self.assertTrue(ms[0].complete)
        self.assertEqual(ms[0].complete_date, "2026-11-27")
        self.assertEqual(ms[0].start_date, "2026-11-26")
        self.assertIs(self.doc.current_milestone, ms[1])
        self.assertTrue(ms[2].not_broken_down)
        self.assertIn("sign up", ms[2].goal)

    def test_tasks(self):
        d = self.doc
        t4 = d.task("T4")
        self.assertEqual(t4.title, "Post a recipe form")
        self.assertEqual(t4.who, "claude")
        self.assertEqual(t4.status, "in progress")
        self.assertTrue(t4.plan_approved)
        self.assertEqual(len(t4.done_when), 2)
        self.assertEqual(d.task("T6").depends, ["T4", "T5"])
        self.assertTrue(d.task("T1").is_done)
        self.assertEqual(d.task("T1").confirmed_date, "2026-11-26")
        self.assertIs(d.current_task, t4)
        self.assertTrue(d.task("T7").is_suggestion)
        self.assertEqual([t.id for t in d.suggestions], ["T7"])

    def test_next_task_and_ids(self):
        d = self.doc
        nxt, unmet = d.next_task()
        self.assertEqual((nxt.id, unmet), ("T5", []))
        nxt, unmet = d.next_task(skip_you=True)
        self.assertEqual((nxt.id, unmet), ("T6", ["T4", "T5"]))
        self.assertEqual(d.next_ids(), {"T": "T8", "M": "M5", "D": "D3"})
        self.assertEqual([t.id for t in d.waiting_on_you()], ["T5"])


class Tolerance(unittest.TestCase):
    def test_hand_edit_variants(self):
        text = """# App

## m1: Setup (Current)
* [X] t1 Repo [You] (Confirmed 2026-01-02)
+ [ ] T2   Skeleton [CLAUDE]


    - status: In-Progress
    - Plan:
        - step one
- [ ] Task without id [claude]
- [ ] T3 Later thing
  - depends: t2

### Notes inside M1 (sub-heading, not a section)
- [ ] T4 Still in M1
"""
        d = tf.parse(text)
        self.assertEqual(d.current_milestone.mid, "M1")
        self.assertTrue(d.task("T1").is_done)
        self.assertEqual(d.task("T1").who, "you")
        self.assertEqual(d.task("T2").status, "in progress")
        self.assertFalse(d.task("T2").plan_approved)
        self.assertEqual(d.task("T3").depends, ["T2"])
        self.assertEqual(d.task("T4").section.mid, "M1")
        self.assertTrue(any("without an ID" in w for w in d.warnings))

    def test_deleted_headings(self):
        text = "\n".join(l for l in fixture().splitlines() if not l.startswith("#"))
        d = tf.parse(text)
        self.assertEqual(d.milestones, [])
        self.assertTrue(any("no milestone headings" in w for w in d.warnings))
        self.assertIsNone(d.current_milestone)

    def test_ids_survive_deleted_headings(self):
        d = tf.parse("\n".join(l for l in fixture().splitlines() if not l.startswith("#")))
        self.assertEqual(d.next_ids()["D"], "D3")
        self.assertEqual(d.next_ids()["T"], "T8")

    def test_no_current_marker_is_inferred(self):
        d = tf.parse(fixture().replace("## M2 Recipes (current)", "## M2 Recipes"))
        self.assertEqual(d.current_milestone.mid, "M2")
        self.assertTrue(d.current_milestone_inferred)
        self.assertTrue(any("treating M2" in w for w in d.warnings))

    def test_code_fences_and_comments_are_ignored(self):
        text = "# A\n## M1 X (current)\n```\n- [ ] T9 not a task\n```\n<!--\n- [ ] T8 nope\n-->\n- [ ] T1 real\n"
        d = tf.parse(text)
        self.assertEqual([t.id for t in d.tasks], ["T1"])

    def test_crlf_and_bom_round_trip(self):
        text = "﻿# A\r\n## M1 X (current)\r\n- [ ] T1 a [claude]\r\n"
        d = tf.parse(text)
        self.assertEqual(d.to_text(), text)
        d2 = tf.set_checked(d, "T1", True, "2026-01-01")
        self.assertEqual(d2.to_text(), "﻿# A\r\n## M1 X (current)\r\n- [x] T1 a [claude] (confirmed 2026-01-01)\r\n")

    def test_high_water_mark(self):
        d = tf.parse(fixture() + "\n<!-- tasktrail: last-ids T12 M4 D2 -->\n")
        self.assertEqual(d.next_ids()["T"], "T13")

    def test_random_damage_never_raises(self):
        rnd = random.Random(1234)
        base = fixture().splitlines()
        for _ in range(400):
            lines = list(base)
            for _ in range(rnd.randint(1, 8)):
                op = rnd.choice(["del", "dup", "indent", "trunc", "swap"])
                if not lines:
                    break
                i = rnd.randrange(len(lines))
                if op == "del":
                    del lines[i]
                elif op == "dup":
                    lines.insert(i, lines[i])
                elif op == "indent":
                    lines[i] = " " * rnd.randint(1, 6) + lines[i]
                elif op == "trunc":
                    lines[i] = lines[i][: rnd.randint(0, len(lines[i]))]
                else:
                    j = rnd.randrange(len(lines))
                    lines[i], lines[j] = lines[j], lines[i]
            text = "\n".join(lines)
            d = tf.parse(text)
            self.assertEqual(d.to_text(), text)
            d.next_task()
            d.next_task(skip_you=True)
            d.next_ids()
            import progress

            progress.overview(d)
            progress.orientation(d)
            progress.start_report(d)


class Writers(unittest.TestCase):
    def setUp(self):
        self.doc = tf.parse(fixture())

    def changed_lines(self, new):
        import difflib

        diff = difflib.ndiff(fixture().splitlines(), new.to_text().splitlines())
        return [l[2:] for l in diff if l.startswith("+ ")]

    def test_set_checked_and_status(self):
        d = tf.set_checked(self.doc, "T4", True, "2026-11-30")
        d = tf.set_status(d, "T4", None)
        t4 = d.task("T4")
        self.assertTrue(t4.is_done)
        self.assertIsNone(t4.field("status"))
        self.assertIn("- [x] T4 Post a recipe form [claude] (confirmed 2026-11-30)", d.to_text())
        self.assertTrue(t4.plan_approved)  # details kept

    def test_status_insert_and_feedback(self):
        d = tf.set_status(self.doc, "T6", "in progress")
        d = tf.add_field(d, "T6", "Feedback (2026-11-30)", "needs a size limit")
        t6 = d.task("T6")
        self.assertEqual(t6.status, "in progress")
        self.assertEqual(t6.depends, ["T4", "T5"])
        self.assertEqual(t6.feedback[0].value, "needs a size limit")
        self.assertEqual(
            self.changed_lines(d), ["  - Status: in progress", "  - Feedback (2026-11-30): needs a size limit"]
        )

    def test_approve_plan(self):
        text = fixture().replace("  - Plan (approved):", "  - Plan:")
        d = tf.parse(text)
        self.assertFalse(d.task("T4").plan_approved)
        d = tf.approve_plan(d, "T4")
        self.assertTrue(d.task("T4").plan_approved)
        self.assertEqual(d.to_text(), fixture())

    def test_milestone_state(self):
        d = tf.set_milestone_state(self.doc, "M2", "review")
        self.assertIn("## M2 Recipes (review)", d.to_text())
        self.assertTrue(d.milestone("M2").review)
        self.assertIs(d.current_milestone, d.milestone("M2"))
        d = tf.set_milestone_state(d, "M2", "complete", "2026-12-01")
        self.assertIn("## M2 Recipes (complete 2026-12-01)", d.to_text())


if __name__ == "__main__":
    unittest.main()
