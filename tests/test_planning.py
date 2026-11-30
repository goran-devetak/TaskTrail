import os
import unittest

from helpers import M3_GOAL, T6_LINE, T7_LINE, TODAY, ProjectCase, fixture, tf

import progress  # noqa: E402

PROPOSED_M3 = M3_GOAL + """- [ ] T8 Sign-up form (proposed)
- [ ] T9 Email provider account [you] (after T8) (proposed)
"""


def ctx(out):
    return out["hookSpecificOutput"]["additionalContext"]


class Base(ProjectCase):
    def prompt(self, text):
        out, err, code = self.hook("on_prompt.py", {"hook_event_name": "UserPromptSubmit", "prompt": text})
        self.assertEqual(code, 0, err)
        return out

    def finish_m2(self):
        for t in ("T4", "T5", "T6"):
            self.prompt(f"done {t}")

    def propose_m3(self):
        text = self.read()
        self.assertIn(M3_GOAL, text)
        self.write(text.replace(M3_GOAL, PROPOSED_M3))


class ApproveSuggestion(Base):
    def test_default_goes_to_current_milestone_end(self):
        out = self.prompt("approve T7")
        d = self.doc()
        t7 = d.task("T7")
        self.assertEqual(t7.section.mid, "M2")
        self.assertTrue(t7.is_real)
        self.assertEqual([t.id for t in d.milestone("M2").tasks], ["T3", "T4", "T5", "T6", "T7"])
        self.assertEqual(d.suggestions, [])
        text = self.read()
        self.assertIn(T6_LINE + "- [ ] T7 Handle very long ingredient lists\n", text)  # '(M2)' dropped
        self.assertNotIn("## Suggested", text)  # no empty section left behind
        self.assertIn("It's a real task now", ctx(out))
        self.assertEqual(out["systemMessage"], "tasktrail: T7 approved into M2.")

    def test_after(self):
        self.prompt("approve T7 after T5")
        d = self.doc()
        self.assertEqual([t.id for t in d.milestone("M2").tasks], ["T3", "T4", "T5", "T7", "T6"])
        self.assertEqual(d.task("T6").depends, ["T4", "T5"])
        self.assertIn(T6_LINE, self.read())

    def test_in_other_milestone(self):
        out = self.prompt("approve T7 in M3")
        d = self.doc()
        self.assertEqual(d.task("T7").section.mid, "M3")
        self.assertIn("waits there until M3 comes up", ctx(out))
        self.assertIn("M3 User accounts  not started (1 task so far)", progress.overview(d))

    def test_milestone_hint_in_suggestion(self):
        self.write(fixture().replace(T7_LINE, T7_LINE.replace("(M2)", "(M3)")))
        self.prompt("approve T7")
        self.assertEqual(self.doc().task("T7").section.mid, "M3")
        self.assertIn(M3_GOAL + "- [ ] T7 Handle very long ingredient lists\n", self.read())

    def test_explicit_placement_beats_hint(self):
        # The older wording of a hint still works.
        self.write(fixture().replace(T7_LINE, "- [ ] T7 Handle very long ingredient lists (found while working on T4; for M3)"))
        self.prompt("approve T7 in M2")
        self.assertEqual(self.doc().task("T7").section.mid, "M2")

    def test_reopens_milestone_in_review(self):
        self.finish_m2()
        self.assertTrue(self.doc().milestone("M2").review)
        self.prompt("approve T7")
        d = self.doc()
        self.assertEqual(d.task("T7").section.mid, "M2")
        self.assertIn("## M2 Recipes (current)", self.read())

    def test_errors(self):
        cases = {
            "approve T99": "there's no task T99",
            "approve T4": "T4 is already a task in M2",
            "approve T7 after T5 in M3": "T5 is in M2, not M3",
            "approve T7 in M9": "there's no milestone M9",
            "approve T7 in M1": "M1 is already done",
            "approve T7 after T42": "'T42' isn't a task in a milestone",
        }
        for text, msg in cases.items():
            with self.subTest(text=text):
                out = self.prompt(text)
                self.assertEqual(out.get("decision"), "block", out)
                self.assertIn(msg, out["reason"])
        self.assertEqual(self.read(), fixture())

    def test_proposed_task_needs_milestone_approval(self):
        self.propose_m3()
        out = self.prompt("approve T8")
        self.assertIn("approve M3", out["reason"])


