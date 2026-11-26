import unittest

from helpers import ProjectCase, fixture

import guard_done as g  # noqa: E402 (helpers sets the path)


def denied(out):
    return isinstance(out, dict) and out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"


class FileEdits(ProjectCase):
    def edit(self, old, new, replace_all=False, path=None):
        return self.hook(
            "guard_done.py",
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "Edit",
                "tool_input": {
                    "file_path": path or self.path,
                    "old_string": old,
                    "new_string": new,
                    "replace_all": replace_all,
                },
            },
        )[0]

    def write_tool(self, content, path=None):
        return self.hook(
            "guard_done.py",
            {"tool_name": "Write", "tool_input": {"file_path": path or self.path, "content": content}},
        )[0]

    # --- denied -------------------------------------------------------------
    def test_tick_task(self):
        out = self.edit("- [ ] T4 Post a recipe form", "- [x] T4 Post a recipe form")
        self.assertTrue(denied(out))
        reason = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("Only the user can mark tasks done or approve suggestions.", reason)
        self.assertIn("T4 would be ticked", reason)

    def test_status_done(self):
        self.assertTrue(denied(self.edit("Status: in progress", "Status: done")))

    def test_milestone_complete(self):
        self.assertTrue(denied(self.edit("## M2 Recipes (current)", "## M2 Recipes (complete 2026-11-30)")))

    def test_milestone_review(self):
        self.assertTrue(denied(self.edit("## M2 Recipes (current)", "## M2 Recipes (review)")))

    def test_move_current_milestone(self):
        out = self.edit("## M3 User accounts", "## M3 User accounts (current)")
        self.assertTrue(denied(out))

    def test_suggestion_into_milestone(self):
        text = self.read()
        moved = text.replace("- [ ] T7 Handle very long ingredient lists (found while working on T4)\n", "")
        moved = moved.replace("  - Depends on: T4, T5\n", "  - Depends on: T4, T5\n- [ ] T7 Handle very long ingredient lists\n")
        self.assertTrue(denied(self.write_tool(moved)))

    def test_remove_proposed(self):
        self.write(fixture().replace("(not broken down yet)\n", "- [ ] T8 Sign-up form [claude] (proposed)\n", 1))
        self.assertTrue(denied(self.edit("T8 Sign-up form [claude] (proposed)", "T8 Sign-up form [claude]")))

    def test_approve_plan(self):
        self.write(fixture().replace("Plan (approved):", "Plan:"))
        self.assertTrue(denied(self.edit("  - Plan:", "  - Plan (approved):")))

    def test_write_with_tick(self):
        self.assertTrue(denied(self.write_tool(self.read().replace("- [ ] T5", "- [x] T5"))))

    def test_multiedit(self):
        out = self.hook(
            "guard_done.py",
            {
                "tool_name": "MultiEdit",
                "tool_input": {
                    "file_path": self.path,
                    "edits": [
                        {"old_string": "Status: in progress", "new_string": "Status: ready for review"},
                        {"old_string": "- [ ] T4", "new_string": "- [x] T4"},
                    ],
                },
            },
        )[0]
        self.assertTrue(denied(out))

    def test_lowercase_filename_and_curly_quotes(self):
        self.write(fixture().replace("T6 Upload a photo with a recipe", "T6 Upload a photo with a ’recipe’"))
        out = self.edit("- [ ] T6 Upload a photo with a 'recipe'", "- [x] T6 Upload a photo with a 'recipe'")
        self.assertTrue(denied(out))

    def test_fragment_fallback_when_old_string_missing(self):
        out = self.edit("- [ ] T99 nothing like this", "- [x] T99 nothing like this")
        self.assertTrue(denied(out))

    def test_creating_file_with_done_task(self):
        import os

        os.remove(self.path)
        self.assertTrue(denied(self.write_tool("# A\n## M1 X (current)\n- [x] T1 a [claude]\n")))

    # --- allowed ------------------------------------------------------------
    def test_ready_for_review(self):
        self.assertIsNone(self.edit("Status: in progress", "Status: ready for review"))

    def test_write_plan(self):
        out = self.edit("  - Depends on: T4, T5\n", "  - Depends on: T4, T5\n  - Status: in progress\n  - Plan:\n    1. x\n")
        self.assertIsNone(out)

    def test_add_suggestion_and_later(self):
        out = self.edit("## Later\n", "## Later\n- dark mode later\n")
        self.assertIsNone(out)
        out = self.edit(
            "- [ ] T7 Handle very long ingredient lists (found while working on T4)",
            "- [ ] T7 Handle very long ingredient lists (found while working on T4)\n- [ ] T8 Fix X (found in T4; for M2)",
        )
        self.assertIsNone(out)

    def test_record_decision(self):
        self.assertIsNone(self.edit("- D2 Hosting", "- D3 Images: Cloudinary (2026-11-30; free tier)\n- D2 Hosting"))

    def test_add_task_to_milestone(self):
        self.assertIsNone(self.edit("  - Depends on: T4, T5\n", "  - Depends on: T4, T5\n- [ ] T8 Settings page [claude]\n"))

    def test_create_file_with_current_milestone(self):
        import os

        os.remove(self.path)
        self.assertIsNone(self.write_tool("# A\n## M1 X (current)\n- [ ] T1 a [claude]\n## M2 Y\n(not broken down yet)\n"))

    def test_other_files_ignored(self):
        other = self.path.replace("TASKS.md", "notes.md")
        self.assertIsNone(self.write_tool("- [x] T1 done", path=other))

    def test_untick_is_allowed(self):
        self.assertIsNone(self.edit("- [x] T3 Recipe data model", "- [ ] T3 Recipe data model"))


