import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from guard import DISCARD, PROD_SQL, STASH, check, is_dirty_main_checkout


class GuardTests(unittest.TestCase):
    def setUp(self):
        # Git hooks export GIT_DIR and friends, which would point the git commands
        # below at the real repository instead of the temporary one.
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        patcher = mock.patch.dict(os.environ, clean, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def check(self, line, dirty=True):
        return check(line, "/repo", dirty_main=lambda path: dirty)

    def test_unsafe_stash_is_refused(self):
        for line in (
            "git stash",
            "git stash pop",
            "git stash -u",
            "git -C /repo stash push",
            "ls && rtk git stash",
            "git stash drop",
            "git stash clear",
            "true\ngit stash",
        ):
            self.assertEqual(self.check(line), STASH, line)

    def test_named_and_read_only_stash_is_allowed(self):
        for line in (
            "git stash list",
            "git stash push -u -m tag",
            "git stash apply abc123",
            "git stash drop stash@{1}",
        ):
            self.assertIsNone(self.check(line), line)

    def test_discarding_a_dirty_main_checkout_is_refused(self):
        for line in (
            "git reset --hard origin/main",
            "git clean -fd",
            "git checkout -- .",
            "git checkout .",
            "git restore src/a.py",
            "cd sub; git reset --hard",
            "(git reset --hard)",
        ):
            self.assertEqual(self.check(line), DISCARD, line)
            self.assertIsNone(self.check(line, dirty=False), line)

    def test_ordinary_git_is_allowed(self):
        for line in (
            "git reset HEAD~1",
            "git restore --staged a.py",
            "git checkout -b feat/1-x",
            "git clean -n",
            "git commit -m 'stop using git stash; git reset --hard'",
            "cat > note.md <<'EOF'\ngit stash\ngit reset --hard\nEOF",
        ):
            self.assertIsNone(self.check(line), line)

    def test_directory_follows_cd_and_dash_c(self):
        seen = []
        check("cd /a && git -C b reset --hard", "/repo", lambda p: seen.append(p))
        self.assertEqual(seen, ["/a/b"])

    def test_production_sql_is_read_only(self):
        for sql in (
            "delete from chat_message",
            "UPDATE documents_document SET embedded=false",
            "drop table x",
            "select 1; truncate x",
        ):
            line = f'heroku pg:psql -a app -c "{sql}"'
            self.assertEqual(self.check(line), PROD_SQL, line)
        for sql in ("select updated_at, created_at from t", "select count(*) from t"):
            self.assertIsNone(self.check(f'heroku pg:psql -a app -c "{sql}"'), sql)

    def test_unbalanced_quotes_are_left_to_the_shell(self):
        self.assertIsNone(self.check("echo 'oops"))

    def test_only_the_primary_checkout_with_changes_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, linked = Path(tmp, "repo"), Path(tmp, "linked")

            def git(*args):
                identity = ["-c", "user.name=t", "-c", "user.email=t@example.test"]
                command = ["git", "-C", str(repo), *identity, *args]
                subprocess.run(command, check=True, capture_output=True)

            repo.mkdir()
            git("init")
            git("commit", "--allow-empty", "-m", "init")
            git("worktree", "add", str(linked))
            self.assertFalse(is_dirty_main_checkout(str(repo)))
            (repo / "a").touch()
            (linked / "a").touch()
            self.assertTrue(is_dirty_main_checkout(str(repo)))
            self.assertFalse(is_dirty_main_checkout(str(linked)))
            self.assertFalse(is_dirty_main_checkout(tmp))


if __name__ == "__main__":
    unittest.main()
