"""v1.0: the user writes the code; Claude's changes to it need the user's OK."""
import os
import unittest

from helpers import ProjectCase


def decision(out):
    return (out or {}).get("hookSpecificOutput", {}).get("permissionDecision")


class AskBeforeCode(ProjectCase):
    def tool(self, name, **ti):
        return self.hook("guard_done.py", {"tool_name": name, "tool_input": ti, "cwd": self.dir})[0]

    def test_editing_code_asks(self):
        out = self.tool("Write", file_path=os.path.join(self.dir, "src", "app.js"), content="x")
        self.assertEqual(decision(out), "ask")
        self.assertIn("src/app.js", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertEqual(decision(self.tool("Edit", file_path=os.path.join(self.dir, "a.py"), old_string="a", new_string="b")), "ask")
        self.assertEqual(decision(self.tool("NotebookEdit", notebook_path=os.path.join(self.dir, "a.ipynb"), new_source="b")), "ask")

    def test_tasktrails_own_files_and_outside_files_do_not(self):
        for path in (os.path.join(self.dir, ".tasktrail", "tasks", "T4.md"), "/somewhere/else/a.py"):
            self.assertIsNone(self.tool("Write", file_path=path, content="x"))

    def test_project_without_a_plan_is_left_alone(self):
        os.remove(self.path)
        self.assertIsNone(self.tool("Write", file_path=os.path.join(self.dir, "a.py"), content="x"))
        self.assertIsNone(self.tool("Bash", command="echo x > a.py"))

    def test_bash_writes_ask(self):
        for cmd in (
            "echo x > src/a.js", "cat > a.py <<'EOF'\nprint(1)\nEOF", "npm test && sed -i '' 's/a/b/' a.js",
            "echo x | tee -a a.txt", "git apply fix.patch", "python3 - <<'EOF'\nopen('a.py', 'w').write('x')\nEOF",
            "node -e \"fs.writeFileSync('a.js', 'x')\"",
        ):
            with self.subTest(cmd=cmd):
                self.assertEqual(decision(self.tool("Bash", command=cmd)), "ask")

    def test_reading_and_running_do_not(self):
        for cmd in (
            "npm test 2>&1 | tail -5", "git diff", "grep -n '=>' a.js", "ls > /dev/null", "echo x > /tmp/elsewhere.txt",
            "python3 app.py", "git commit -m \"$(cat <<'EOF'\na -> b > c\nEOF\n)\"", "sed -n 1,5p a.js",
        ):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.tool("Bash", command=cmd))


if __name__ == "__main__":
    unittest.main()
