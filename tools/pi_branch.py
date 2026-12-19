#!/usr/bin/env python3
"""
pi_branch.py — commit a built pi package onto the `pi` branch, so pi can install
sigil straight from git:

    pi install git:github.com/no-tably/sigil@pi-v0.7.2    # one release, pinned
    pi install git:github.com/no-tably/sigil@pi           # the latest release

    tools/pi_branch.py PKG [--repo DIR] [--branch pi] [--source SHA]

PKG is the folder `build.py --target pi` writes (dist/pi, or a release's
unzipped sigil-pi-<version>). Its tree becomes one commit on BRANCH whose parent
is BRANCH's current tip (refs/heads/BRANCH, else refs/remotes/origin/BRANCH;
none: the first commit), and the tag `pi-v<version>` (the version in PKG's
package.json) names it. The branch holds the package and nothing else, so its
root is the package root pi reads. Nothing is checked out and the work tree and
index are untouched: the commit is written with git's plumbing through a
temporary index. Nothing is pushed: CI pushes BRANCH and the tag (ci.yml).

Run again for a version already published, it changes nothing when the tag's
tree is PKG's, and fails when it is not (a tag is never moved).

Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def git(repo: Path, *args: str, env: dict | None = None, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                       env={**os.environ, **(env or {})})
    if check and r.returncode != 0:
        raise SystemExit(f"pi_branch: git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip() if r.returncode == 0 else ""


def version_of(pkg: Path) -> str:
    """The `version` of the package's package.json."""
    try:
        return json.loads((pkg / "package.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError) as e:
        raise SystemExit(f"pi_branch: {pkg}/package.json has no version: {e}")


def tree_of(repo: Path, pkg: Path) -> str:
    """The tree id of pkg's files, written through a temporary index."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git(repo, f"--work-tree={pkg.resolve()}", "add", "--all", "--force", ".", env=env)
        return git(repo, "write-tree", env=env)


def tip(repo: Path, branch: str) -> str:
    """BRANCH's current commit: the local branch, else origin's; "" for none."""
    for ref in (f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"):
        sha = git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False)
        if sha:
            return sha
    return ""


def publish(pkg: Path, repo: Path, branch: str = "pi", source: str = "") -> tuple:
    """Commit pkg onto branch and tag it; (tag, commit, made) — made False when
    the tag already names this tree."""
    version = version_of(pkg)
    tag = f"pi-v{version}"
    tree = tree_of(repo, pkg)
    have = git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}",
               check=False)
    if have:
        if git(repo, "rev-parse", f"{have}^{{tree}}") != tree:
            raise SystemExit(f"pi_branch: {tag} exists with other files; a tag is never moved")
        return tag, have, False
    parent = tip(repo, branch)
    msg = f"sigil-pi {version}" + (f"\n\nBuilt from {source}." if source else "")
    commit = git(repo, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", msg)
    local = git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
    git(repo, "update-ref", f"refs/heads/{branch}", commit, local or "0" * 40)
    git(repo, "tag", tag, commit)
    return tag, commit, True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("pkg", type=Path, help="the built pi package folder")
    ap.add_argument("--repo", type=Path, default=Path("."), help="the git repository")
    ap.add_argument("--branch", default="pi")
    ap.add_argument("--source", default="", help="the commit the package was built from")
    a = ap.parse_args(argv)
    if not (a.pkg / "package.json").is_file():
        raise SystemExit(f"pi_branch: {a.pkg} is not a pi package (no package.json)")
    tag, commit, made = publish(a.pkg, a.repo, a.branch, a.source)
    print(f"{tag} {commit} {'committed' if made else 'already published'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