class RejectSuggestion(Base):
    def test_reject_removes_and_ids_are_not_reused(self):
        out = self.prompt("reject T7: not worth it")
        d = self.doc()
        self.assertIsNone(d.task("T7"))
        self.assertIn("<!-- tasktrail: last-ids T7 M4 D2 -->", self.read())
        self.assertNotIn("## Suggested", self.read())
        self.assertEqual(d.next_ids()["T"], "T8")
        self.assertIn("not worth it", ctx(out))
        self.assertIn("Next free IDs: T8", ctx(out))

    def test_high_water_follows_later_changes(self):
        self.prompt("reject T7")
        text = self.read().replace(T6_LINE, T6_LINE + "- [ ] T12 New\n")
        self.write(text)
        self.prompt("done T4")
        self.assertIn("last-ids T12 M4 D2", self.read())

    def test_reject_real_task_blocks(self):
        out = self.prompt("reject T4")
        self.assertIn("not a suggestion", out["reason"])


class ApproveMilestone(Base):
    def test_after_review_makes_next_current(self):
        self.finish_m2()
        self.propose_m3()
        out = self.prompt("approve M3")
        d = self.doc()
        text = self.read()
        self.assertIn("## M2 Recipes (done)\n", text)
        self.assertIn(
            "## M3 User accounts (current)\n" + M3_GOAL
            + "- [ ] T8 Sign-up form\n- [ ] T9 Email provider account [you] (after T8)\n",
            text,
        )
        self.assertNotIn("(proposed)", text)
        self.assertNotIn(TODAY, text)
        m3 = d.milestone("M3")
        self.assertEqual(m3.goal, M3_GOAL.strip())
        self.assertEqual([t.id for t in m3.real_tasks], ["T8", "T9"])
        self.assertIs(d.current_milestone, m3)
        self.assertEqual(d.milestone("M2").complete_date, TODAY)  # from the log
        c = ctx(out)
        self.assertIn("M2 Recipes is now marked done.", c)
        self.assertIn("M3 User accounts is now the current milestone", c)
        self.assertIn("The next task is T8 Sign-up form", c)
        ov = progress.overview(d)
        self.assertIn("Recipe-sharing app: milestone 3 of 4", ov)
        self.assertIn("M2 Recipes        ██████████  done", ov)

    def test_early_approval_keeps_current_milestone(self):
        self.propose_m3()
        out = self.prompt("approve M3")
        d = self.doc()
        self.assertEqual(d.current_milestone.mid, "M2")
        self.assertEqual([t.id for t in d.milestone("M3").real_tasks], ["T8", "T9"])
        self.assertIn("M2 Recipes is still the current milestone (open: T4, T5, T6)", ctx(out))
        # Later, after M2 is finished, approving M3 again starts it.
        self.finish_m2()
        self.prompt("approve M3")
        self.assertIn("## M3 User accounts (current)", self.read())
        self.assertTrue(self.doc().milestone("M2").complete)

    def test_nothing_to_approve(self):
        out = self.prompt("approve M3")
        self.assertIn("/tasktrail:breakdown M3", out["reason"])
        out = self.prompt("approve M2")
        self.assertIn("already the current milestone", out["reason"])
        out = self.prompt("approve M1")
        self.assertIn("already done", out["reason"])

    def test_not_broken_down_hint_is_kept(self):
        self.write(fixture("legacy.md"))  # the older format, with "(not broken down yet)" notes
        self.finish_m2()
        self.prompt("done M2")
        text = self.read().replace(
            "(not broken down yet; will include server setup [you] and a deploy script [claude])",
            "- [ ] T8 Deploy script [claude] (proposed)\n(not broken down yet; will include server setup [you] and a deploy script [claude])",
        )
        self.write(text)
        self.prompt("approve M4")
        text = self.read()
        self.assertIn("(will include server setup [you] and a deploy script [claude])", text)
        self.assertIn("## M4 Online (current)", text)


