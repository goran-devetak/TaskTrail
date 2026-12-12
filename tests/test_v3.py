import json
import os
import subprocess
import unittest

from helpers import TODAY, ProjectCase, fixture, tf

import worklog  # noqa: E402

# Fake key, split so no file in the repo contains a whole key-like string.
FAKE_STRIPE = "sk_" + "live_abcdefghijklmnop123456"

WITH_FILES = fixture().replace(
    "  - Status: in progress\n",
    "  - Status: in progress\n  - Files: src/components/RecipeForm.jsx, src/api/, `src/**/*.test.js`\n",
)


def ctx(out):
    return out["hookSpecificOutput"]["additionalContext"]


class V3Case(ProjectCase):
    session = "sess-3"

    def prompt(self, text):
        out, err, code = self.hook(
            "on_prompt.py", {"hook_event_name": "UserPromptSubmit", "prompt": text, "session_id": self.session}
        )
        self.assertEqual(code, 0, err)
        return out

    def make(self, rel, text="x\n"):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def post(self, rel, created=False):
        path = self.make(rel) if not os.path.exists(os.path.join(self.dir, rel)) else os.path.join(self.dir, rel)
        return self.hook(
            "log_edit.py",
            {"tool_name": "Write" if created else "Edit", "tool_input": {"file_path": path},
             "tool_response": {"type": "create" if created else "update"}, "session_id": self.session},
        )[0]

    def config(self, **values):
        os.makedirs(os.path.join(self.dir, ".tasktrail"), exist_ok=True)
        with open(os.path.join(self.dir, ".tasktrail", "config.json"), "w") as f:
            json.dump(values, f)


class FilesList(unittest.TestCase):
    def test_parse_and_match(self):
        t = tf.parse(WITH_FILES).task("T4")
        self.assertEqual(t.expected_files, ["src/components/RecipeForm.jsx", "src/api/", "src/**/*.test.js"])
        m = tf.matches_expected
        self.assertTrue(m("src/components/RecipeForm.jsx", t.expected_files))
        self.assertTrue(m("src/api/recipes/route.js", t.expected_files))
        self.assertTrue(m("src/lib/slug.test.js", t.expected_files))
        self.assertFalse(m("src/lib/slug.js", t.expected_files))
        self.assertFalse(m("package.json", t.expected_files))
        self.assertTrue(m("src/api", ["./src/api"]))
        self.assertTrue(m(".github/workflows/ci.yml", [".github/"]))

    def test_nested_items_and_notes(self):
        text = WITH_FILES.replace(
            "  - Files: src/components/RecipeForm.jsx, src/api/, `src/**/*.test.js`\n",
            "  - Files:\n    - `src/a.js` (the form)\n    - src/b.js\n",
        )
        self.assertEqual(tf.parse(text).task("T4").expected_files, ["src/a.js", "src/b.js"])


class Drift(V3Case):
    def setUp(self):
        super().setUp()
        self.write(WITH_FILES)

    def test_inside_is_quiet(self):
        out = self.post("src/components/RecipeForm.jsx", created=True)
        self.assertIsNone(out)
        self.assertEqual(worklog.drift_for(self.dir, "T4"), [])

    def test_outside_warns_once_and_is_marked(self):
        out = self.post("src/lib/slug.js")
        self.assertEqual(out["systemMessage"], "tasktrail: src/lib/slug.js isn't in T4's Files list.")
        self.assertIn("outside the files T4 expects", ctx(out))
        self.assertIsNone(self.post("src/lib/slug.js"))  # once per file
        self.assertEqual(worklog.drift_for(self.dir, "T4"), ["src/lib/slug.js"])
        with open(os.path.join(self.dir, ".tasktrail", "log.md")) as f:
            self.assertRegex(f.read(), r"- `src/lib/slug\.js` · edited · 2 changes · .+ → .+ · outside Files")
        c = ctx(self.prompt("go on"))
        self.assertIn("Outside T4's Files list: src/lib/slug.js", c)

    def test_quick_edits_are_outside_any_task(self):
        self.prompt("quick: add a README")
        self.assertIsNone(self.post("README.md", created=True))
        self.assertEqual(worklog.files_for(self.dir, None), ["README.md"])
        self.assertEqual(worklog.files_for(self.dir, "T4"), [])

    def test_no_files_list_no_warning(self):
        self.write(fixture())
        self.assertIsNone(self.post("anything/at/all.js"))

    def test_reminder_lists_expected_files(self):
        self.assertIn("T4 expects to touch: src/components/RecipeForm.jsx", ctx(self.prompt("hi")))

    def test_review_check_names_drift(self):
        self.prompt("finish T4")
        self.post("src/lib/slug.js")
        self.write(self.read().replace("Status: in progress", "Status: ready for review"))
        out = self.hook(
            "review_check.py",
            {"session_id": self.session, "stop_hook_active": False, "last_assistant_message": "ready"},
        )[0]
        self.assertIn("Outside its Files list (give a reason for each): src/lib/slug.js", out["reason"])


