"""测试公共夹具：构造临时 Git 仓库与合成提交数据。"""

from __future__ import annotations

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from repoinsight.models import CommitRecord, FileChange


def run_git(repo: Path, *args: str, env: dict | None = None) -> str:
    merged_env = {**os.environ, **(env or {})}
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=merged_env,
    )
    return completed.stdout.strip()


@pytest.fixture
def sample_repo(tmp_path: Path) -> dict:
    """创建一个包含 3 次提交和 1 次合并提交的临时仓库。"""
    repo = tmp_path / "sample_repo"
    repo.mkdir()
    run_git(repo, "init")
    run_git(repo, "config", "user.name", "Alice")
    run_git(repo, "config", "user.email", "alice@example.com")
    run_git(repo, "checkout", "-b", "main")

    def commit(files: dict[str, str], message: str, date: str) -> str:
        for name, content in files.items():
            target = repo / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        run_git(repo, "add", "-A")
        run_git(
            repo,
            "commit",
            "-m",
            message,
            env={"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date},
        )
        return run_git(repo, "rev-parse", "HEAD")

    c1 = commit(
        {
            "pkg/core.py": (
                "import os\n\n"
                "class Engine:\n"
                "    def run(self, x):\n"
                "        if x > 0:\n"
                "            return x\n"
                "        return 0\n"
            ),
            "README.md": "# sample project\n",
        },
        "feat: initial engine",
        "2024-01-01T10:00:00+00:00",
    )
    c2 = commit(
        {
            "pkg/core.py": (
                "class Engine:\n"
                "    def run(self, x, y=1):\n"
                "        if x > 0 and y > 0:\n"
                "            return x + y\n"
                "        return 0\n"
            ),
            "docs/guide.rst": "usage guide\n",
        },
        "fix: handle negative input",
        "2024-02-01T11:00:00+00:00",
    )
    c3 = commit(
        {
            "pkg/util.py": "def helper(a):\n    return a * 2\n",
            "tests/test_core.py": "def test_run():\n    assert True\n",
        },
        "docs: add usage docs",
        "2024-03-01T12:00:00+00:00",
    )

    run_git(repo, "checkout", "-b", "feature")
    commit(
        {"pkg/feature.py": "def new_feature():\n    return 42\n"},
        "feat: add new feature",
        "2024-04-01T09:00:00+00:00",
    )
    run_git(repo, "checkout", "main")
    run_git(
        repo,
        "merge",
        "--no-ff",
        "feature",
        "-m",
        "Merge branch 'feature'",
        env={"GIT_AUTHOR_DATE": "2024-04-02T09:00:00+00:00", "GIT_COMMITTER_DATE": "2024-04-02T09:00:00+00:00"},
    )
    merge_sha = run_git(repo, "rev-parse", "HEAD")

    return {
        "path": repo,
        "commits": [c1, c2, c3],
        "merge_sha": merge_sha,
    }


def make_commit(
    sha: str = "abc123",
    author: str = "Alice",
    date: str = "2024-01-01T10:00:00+00:00",
    change_type: str = "other",
    changes: list[FileChange] | None = None,
    parents: list[str] | None = None,
    message: str = "sample commit",
) -> CommitRecord:
    return CommitRecord(
        sha=sha,
        author=author,
        email=f"{author.lower()}@example.com",
        date=datetime.fromisoformat(date),
        message=message,
        parents=parents if parents is not None else ["parent0"],
        changes=changes if changes is not None else [],
        change_type=change_type,
    )


@pytest.fixture
def synthetic_commits() -> list[CommitRecord]:
    """构造用于统计测试的合成提交列表。"""
    return [
        make_commit(
            sha="c1",
            author="Alice",
            date="2023-01-02T09:00:00+00:00",
            change_type="feat",
            changes=[FileChange("pkg/core.py", 10, 2), FileChange("README.md", 3, 0)],
        ),
        make_commit(
            sha="c2",
            author="Bob",
            date="2023-03-15T14:00:00+00:00",
            change_type="fix",
            changes=[FileChange("pkg/core.py", 5, 4)],
        ),
        make_commit(
            sha="c3",
            author="Alice",
            date="2023-06-20T22:00:00+00:00",
            change_type="fix",
            changes=[FileChange("pkg/core.py", 1, 1), FileChange("images/logo.png", 0, 0, True)],
        ),
        make_commit(
            sha="c4",
            author="Carol",
            date="2024-02-01T10:00:00+00:00",
            change_type="docs",
            changes=[FileChange("docs/guide.md", 20, 0)],
        ),
        make_commit(
            sha="c5",
            author="Bob",
            date="2024-05-05T16:00:00+00:00",
            change_type="merge",
            changes=[],
            parents=["p1", "p2"],
            message="Merge branch 'feature'",
        ),
    ]