class NotBrokenDownNotes(unittest.TestCase):
    def test_variants(self):
        cases = {
            "(not broken down yet)": None,
            "(not broken down yet; will include X)": "(will include X)",
            "(not broken down yet) Likely includes: A, B": "Likely includes: A, B",
            "Not broken down yet.": None,
        }
        for note, expected in cases.items():
            with self.subTest(note=note):
                d = tf.parse(f"# A\n## M1 X (current)\n- [ ] T1 a\n## M2 Y\nGoal: g\n{note}\n")
                d = tf.clear_not_broken_down(d, "M2")
                body = d.lines[d.milestone("M2").line + 1:]
                self.assertEqual([l for l in body if l and not l.startswith("Goal")], [expected] if expected else [])
                self.assertFalse(d.milestone("M2").not_broken_down)


class DoneMilestone(Base):
    def test_open_tasks_block(self):
        out = self.prompt("done M2")
        self.assertIn("still has open tasks (T4, T5, T6)", out["reason"])

    def test_close_review(self):
        self.finish_m2()
        out = self.prompt("done M2")
        d = self.doc()
        self.assertTrue(d.milestone("M2").complete)
        self.assertIsNone(d.current_milestone)
        self.assertIn("Next is M3 User accounts, not broken down yet", ctx(out))
        ov = progress.overview(d)
        self.assertIn("Recipe-sharing app: 2 of 4 milestones done", ov)
        self.assertIn("Next:            break down M3 User accounts (/tasktrail:breakdown M3)", ov)
        self.assertIn("Milestone: none current", ctx(self.prompt("hello")))

    def test_last_milestone(self):
        text = fixture()
        cut = text.index("## M3 User accounts")
        end = text.index("## Suggested")
        self.write(text[:cut] + text[end:])
        self.finish_m2()
        out = self.prompt("done M2")
        self.assertIn("every milestone is done", ctx(out))
        self.assertIn("all 2 milestones done", progress.overview(self.doc()))


class MilestoneReview(Base):
    def test_review_brief_on_last_task(self):
        self.prompt("not yet T4: the error message is missing")
        self.prompt("done T4")
        self.prompt("done T5")
        out = self.prompt("done T6")
        c = ctx(out)
        for needle in (
            "tasktrail marked M2 as (review)",
            "Milestone review data for M2 Recipes (Nov 30)",
            "T4 Post a recipe form (1 'not yet' round)",
            "- Remaining milestones: M3 User accounts: People can sign up",
            "Propose 3–8 one-line tasks for M3 User accounts",
            "`approve M3` makes them real and starts it",
            "`done M2` closes the review",
            "Progress overview:",
            "M2 Recipes        ██████████  4/4 tasks, milestone review",
            "- Suggestions waiting: T7",
        ):
            self.assertIn(needle, c)
        self.assertLess(len(c), 4000)
        self.assertIn("M2 is in its milestone review", ctx(self.prompt("ok, go on")))

    def test_review_brief_when_next_is_proposed(self):
        self.propose_m3()
        self.finish_m2()
        d = self.doc()
        brief = progress.review_brief(d, d.milestone("M2"))
        self.assertIn("M3 User accounts already has proposed tasks; show them.", brief)
        self.assertNotIn("Remaining milestones: M2", brief)


