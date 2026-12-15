from __future__ import annotations

import pytest

from repoinsight.collector import (
    CollectorError,
    clone_repository,
    collect_history,
    get_repo_info,
    parse_log_output,
)


def test_collect_history_basic(sample_repo):
    commits = collect_history(sample_repo["path"])
    # 3 次普通提交 + 1 次特性提交 + 1 次合并提交
    assert len(commits) == 5

    messages = [c.subject for c in commits]
    assert "Merge branch 'feature'" in messages
    assert "fix: handle negative input" in messages

    merge = next(c for c in commits if c.is_merge)
    assert merge.files_changed == 0

    fix = next(c for c in commits if c.subject == "fix: handle negative input")
    assert fix.author == "Alice"
    assert fix.email == "alice@example.com"
    assert fix.date.year == 2024
    assert fix.date.tzinfo is not None
    paths = {change.path for change in fix.changes}
    assert "pkg/core.py" in paths
    assert "docs/guide.rst" in paths
    assert fix.additions >= 0 and fix.deletions >= 0


def test_collect_history_max_commits_and_errors(sample_repo):
    commits = collect_history(sample_repo["path"], max_commits=2)
    assert len(commits) == 2

    with pytest.raises(CollectorError):
        collect_history(sample_repo["path"], max_commits=0)
    with pytest.raises(CollectorError):
        collect_history(sample_repo["path"] / "not_exist")


def test_get_repo_info(sample_repo):
    info = get_repo_info(sample_repo["path"])
    assert info["branch"] == "main"
    assert len(info["head_sha"]) == 40
    assert info["head_summary"] == "Merge branch 'feature'"


def test_get_repo_info_invalid(tmp_path):
    with pytest.raises(CollectorError):
        get_repo_info(tmp_path / "missing")
    plain_dir = tmp_path / "not_a_repo"
    plain_dir.mkdir()
    with pytest.raises(CollectorError):
        get_repo_info(plain_dir)


def test_parse_log_output_binary_and_fallback_date():
    raw = (
        "\x1e__COMMIT__\x1fdeadbeef\x1fAuthors\x1fmail\x1f2024-01-01T00:00:00\x1fp1 p2\x1f"
        "fix binary handling\x1d\n"
        "-\t-\timage.png\n"
        "3\t4\tsrc/a.py\n"
        "invalid numstat line\n\n"
    )
    records = parse_log_output(raw)
    assert len(records) == 1
    record = records[0]
    assert record.sha == "deadbeef"
    assert record.date.tzinfo is not None
    assert record.parents == ["p1", "p2"]
    assert record.is_merge
    assert record.additions == 3
    assert record.deletions == 4
    assert record.changes[0].is_binary is True
    assert len(record.changes) == 2


def test_parse_log_output_empty_and_malformed():
    assert parse_log_output("") == []
    assert parse_log_output("garbage without markers") == []
    assert parse_log_output("\x1e__COMMIT__\x1fno-body-end") == []


def test_clone_repository_existing_destination(tmp_path):
    existing = tmp_path / "repo"
    existing.mkdir()
    assert clone_repository("https://example.invalid/x.git", existing) == existing
