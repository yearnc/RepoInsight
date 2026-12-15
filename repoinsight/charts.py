"""基于 matplotlib 的分析结果可视化模块。"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _prepare(path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _empty_figure(target: Path, message: str = "无可用数据") -> Path:
    fig, ax = plt.subplots(figsize=(6, 3))
    ax.axis("off")
    ax.text(0.5, 0.5, message, ha="center", va="center", fontsize=12)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def plot_commit_types(type_distribution: dict[str, int], path: str | Path) -> Path:
    """绘制提交类型分布柱状图。"""
    target = _prepare(path)
    if not type_distribution:
        return _empty_figure(target)

    items = sorted(type_distribution.items(), key=lambda item: -item[1])
    labels = [item[0] for item in items]
    values = [item[1] for item in items]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(labels, values, color="#5B7DB1")
    ax.set_title("提交类型分布")
    ax.set_xlabel("提交类型")
    ax.set_ylabel("提交数量")
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value, str(value), ha="center", va="bottom", fontsize=9)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def plot_yearly_commits(
    churn_by_year: dict[str, dict[str, int]],
    path: str | Path,
    fix_per_year: dict[str, int] | None = None,
) -> Path:
    """绘制逐年提交量与缺陷修复量变化图。"""
    target = _prepare(path)
    if not churn_by_year:
        return _empty_figure(target)

    years = sorted(churn_by_year)
    commits = [churn_by_year[y]["commits"] for y in years]
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.bar(years, commits, color="#7FA6D9", label="全部提交")
    if fix_per_year:
        fixes = [fix_per_year.get(y, 0) for y in years]
        ax.plot(years, fixes, color="#D96B6B", marker="o", label="缺陷修复提交")
        ax.legend()
    ax.set_title("逐年提交数量变化")
    ax.set_xlabel("年份")
    ax.set_ylabel("提交数量")
    step = max(1, len(years) // 12)
    ax.set_xticks(years[::step])
    ax.tick_params(axis="x", rotation=45)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def plot_time_distribution(time_stats: dict, path: str | Path) -> Path:
    """绘制星期与小时维度的提交分布图。"""
    target = _prepare(path)
    weekday = time_stats.get("by_weekday") or []
    hours = time_stats.get("by_hour") or []
    if not weekday and not hours:
        return _empty_figure(target)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    axes[0].bar(WEEKDAY_NAMES, weekday[:7], color="#88B0A0")
    axes[0].set_title("按星期分布")
    axes[0].set_ylabel("提交数量")
    axes[1].bar([str(h) for h in range(24)], hours[:24], color="#C49A6C")
    axes[1].set_title("按小时分布")
    axes[1].set_xlabel("小时")
    axes[1].tick_params(axis="x", rotation=45)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def plot_top_authors(authors: list[dict], path: str | Path, top_n: int = 10) -> Path:
    """绘制核心贡献者提交量水平柱状图。"""
    target = _prepare(path)
    if not authors:
        return _empty_figure(target)

    selected = authors[:top_n]
    labels = [item["author"] for item in selected][::-1]
    values = [item["commits"] for item in selected][::-1]
    fig, ax = plt.subplots(figsize=(8, max(3, 0.4 * len(labels) + 1)))
    bars = ax.barh(labels, values, color="#9C8AC2")
    ax.set_title("核心贡献者提交数量 Top %d" % len(labels))
    ax.set_xlabel("提交数量")
    for bar, value in zip(bars, values):
        ax.text(value, bar.get_y() + bar.get_height() / 2, str(value), va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def plot_hotspots(hotspots: list[dict], path: str | Path, top_n: int = 10) -> Path:
    """绘制热点文件改动次数水平柱状图。"""
    target = _prepare(path)
    if not hotspots:
        return _empty_figure(target)

    selected = hotspots[:top_n]
    labels = [_shorten(item["path"]) for item in selected][::-1]
    values = [item["changes"] for item in selected][::-1]
    fig, ax = plt.subplots(figsize=(9, max(3, 0.45 * len(labels) + 1)))
    bars = ax.barh(labels, values, color="#D98E73")
    ax.set_title("热点文件改动次数 Top %d" % len(labels))
    ax.set_xlabel("改动次数")
    for bar, value in zip(bars, values):
        ax.text(value, bar.get_y() + bar.get_height() / 2, str(value), va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def plot_top_complexity(functions: list[dict], path: str | Path, top_n: int = 10) -> Path:
    """绘制高复杂度函数水平柱状图。"""
    target = _prepare(path)
    if not functions:
        return _empty_figure(target)

    selected = functions[:top_n]
    labels = [_shorten(f'{item["path"]}::{item["qualified_name"]}', 48) for item in selected][::-1]
    values = [item["complexity"] for item in selected][::-1]
    fig, ax = plt.subplots(figsize=(9, max(3, 0.45 * len(labels) + 1)))
    bars = ax.barh(labels, values, color="#6E8B3D")
    ax.set_title("圈复杂度最高的函数 Top %d" % len(labels))
    ax.set_xlabel("圈复杂度")
    for bar, value in zip(bars, values):
        ax.text(value, bar.get_y() + bar.get_height() / 2, str(value), va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(target, dpi=150)
    plt.close(fig)
    return target


def _shorten(text: str, limit: int = 40) -> str:
    if len(text) <= limit:
        return text
    return "..." + text[-(limit - 3):]