class BashCommands(unittest.TestCase):
    BLOCK = [
        "sed -i '' 's/- \\[ \\] T2/- [x] T2/' TASKS.md",
        "sed -i 's/\\[ \\] T2/[x] T2/' ./TASKS.md",
        "gsed --in-place 's/x/y/' TASKS.md",
        "perl -pi -e 's/\\[ \\] T2/[x] T2/' TASKS.md",
        "echo '- [x] T9 x' >> TASKS.md",
        "printf 'x' > /some/dir/TASKS.md",
        "cat new.md > TASKS.md",
        "cat <<EOF > TASKS.md\nhello\nEOF",
        "echo x | tee -a TASKS.md",
        "mv /tmp/x.md TASKS.md",
        "sed 's/a/b/' TASKS.md > /tmp/t && mv /tmp/t TASKS.md",
        "cp /tmp/x TASKS.md",
        "rm TASKS.md",
        "python3 -c \"open('TASKS.md','w').write('x')\"",
        "node -e \"require('fs').writeFileSync('TASKS.md','x')\"",
        "python3 - <<'EOF'\nimport pathlib\np = pathlib.Path('TASKS.md')\np.write_text('x')\nEOF",
        "bash -c \"sed -i 's/a/b/' TASKS.md\"",
        "sudo sed -i 's/a/b/' TASKS.md",
        "ls | grep TASKS.md | xargs sed -i 's/a/b/'",
        "git checkout -- TASKS.md",
        "awk -i inplace '{print}' TASKS.md",
        "find . -name TASKS.md -exec sed -i 's/a/b/' {} +",
        "vim TASKS.md",
        "dd if=/tmp/x of=TASKS.md",
        "echo \"$(sed -i 's/a/b/' TASKS.md)\"",
        "truncate -s 0 tasks.md",
    ]
    ALLOW = [
        "cat TASKS.md",
        "grep -n 'T4' TASKS.md",
        "sed -n '1,20p' TASKS.md",
        "head -40 TASKS.md | tail -5",
        "wc -l TASKS.md",
        "git add TASKS.md && git commit -m 'Update TASKS.md'",
        "git diff TASKS.md",
        "cp TASKS.md /tmp/backup.md",
        "cat TASKS.md 2>&1 | less",
        "find . -name TASKS.md",
        "npm test",
        "sed -i '' 's/a/b/' src/app.js",
        "echo hi > notes.txt",
        "git commit -m \"$(cat <<'EOF'\nTick T4 in TASKS.md\nEOF\n)\"",
        "diff TASKS.md TASKS.md.orig",
    ]

    def test_blocked(self):
        for cmd in self.BLOCK:
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(g.bash_write_reason(cmd), cmd)

    def test_allowed(self):
        for cmd in self.ALLOW:
            with self.subTest(cmd=cmd):
                self.assertIsNone(g.bash_write_reason(cmd), cmd)


class BashHook(ProjectCase):
    def test_deny_output_shape(self):
        out, err, code = self.hook(
            "guard_done.py", {"tool_name": "Bash", "tool_input": {"command": "sed -i '' 's/a/b/' TASKS.md"}}
        )
        self.assertEqual(code, 0)
        self.assertTrue(denied(out))
        self.assertIn("Use the Edit tool", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_allow_is_silent(self):
        out, err, code = self.hook("guard_done.py", {"tool_name": "Bash", "tool_input": {"command": "cat TASKS.md"}})
        self.assertEqual((out, code), (None, 0))

    def test_garbage_input_is_silent(self):
        for payload in ({}, {"tool_name": "Edit"}, {"tool_name": "Edit", "tool_input": "nope"}):
            out, err, code = self.hook("guard_done.py", payload)
            self.assertEqual((out, code), (None, 0))


if __name__ == "__main__":
    unittest.main()
