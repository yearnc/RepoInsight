from __future__ import annotations

import pytest

from repoinsight.cli import build_parser, main


def test_build_parser_analyze_args():
    parser = build_parser()
    args = parser.parse_args(
        ["analyze", "--repo", "path", "--out", "out", "--max-commits", "10",
         "--old-rev", "1.0", "--new-rev", "HEAD", "--top-n", "5"]
    )
    assert args.command == "analyze"
    assert args.repo == "path"
    assert args.max_commits == 10
    assert args.old_rev == "1.0"
    assert args.top_n == 5


def test_main_analyze_success(sample_repo, tmp_path, capsys):
    out_dir = tmp_path / "cli_out"
    code = main(
        [
            "analyze",
            "--repo",
            str(sample_repo["path"]),
            "--out",
            str(out_dir),
            "--old-rev",
            sample_repo["commits"][0],
            "--new-rev",
            "HEAD",
        ]
    )
    assert code == 0
    captured = capsys.readouterr()
    assert "分析完成" in captured.out
    assert (out_dir / "analysis_report.md").exists()


def test_main_invalid_repo(tmp_path, capsys):
    code = main(["analyze", "--repo", str(tmp_path / "missing"), "--out", str(tmp_path / "o")])
    assert code == 1
    assert "分析失败" in capsys.readouterr().err

    plain = tmp_path / "plain"
    plain.mkdir()
    code = main(["analyze", "--repo", str(plain), "--out", str(tmp_path / "o2")])
    assert code == 1


def test_cli_version():
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0


def test_module_entry_point():
    import subprocess
    import sys

    completed = subprocess.run(
        [sys.executable, "-m", "repoinsight", "--version"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "repoinsight" in completed.stdout
