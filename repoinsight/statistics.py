"""提交历史统计分析模块。

所有统计函数均为纯函数：输入提交记录列表，输出可直接序列化为 JSON 的
字典或列表，便于写入数据库与生成报告。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime

from .models import CommitRecord

WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def basic_summary(commits: list[CommitRecord]) -> dict:
    """汇总仓库提交历史的基本指标。"""
    if not commits:
        return {
            "total_commits": 0,
            "merge_commits": 0,
            "non_merge_commits": 0,
            "authors": 0,
            "first_date": "",
            "last_date": "",
            "span_days": 0,
            "total_additions": 0,
            "total_deletions": 0,
            "net_lines": 0,
            "avg_files_per_commit": 0.0,
        }

    dates = sorted(c.date for c in commits)
    non_merge = [c for c in commits if not c.is_merge]
    total_add = sum(c.additions for c in commits)
    total_del = sum(c.deletions for c in commits)
    files_sum = sum(c.files_changed for c in commits)
    return {
        "total_commits": len(commits),
        "merge_commits": len(commits) - len(non_merge),
        "non_merge_commits": len(non_merge),
        "authors": len({c.author for c in commits}),
        "first_date": dates[0].date().isoformat(),
        "last_date": dates[-1].date().isoformat(),
        "span_days": (dates[-1] - dates[0]).days,
        "total_additions": total_add,
        "total_deletions": total_del,
        "net_lines": total_add - total_del,
        "avg_files_per_commit": round(files_sum / len(commits), 2),
    }


def commit_type_distribution(commits: list[CommitRecord]) -> dict[str, int]:
    """提交类型分布统计。"""
    counter = Counter(c.change_type for c in commits)
    return dict(sorted(counter.items(), key=lambda item: (-item[1], item[0])))


def author_statistics(commits: list[CommitRecord], top_n: int | None = 10) -> list[dict]:
    """按提交数统计作者贡献，并按提交数降序返回。"""
    stats: dict[str, dict] = {}
    for commit in commits:
        entry = stats.setdefault(
            commit.author,
            {
                "author": commit.author,
                "commits": 0,
                "additions": 0,
                "deletions": 0,
            },
        )
        entry["commits"] += 1
        entry["additions"] += commit.additions
        entry["deletions"] += commit.deletions

    total = len(commits) or 1
    result = []
    for entry in stats.values():
        entry["share"] = round(entry["commits"] / total * 100, 2)
        result.append(entry)
    result.sort(key=lambda item: (-item["commits"], item["author"]))
    if top_n is not None:
        return result[:top_n]
    return result


def time_distribution(commits: list[CommitRecord]) -> dict:
    """按年份、月份、星期与小时统计提交分布。"""
    by_year: Counter[int] = Counter()
    by_month: Counter[int] = Counter()
    by_weekday: Counter[int] = Counter()
    by_hour: Counter[int] = Counter()

    for commit in commits:
        date: datetime = commit.date
        by_year[date.year] += 1
        by_month[date.month] += 1
        by_weekday[date.weekday()] += 1
        by_hour[date.hour] += 1

    return {
        "by_year": {str(year): by_year[year] for year in sorted(by_year)},
        "by_month": [by_month[month] for month in range(1, 13)],
        "by_weekday": [by_weekday[day] for day in range(7)],
        "by_hour": [by_hour[hour] for hour in range(24)],
    }


def churn_by_year(commits: list[CommitRecord]) -> dict[str, dict[str, int]]:
    """按年份统计代码增删行数与提交数量。"""
    result: dict[int, dict[str, int]] = defaultdict(
        lambda: {"commits": 0, "additions": 0, "deletions": 0}
    )
    for commit in commits:
        entry = result[commit.date.year]
        entry["commits"] += 1
        entry["additions"] += commit.additions
        entry["deletions"] += commit.deletions
    return {str(year): result[year] for year in sorted(result)}


def hotspot_files(commits: list[CommitRecord], top_n: int = 15) -> list[dict]:
    """统计代码改动最频繁的热点文件。"""
    file_stats: dict[str, dict] = {}
    for commit in commits:
        is_fix = commit.change_type == "fix"
        seen: set[str] = set()
        for change in commit.changes:
            if change.path in seen:
                continue
            seen.add(change.path)
            entry = file_stats.setdefault(
                change.path,
                {
                    "path": change.path,
                    "changes": 0,
                    "commits": 0,
                    "additions": 0,
                    "deletions": 0,
                    "fix_commits": 0,
                },
            )
            entry["changes"] += 1
            entry["commits"] += 1
            entry["additions"] += change.added
            entry["deletions"] += change.deleted
            if is_fix:
                entry["fix_commits"] += 1

    ranked = sorted(
        file_stats.values(),
        key=lambda item: (-item["changes"], item["path"]),
    )
    return ranked[:top_n]


def bugfix_statistics(commits: list[CommitRecord], top_n: int = 10) -> dict:
    """分析缺陷修复类提交的数量、占比、时间分布与涉及文件。"""
    non_merge = [c for c in commits if not c.is_merge]
    fixes = [c for c in commits if c.change_type == "fix"]
    ratio = round(len(fixes) / len(non_merge) * 100, 2) if non_merge else 0.0

    per_year: Counter[int] = Counter(c.date.year for c in fixes)
    total_files = sum(c.files_changed for c in fixes)
    avg_files = round(total_files / len(fixes), 2) if fixes else 0.0

    fix_hotspots = hotspot_files(fixes, top_n=top_n)
    return {
        "fix_commits": len(fixes),
        "ratio_percent": ratio,
        "avg_files_per_fix": avg_files,
        "per_year": {str(year): per_year[year] for year in sorted(per_year)},
        "hotspot_files": fix_hotspots,
    }


def contributor_concentration(commits: list[CommitRecord]) -> dict:
    """计算作者贡献集中度，用于衡量项目的核心维护者依赖程度。"""
    authors = author_statistics(commits, top_n=None)
    total = sum(a["commits"] for a in authors) or 1
    top1 = authors[0]["commits"] / total * 100 if authors else 0.0
    top3 = sum(a["commits"] for a in authors[:3]) / total * 100
    return {
        "author_count": len(authors),
        "top1_share_percent": round(top1, 2),
        "top3_share_percent": round(top3, 2),
    }