class CommitPerTask(V3Case):
    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.dir, capture_output=True, text=True, check=True).stdout

    def setUp(self):
        super().setUp()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")
        self.make(".gitignore", ".env\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")

    def test_off_by_default(self):
        self.post("src/a.js", created=True)
        self.prompt("done T4")
        self.assertEqual(self.git("log", "--format=%s").splitlines(), ["start"])

    def test_commits_task_files_only(self):
        self.config(commit_per_task=True)
        self.post("src/a.js", created=True)
        self.post("src/b.js", created=True)
        self.make("notes/unrelated.md")  # not in T4's work log
        self.make(".env", "IMAGE_API_KEY=whatever\n")
        out = self.prompt("done T4")
        subjects = self.git("log", "--format=%s").splitlines()
        self.assertEqual(subjects[0], "T4 Post a recipe form")
        files = self.git("show", "--name-only", "--format=", "HEAD").split()
        # The task's files, TASKS.md and the work log; not config.json, notes/ or .env.
        self.assertEqual(sorted(files), [".tasktrail/log.md", "TASKS.md", "src/a.js", "src/b.js"])
        c = ctx(out)
        self.assertIn("tasktrail committed T4 as", c)
        self.assertIn("notes/unrelated.md", c)  # reported, not committed
        self.assertIn("committed", out["systemMessage"])
        body = self.git("log", "-1", "--format=%b")
        self.assertIn(f"Confirmed by the user on {TODAY} with tasktrail.", body)

    def test_secret_stops_commit(self):
        self.config(commit_per_task=True)
        self.post("src/config.js", created=True)
        self.make("src/config.js", 'const key = "' + FAKE_STRIPE + '";\n')
        out = self.prompt("done T4")
        self.assertEqual(self.git("log", "--format=%s").splitlines(), ["start"])
        c = ctx(out)
        self.assertIn("wasn't committed: src/config.js seems to contain a Stripe key", c)
        self.assertNotIn(FAKE_STRIPE, c)
        self.assertTrue(self.doc().task("T4").is_done)  # the task is still confirmed

    def test_other_staged_work_is_left_alone(self):
        self.config(commit_per_task=True)
        self.make("staged.txt")
        self.git("add", "staged.txt")
        self.post("src/a.js", created=True)
        self.prompt("done T4")
        files = self.git("show", "--name-only", "--format=", "HEAD").split()
        self.assertNotIn("staged.txt", files)
        self.assertIn("A  staged.txt", self.git("status", "--porcelain"))

    def test_not_a_repo(self):
        import shutil

        shutil.rmtree(os.path.join(self.dir, ".git"))
        self.config(commit_per_task=True)
        out = self.prompt("done T4")
        self.assertIn("this folder isn't a git repository", ctx(out))


class Board(V3Case):
    def run_board(self):
        import sys

        p = subprocess.run(
            [sys.executable, "-B", os.path.join(os.path.dirname(tf.__file__), "progress.py"), "board", "--project", self.dir],
            capture_output=True, text=True, env=self.env,
        )
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def html(self):
        with open(os.path.join(self.dir, ".tasktrail", "board.html"), encoding="utf-8") as f:
            return f.read()

    def test_page_and_gitignore(self):
        self.write(fixture("legacy.md"))  # it has dates for the earlier tasks
        self.post("src/a.js", created=True)
        self.prompt("done T4")
        out = self.run_board()
        self.assertIn("Open: file://", out)
        page = self.html()
        for needle in (
            "<title>Recipe-sharing app · tasktrail board</title>",
            "M1 Setup", "Done · Nov 26 → Nov 27", "M2 Recipes", "Not broken down yet",
            'aria-label="M2 Recipes: 2 of 4 tasks done"', "width:50.0%",
            "Milestone done: M1 Setup", "<div class=\"wdate\">Nov 30</div>", "T4 Post a recipe form<",
            "1 file changed", "<code>src/a.js</code>", "D1 Stack: Next.js + PostgreSQL", ">38%<", "Nothing in progress.",
        ):
            self.assertIn(needle, page)
        with open(os.path.join(self.dir, ".tasktrail", ".gitignore")) as f:
            self.assertIn("board.html", f.read().split())
        self.run_board()  # running again doesn't duplicate the ignore line
        with open(os.path.join(self.dir, ".tasktrail", ".gitignore")) as f:
            self.assertEqual(f.read().split().count("board.html"), 1)

    def test_escapes_file_content(self):
        self.write(fixture().replace("# Recipe-sharing app", "# Recipes <script>alert(1)</script> & co"))
        self.run_board()
        page = self.html()
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("Recipes &lt;script&gt;alert(1)&lt;/script&gt; &amp; co", page)

    def test_malformed_and_missing(self):
        self.write("\n".join(l for l in fixture().splitlines() if not l.startswith("#")))
        self.run_board()
        self.assertIn("No milestones yet.", self.html())
        os.remove(self.path)
        self.assertIn("/tasktrail:init", self.run_board())


if __name__ == "__main__":
    unittest.main()
