import json
import os
import subprocess
import unittest

from helpers import ProjectCase, fixture, tf

# Fake key, split so no file in the repo contains a whole key-like string.
FAKE_STRIPE = "sk_" + "live_abcdefghijklmnop123456"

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

    def config(self, **values):
        os.makedirs(os.path.join(self.dir, ".tasktrail"), exist_ok=True)
        with open(os.path.join(self.dir, ".tasktrail", "config.json"), "w") as f:
            json.dump(values, f)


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
        self.make("src/a.js")
        self.prompt("done T4")
        self.assertEqual(self.git("log", "--format=%s").splitlines(), ["start"])

    def test_commits_everything_the_user_changed(self):
        self.make("src/old.js")
        self.make("src/gone.js")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "more")
        self.config(commit_per_task=True)
        self.make("src/old.js", "new\n")
        self.make("app/[id]/page.js")
        self.make("staged.js")
        self.git("add", "staged.js")
        self.git("rm", "-q", "src/gone.js")
        self.make(".env", "IMAGE_API_KEY=whatever\n")
        out = self.prompt("done T4")
        self.assertEqual(self.git("log", "-1", "--format=%s").strip(), "T4 Post a recipe form")
        files = self.git("show", "--name-only", "--no-renames", "--format=", "HEAD").split()
        self.assertEqual(
            sorted(files),
            [".tasktrail/config.json", ".tasktrail/log.md", "TASKS.md", "app/[id]/page.js", "src/gone.js", "src/old.js", "staged.js"],
        )
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIn("(committed ", out["systemMessage"])

    def test_unignored_env_is_left_out(self):
        self.config(commit_per_task=True)
        self.make(".env.local", "X=1\n")
        self.assertIn("Left out on purpose: .env.local", ctx(self.prompt("done T4")))
        self.assertNotIn(".env.local", self.git("show", "--name-only", "--format=", "HEAD"))

    def test_secret_stops_commit(self):
        self.config(commit_per_task=True)
        self.make("src/config.js", 'const key = "' + FAKE_STRIPE + '";\n')
        out = self.prompt("done T4")
        self.assertEqual(self.git("log", "--format=%s").splitlines(), ["start"])
        c = ctx(out)
        self.assertIn("wasn't committed: src/config.js seems to contain a Stripe key", c)
        self.assertNotIn(FAKE_STRIPE, c)
        self.assertTrue(self.doc().task("T4").is_done)  # the task is still confirmed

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
        self.make("src/a.js")
        self.prompt("done T4")
        out = self.run_board()
        self.assertIn("Open: file://", out)
        page = self.html()
        for needle in (
            "<title>Recipe-sharing app · tasktrail board</title>",
            "M1 Setup", "Done · Nov 26 → Nov 27", "M2 Recipes", "Not broken down yet",
            'aria-label="M2 Recipes: 2 of 4 tasks done"', "width:50.0%",
            "Milestone done: M1 Setup", "<div class=\"wdate\">Nov 30</div>", "T4 Post a recipe form<",
            ">38%<", "Nothing in progress.",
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
