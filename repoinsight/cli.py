"""RepoInsight 命令行入口。"""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .collector import CollectorError
from .report import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repoinsight",
        description="基于 Git 历史与 AST/libcst 的 Python 开源项目演化分析工具",
    )
    parser.add_argument("--version", action="version", version=f"repoinsight {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="分析仓库并生成报告")
    analyze.add_argument(
        "--repo",
        required=True,
        help="本地仓库路径或远程仓库 URL",
    )
    analyze.add_argument(
        "--out",
        default="outputs",
        help="输出目录（默认 outputs）",
    )
    analyze.add_argument(
        "--max-commits",
        type=int,
        default=None,
        help="最多分析的提交数量",
    )
    analyze.add_argument("--old-rev", default=None, help="演化对比的旧版本（如 2.0.0）")
    analyze.add_argument("--new-rev", default=None, help="演化对比的新版本（如 HEAD）")
    analyze.add_argument("--top-n", type=int, default=15, help="统计榜单条数")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "analyze":
        try:
            result, report_path = run_pipeline(
                repo=args.repo,
                out_dir=args.out,
                max_commits=args.max_commits,
                old_rev=args.old_rev,
                new_rev=args.new_rev,
                top_n=args.top_n,
            )
        except (CollectorError, FileNotFoundError) as exc:
            print(f"分析失败：{exc}", file=sys.stderr)
            return 1
        summary = result.summary
        print(f"分析完成：共 {summary.get('total_commits', 0)} 次提交，"
              f"{summary.get('authors', 0)} 位贡献者")
        print(f"分析报告：{report_path}")
        print(f"图表目录：{report_path.parent / 'charts'}")
        return 0
    return 0