class Reports(ProjectCase):
    initial = None

    def run_cli(self, *args):
        import subprocess
        import sys

        p = subprocess.run(
            [sys.executable, "-B", os.path.join(os.path.dirname(tf.__file__), "progress.py"), *args, "--project", self.dir],
            capture_output=True, text=True, env=self.env,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_init_blank(self):
        open(os.path.join(self.dir, ".gitignore"), "w").close()
        r = self.run_cli("init")
        self.assertIn("TASKS.md: not there yet", r)
        self.assertIn("Folder: BLANK", r)
        self.assertIn(f"Today: {TODAY}", r)
        self.assertIn("Git: not a repository yet", r)

    def test_init_existing_code_and_git(self):
        with open(os.path.join(self.dir, "package.json"), "w") as f:
            f.write("{}")
        os.makedirs(os.path.join(self.dir, ".git"))
        with open(os.path.join(self.dir, ".git", "config"), "w") as f:
            f.write('[remote "origin"]\n\turl = https://user:SECRET@example.com/x.git\n')
        r = self.run_cli("init")
        self.assertIn("HAS EXISTING CODE", r)
        self.assertIn("Project files found: package.json", r)
        self.assertIn("remotes: origin", r)
        self.assertNotIn("SECRET", r)

    def test_init_existing_tasks_file(self):
        self.write(fixture())
        self.assertIn("ALREADY EXISTS", self.run_cli("init"))

    def test_breakdown(self):
        self.write(fixture())
        r = self.run_cli("breakdown")
        self.assertIn("Default milestone to break down (no ID given): M3 User accounts", r)
        self.assertIn("- M4 Online: not broken down yet. Goal: The app runs on a public URL.", r)
        self.assertNotIn("Notes:", r)  # the goal line isn't repeated as a note
        self.assertIn("Next free task ID: T8", r)
        self.assertIn("D1 Stack: Next.js + PostgreSQL", r)


class GuardWithProposals(Base):
    def edit(self, old, new):
        return self.hook(
            "guard_done.py",
            {"tool_name": "Edit", "tool_input": {"file_path": self.path, "old_string": old, "new_string": new}},
        )[0]

    def test_claude_may_write_proposals(self):
        self.assertIsNone(self.edit(M3_GOAL, PROPOSED_M3))

    def test_claude_may_not_approve_them(self):
        self.propose_m3()
        out = self.edit("T8 Sign-up form (proposed)", "T8 Sign-up form")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_claude_may_add_milestone_but_not_make_it_current(self):
        self.assertIsNone(self.edit("## Suggested", "## M5 Polish\nA nicer UI.\n\n## Suggested"))
        out = self.edit("## Suggested", "## M5 Polish (current)\n\n## Suggested")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


class Lifecycle(Base):
    """Section 14 of the spec: from a fresh kickoff file to the second milestone."""

    initial = None

    def test_idea_to_second_milestone(self):
        self.write(
            "# Recipes\n\nShare recipes.\n\n## Decisions\n- D1 Stack: Next.js + PostgreSQL\n\n"
            "## M1 Setup (current)\n- [ ] T1 Create GitHub repo [you]\n- [ ] T2 Project skeleton (after T1)\n\n"
            "## M2 Recipes\nUsers can post recipes.\n"
        )
        self.assertEqual(self.doc().goal, "Share recipes.")
        self.prompt("done T1")
        self.write(self.read().replace(
            "- [ ] T2 Project skeleton (after T1)",
            "- [ ] T2 Project skeleton (after T1)\n  - Status: in progress\n  - Done when:\n    - It starts\n"
            "  - Plan:\n    1. scaffold",
        ))
        self.prompt("ok plan")
        self.assertTrue(self.doc().task("T2").plan_approved)
        out = self.prompt("done T2")
        self.assertIn("Propose 3–8 one-line tasks for M2 Recipes", ctx(out))
        self.write(self.read().replace("Users can post recipes.\n", "Users can post recipes.\n- [ ] T3 Recipe model (proposed)\n"))
        self.prompt("approve M2")
        d = self.doc()
        self.assertTrue(d.milestone("M1").complete)
        self.assertIs(d.current_milestone, d.milestone("M2"))
        self.assertEqual(d.next_task()[0].id, "T3")
        self.assertEqual(d.warnings, [])
        # The whole file stays this small.
        self.assertEqual(
            self.read(),
            "# Recipes\n\nShare recipes.\n\n## Decisions\n- D1 Stack: Next.js + PostgreSQL\n\n"
            "## M1 Setup (done)\n- [x] T1 Create GitHub repo [you]\n- [x] T2 Project skeleton\n\n"
            "## M2 Recipes (current)\nUsers can post recipes.\n- [ ] T3 Recipe model\n",
        )


if __name__ == "__main__":
    unittest.main()
