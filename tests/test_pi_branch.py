"""tools/pi_branch.py: a built pi package committed onto the `pi` branch.

Covers: the branch's root is the package (its files and nothing else); the tag is
`pi-v<version>`; the next release's commit has the previous one as parent, and a
remote-only branch (`origin/pi`, as CI fetches it) is the parent too; the work tree,
index and HEAD of the repository are untouched; publishing a version again with
the same files changes nothing, with other files it fails (a tag never moves).

Offline: each test makes its own git repository in a temporary folder.

Run:  python3 -m unittest discover tests
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import pi_branch  # noqa: E402  (tools/ is a folder of scripts, not a package)

GIT_ENV = ["-c", "user.name=t", "-c", "user.email=t@example.invalid",
           "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false",
           "-c", "tag.gpgsign=false"]


@unittest.skipUnless(shutil.which("git"), "git not on PATH")
class PiBranch(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        (self.repo / "README.md").write_text("source\n")
        self.git("add", "README.md")
        self.git("commit", "-q", "-m", "source")

    def git(self, *args, repo=None) -> str:
        return subprocess.run(["git", *GIT_ENV, "-C", str(repo or self.repo), *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def package(self, version: str, extra: str = "") -> Path:
        pkg = self.tmp / f"sigil-pi-{version}{extra}"
        (pkg / "extensions" / "sigil").mkdir(parents=True)
        (pkg / "skills" / "sigil" / "scripts" / "bin").mkdir(parents=True)
        (pkg / "package.json").write_text(json.dumps({"name": "sigil", "version": version}))
        (pkg / "extensions" / "sigil" / "index.ts").write_text(f"// {version}{extra}\n")
        (pkg / "skills" / "sigil" / "scripts" / "bin" / "sigil").write_text("#!/bin/sh\n")
        return pkg

    def publish(self, pkg, **kw):
        env_keys = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        with unittest.mock.patch.dict("os.environ", env_keys):
            return pi_branch.publish(pkg, self.repo, **kw)

    def test_the_branch_root_is_the_package_and_the_tag_names_it(self):
        tag, commit, made = self.publish(self.package("1.2.3"), source="abc123")
        self.assertEqual((tag, made), ("pi-v1.2.3", True))
        self.assertEqual(self.git("rev-parse", "pi"), commit)
        self.assertEqual(self.git("rev-parse", "pi-v1.2.3^{commit}"), commit)
        files = self.git("ls-tree", "-r", "--name-only", "pi").splitlines()
        self.assertEqual(sorted(files), ["extensions/sigil/index.ts", "package.json",
                                         "skills/sigil/scripts/bin/sigil"])
        self.assertIn("Built from abc123.", self.git("log", "-1", "--format=%B", "pi"))
        self.assertEqual(self.git("rev-list", "--count", "pi"), "1")

    def test_the_repository_checkout_is_untouched(self):
        head = self.git("rev-parse", "HEAD")
        self.publish(self.package("1.0.0"))
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD"), "main")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_the_next_release_follows_the_last(self):
        _t, first, _m = self.publish(self.package("1.0.0"))
        _t, second, _m = self.publish(self.package("1.0.1"))
        self.assertEqual(self.git("rev-parse", f"{second}^"), first)
        self.assertEqual(self.git("rev-parse", "pi"), second)

    def test_a_remote_only_branch_is_the_parent(self):
        _t, first, _m = self.publish(self.package("1.0.0"))
        clone = self.tmp / "clone"
        subprocess.run(["git", "clone", "-q", "--no-checkout", str(self.repo), str(clone)],
                       check=True, capture_output=True)
        self.assertEqual(self.git("rev-parse", "origin/pi", repo=clone), first)
        self.repo = clone
        _t, second, _m = self.publish(self.package("1.0.1"))
        self.assertEqual(self.git("rev-parse", f"{second}^"), first)

    def test_a_published_version_never_moves(self):
        _t, commit, _m = self.publish(self.package("2.0.0"))
        again = self.publish(self.tmp / "sigil-pi-2.0.0")
        self.assertEqual(again, ("pi-v2.0.0", commit, False))
        with self.assertRaises(SystemExit):
            self.publish(self.package("2.0.0", "-other"))
        self.assertEqual(self.git("rev-parse", "pi"), commit)

if __name__ == "__main__":
    unittest.main()
