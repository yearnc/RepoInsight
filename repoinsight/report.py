"""分析流水线与 Markdown 报告生成模块。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import charts
from .ast_analysis import (
    aggregate_ast,
    analyze_revision,
    compare_revisions,
    evolution_to_dict,
)
from .classify import apply_classification
from .collector import (
    clone_repository,
    collect_history,
    get_repo_info,
)
from .models import EvolutionDiff, FileAnalysis
from .statistics import (
    author_statistics,
    basic_summary,
    bugfix_statistics,
    churn_by_year,
    commit_type_distribution,
    contributor_concentration,
    hotspot_files,
    time_distribution,
)
from .storage import RepoDatabase

DEFAULT_DB_NAME = "repoinsight.db"


@dataclass
class AnalysisResult:
    """一次完整分析流程的结果集合。"""

    repo_path: str
    repo_info: dict
    generated_at: str
    summary: dict = field(default_factory=dict)
    type_distribution: dict = field(default_factory=dict)
    authors: list = field(default_factory=list)
    time_stats: dict = field(default_factory=dict)
    churn_by_year: dict = field(default_factory=dict)
    hotspots: list = field(default_factory=list)
    bugfix: dict = field(default_factory=dict)
    concentration: dict = field(default_factory=dict)
    ast_summary: dict = field(default_factory=dict)
    file_analyses: list[FileAnalysis] = field(default_factory=list)
    evolution: EvolutionDiff | None = None
    charts: dict[str, str] = field(default_factory=dict)
    db_path: str = ""


def resolve_repo_path(repo: str, out_dir: str | Path) -> Path:
    """将命令行传入的仓库参数解析为本地路径，必要时自动克隆。"""
    if repo.startswith(("http://", "https://", "git@")) or repo.endswith(".git"):
        name = repo.rstrip("/").split("/")[-1]
        if name.endswith(".git"):
            name = name[:-4]
        destination = Path(out_dir) / "repo_cache" / name
        return clone_repository(repo, destination)
    path = Path(repo).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"仓库路径不存在: {path}")
    return path


def run_analysis(
    repo_path: str | Path,
    out_dir: str | Path,
    max_commits: int | None = None,
    old_rev: str | None = None,
    new_rev: str | None = None,
    top_n: int = 15,
) -> AnalysisResult:
    """执行完整分析流水线：采集、分类、统计、AST 分析、演化对比、绘图、入库。"""
    repo_path = Path(repo_path)
    out = Path(out_dir)
    charts_dir = out / "charts"
    out.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)

    repo_info = get_repo_info(repo_path)
    commits = collect_history(repo_path, max_commits=max_commits)
    apply_classification(commits)

    summary = basic_summary(commits)
    type_dist = commit_type_distribution(commits)
    authors = author_statistics(commits, top_n=top_n)
    time_stats = time_distribution(commits)
    churn = churn_by_year(commits)
    hotspots = hotspot_files(commits, top_n=top_n)
    bugfix = bugfix_statistics(commits, top_n=10)
    concentration = contributor_concentration(commits)

    analyses = analyze_revision(repo_path, rev="HEAD")
    ast_summary = aggregate_ast(analyses, top_n=10)

    evolution: EvolutionDiff | None = None
    if old_rev and new_rev:
        evolution = compare_revisions(repo_path, old_rev, new_rev)

    chart_paths = {
        "commit_types": str(
            charts.plot_commit_types(type_dist, charts_dir / "commit_types.png")
        ),
        "yearly_commits": str(
            charts.plot_yearly_commits(
                churn,
                charts_dir / "yearly_commits.png",
                fix_per_year=bugfix.get("per_year", {}),
            )
        ),
        "time_distribution": str(
            charts.plot_time_distribution(time_stats, charts_dir / "time_distribution.png")
        ),
        "top_authors": str(
            charts.plot_top_authors(authors, charts_dir / "top_authors.png")
        ),
        "hotspots": str(
            charts.plot_hotspots(hotspots, charts_dir / "hotspots.png")
        ),
        "top_complexity": str(
            charts.plot_top_complexity(
                ast_summary.get("top_complex_functions", []),
                charts_dir / "top_complexity.png",
            )
        ),
    }

    db_path = out / DEFAULT_DB_NAME
    with RepoDatabase(db_path) as db:
        db.save_commits(commits)
        db.save_file_analyses(analyses)
        db.save_metrics("summary", summary)
        db.save_metrics("type_distribution", type_dist)
        db.save_metrics("authors", authors)
        db.save_metrics("time_stats", time_stats)
        db.save_metrics("churn_by_year", churn)
        db.save_metrics("hotspots", hotspots)
        db.save_metrics("bugfix", bugfix)
        db.save_metrics("concentration", concentration)
        db.save_metrics("ast_summary", ast_summary)
        if evolution is not None:
            db.save_metrics("evolution", evolution_to_dict(evolution))

    return AnalysisResult(
        repo_path=str(repo_path),
        repo_info=repo_info,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        summary=summary,
        type_distribution=type_dist,
        authors=authors,
        time_stats=time_stats,
        churn_by_year=churn,
        hotspots=hotspots,
        bugfix=bugfix,
        concentration=concentration,
        ast_summary=ast_summary,
        file_analyses=analyses,
        evolution=evolution,
        charts=chart_paths,
        db_path=str(db_path),
    )


def _table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _fmt_int(value: int) -> str:
    return f"{value:,}"


def render_markdown(result: AnalysisResult, out_dir: str | Path) -> Path:
    """根据分析结果生成 Markdown 格式的分析报告。"""
    out = Path(out_dir)
    repo_name = Path(result.repo_path).name
    s = result.summary
    lines: list[str] = []
    lines.append(f"# {repo_name} 仓库提交历史与代码演化分析报告")
    lines.append("")
    lines.append(f"- 分析仓库：`{result.repo_path}`")
    lines.append(f"- 当前分支：`{result.repo_info.get('branch', '')}`")
    lines.append(f"- 最新提交：`{result.repo_info.get('head_sha', '')[:12]}`")
    lines.append(f"- 报告生成时间：{result.generated_at}")
    lines.append("")

    lines.append("## 1 分析概览")
    lines.append("")
    if s.get("total_commits"):
        rows = [
            ["提交总数", _fmt_int(s["total_commits"])],
            ["非合并提交数", _fmt_int(s["non_merge_commits"])],
            ["合并提交数", _fmt_int(s["merge_commits"])],
            ["贡献者数量", str(s["authors"])],
            ["时间跨度", f"{s['first_date']} ~ {s['last_date']}（{s['span_days']} 天）"],
            ["新增代码行数", _fmt_int(s["total_additions"])],
            ["删除代码行数", _fmt_int(s["total_deletions"])],
            ["净增代码行数", _fmt_int(s["net_lines"])],
            ["平均每次提交涉及文件数", str(s["avg_files_per_commit"])],
        ]
        lines.append(_table(["指标", "数值"], rows))
    else:
        lines.append("该仓库暂无提交记录。")
    lines.append("")

    lines.append("## 2 提交类型分布")
    lines.append("")
    if result.type_distribution:
        total = sum(result.type_distribution.values())
        rows = [
            [change_type, str(count), f"{count / total * 100:.1f}%"]
            for change_type, count in result.type_distribution.items()
        ]
        lines.append(_table(["提交类型", "数量", "占比"], rows))
    else:
        lines.append("暂无提交类型数据。")
    lines.append("")
    lines.append(f"![提交类型分布](charts/commit_types.png)")
    lines.append("")

    lines.append("## 3 提交时间分布")
    lines.append("")
    if result.churn_by_year:
        rows = [
            [
                year,
                str(item["commits"]),
                _fmt_int(item["additions"]),
                _fmt_int(item["deletions"]),
            ]
            for year, item in result.churn_by_year.items()
        ]
        lines.append(_table(["年份", "提交数", "新增行数", "删除行数"], rows))
    else:
        lines.append("暂无时间分布数据。")
    lines.append("")
    lines.append("![逐年提交变化](charts/yearly_commits.png)")
    lines.append("")
    lines.append("![星期与小时分布](charts/time_distribution.png)")
    lines.append("")

    lines.append("## 4 作者贡献分析")
    lines.append("")
    if result.authors:
        rows = [
            [
                item["author"],
                str(item["commits"]),
                f"{item['share']:.2f}%",
                _fmt_int(item["additions"]),
                _fmt_int(item["deletions"]),
            ]
            for item in result.authors
        ]
        lines.append(_table(["作者", "提交数", "占比", "新增行数", "删除行数"], rows))
        c = result.concentration
        lines.append("")
        lines.append(
            f"贡献集中度：贡献者共 {c['author_count']} 人，"
            f"排名第一的作者贡献 {c['top1_share_percent']}% 的提交，"
            f"前三名合计贡献 {c['top3_share_percent']}% 的提交。"
        )
    else:
        lines.append("暂无作者数据。")
    lines.append("")
    lines.append("![核心贡献者](charts/top_authors.png)")
    lines.append("")

    lines.append("## 5 热点文件分析")
    lines.append("")
    if result.hotspots:
        rows = [
            [
                f"`{item['path']}`",
                str(item["changes"]),
                _fmt_int(item["additions"]),
                _fmt_int(item["deletions"]),
                str(item["fix_commits"]),
            ]
            for item in result.hotspots
        ]
        lines.append(_table(["文件路径", "改动次数", "新增行数", "删除行数", "修复提交数"], rows))
    else:
        lines.append("暂无热点文件数据。")
    lines.append("")
    lines.append("![热点文件](charts/hotspots.png)")
    lines.append("")

    lines.append("## 6 缺陷修复分析")
    lines.append("")
    b = result.bugfix
    if b.get("fix_commits"):
        lines.append(f"- 缺陷修复类提交共 {b['fix_commits']} 次，占非合并提交的 {b['ratio_percent']}%。")
        lines.append(f"- 每次修复平均涉及 {b['avg_files_per_fix']} 个文件。")
        if b.get("per_year"):
            year_text = "、".join(f"{year} 年 {count} 次" for year, count in b["per_year"].items())
            lines.append(f"- 按年份分布：{year_text}。")
        lines.append("")
        rows = [
            [f"`{item['path']}`", str(item["fix_commits"]), _fmt_int(item["additions"] + item["deletions"])]
            for item in b.get("hotspot_files", [])
        ]
        lines.append(_table(["修复高频文件", "涉及修复提交数", "修复增删行数"], rows))
    else:
        lines.append("未识别到缺陷修复类提交。")
    lines.append("")

    lines.append("## 7 代码静态结构分析（AST）")
    lines.append("")
    a = result.ast_summary
    rows = [
        ["分析文件数", str(a.get("analyzed_files", 0))],
        ["解析失败文件数", str(a.get("parse_errors", 0))],
        ["代码总行数", _fmt_int(a.get("total_lines", 0))],
        ["类总数", str(a.get("total_classes", 0))],
        ["函数总数", str(a.get("total_functions", 0))],
        ["函数平均圈复杂度", str(a.get("avg_complexity", 0.0))],
    ]
    lines.append(_table(["指标", "数值"], rows))
    lines.append("")
    top_funcs = a.get("top_complex_functions", [])
    if top_funcs:
        lines.append("圈复杂度最高的函数：")
        lines.append("")
        rows = [
            [
                f"`{item['path']}`",
                f"`{item['qualified_name']}`",
                str(item["lineno"]),
                str(item["complexity"]),
            ]
            for item in top_funcs
        ]
        lines.append(_table(["文件", "函数", "行号", "圈复杂度"], rows))
        lines.append("")
    lines.append("![高复杂度函数](charts/top_complexity.png)")
    lines.append("")

    lines.append("## 8 版本演化分析（libcst）")
    lines.append("")
    if result.evolution is not None:
        evo = result.evolution
        lines.append(f"- 对比版本：`{evo.old_rev}` → `{evo.new_rev}`")
        lines.append(f"- 新增 Python 文件：{len(evo.added_files)} 个；删除 Python 文件：{len(evo.removed_files)} 个")
        lines.append(
            f"- 函数签名变化：新增 {evo.added_signatures} 个，"
            f"删除 {evo.removed_signatures} 个，修改 {evo.modified_signatures} 个"
        )
        lines.append("")
        if evo.modules:
            ranked_modules = sorted(
                evo.modules,
                key=lambda module: -(
                    len(module.added) + len(module.removed) + len(module.modified)
                ),
            )
            rows = []
            for module in ranked_modules[:20]:
                rows.append(
                    [
                        f"`{module.path}`",
                        str(len(module.added)),
                        str(len(module.removed)),
                        str(len(module.modified)),
                    ]
                )
            lines.append(_table(["模块", "新增签名", "删除签名", "修改签名"], rows))
            lines.append("")
            detail_lines: list[str] = []
            for module in ranked_modules[:10]:
                for name, old_sig, new_sig in module.modified:
                    detail_lines.append(
                        f"- `{module.path}`：`{old_sig}` → `{new_sig}`"
                    )
            if detail_lines:
                lines.append("部分签名变更明细：")
                lines.append("")
                lines.extend(detail_lines[:20])
        else:
            lines.append("两个版本之间未检测到函数签名层面的变化。")
    else:
        lines.append("未指定对比版本，跳过版本演化分析。")
    lines.append("")

    lines.append("## 9 数据存储说明")
    lines.append("")
    lines.append(
        "分析结果持久化在 SQLite 数据库中，核心数据访问类为 `RepoDatabase`"
        "（见 `repoinsight/storage.py`），包含 `commits`、`file_changes`、"
        "`file_analyses`、`function_complexity` 与 `metrics` 五张数据表。"
    )
    lines.append("")
    lines.append(f"- 数据库文件：`{Path(result.db_path).name}`")
    lines.append("")

    target = out / "analysis_report.md"
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def run_pipeline(
    repo: str,
    out_dir: str | Path,
    max_commits: int | None = None,
    old_rev: str | None = None,
    new_rev: str | None = None,
    top_n: int = 15,
) -> tuple[AnalysisResult, Path]:
    """解析仓库参数，执行分析并生成 Markdown 报告。"""
    out = Path(out_dir)
    repo_path = resolve_repo_path(repo, out)
    result = run_analysis(
        repo_path,
        out,
        max_commits=max_commits,
        old_rev=old_rev,
        new_rev=new_rev,
        top_n=top_n,
    )
    report_path = render_markdown(result, out)
    return result, report_path
