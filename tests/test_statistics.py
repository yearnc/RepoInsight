from __future__ import annotations

from repoinsight.statistics import (
    author_statistics,
    basic_summary,
    bugfix_statistics,
    churn_by_year,
    commit_type_distribution,
    contributor_concentration,
    hotspot_files,
    time_distribution,
)


def test_basic_summary_empty():
    summary = basic_summary([])
    assert summary["total_commits"] == 0
    assert summary["authors"] == 0
    assert summary["avg_files_per_commit"] == 0.0


def test_basic_summary(synthetic_commits):
    summary = basic_summary(synthetic_commits)
    assert summary["total_commits"] == 5
    assert summary["merge_commits"] == 1
    assert summary["non_merge_commits"] == 4
    assert summary["authors"] == 3
    assert summary["first_date"] == "2023-01-02"
    assert summary["last_date"] == "2024-05-05"
    assert summary["total_additions"] == 10 + 3 + 5 + 1 + 20
    assert summary["total_deletions"] == 2 + 4 + 1
    assert summary["net_lines"] == summary["total_additions"] - summary["total_deletions"]
    assert summary["avg_files_per_commit"] == 1.2


def test_commit_type_distribution(synthetic_commits):
    dist = commit_type_distribution(synthetic_commits)
    assert dist == {"fix": 2, "docs": 1, "feat": 1, "merge": 1}


def test_author_statistics(synthetic_commits):
    authors = author_statistics(synthetic_commits, top_n=None)
    names = [item["author"] for item in authors]
    assert names[:2] == ["Alice", "Bob"]
    alice = next(item for item in authors if item["author"] == "Alice")
    assert alice["commits"] == 2
    assert alice["share"] == 40.0
    assert len(author_statistics(synthetic_commits, top_n=1)) == 1


def test_time_distribution(synthetic_commits):
    stats = time_distribution(synthetic_commits)
    assert stats["by_year"] == {"2023": 3, "2024": 2}
    assert len(stats["by_month"]) == 12
    assert len(stats["by_weekday"]) == 7
    assert len(stats["by_hour"]) == 24
    assert sum(stats["by_weekday"]) == 5
    assert sum(stats["by_hour"]) == 5


def test_churn_by_year(synthetic_commits):
    churn = churn_by_year(synthetic_commits)
    assert churn["2023"]["commits"] == 3
    assert churn["2023"]["additions"] == 19
    assert churn["2024"]["deletions"] == 0


def test_hotspot_files(synthetic_commits):
    hotspots = hotspot_files(synthetic_commits, top_n=2)
    assert len(hotspots) == 2
    top = hotspots[0]
    assert top["path"] == "pkg/core.py"
    assert top["changes"] == 3
    assert top["fix_commits"] == 2
    assert top["additions"] == 16
    assert top["deletions"] == 7


def test_bugfix_statistics(synthetic_commits):
    bugfix = bugfix_statistics(synthetic_commits)
    assert bugfix["fix_commits"] == 2
    assert bugfix["ratio_percent"] == 50.0
    assert bugfix["avg_files_per_fix"] == 1.5
    assert bugfix["per_year"] == {"2023": 2}
    assert bugfix["hotspot_files"][0]["path"] == "pkg/core.py"


def test_bugfix_statistics_no_fix():
    result = bugfix_statistics([])
    assert result["fix_commits"] == 0
    assert result["ratio_percent"] == 0.0


def test_contributor_concentration(synthetic_commits):
    result = contributor_concentration(synthetic_commits)
    assert result["author_count"] == 3
    assert result["top1_share_percent"] == 40.0
    assert result["top3_share_percent"] == 100.0
