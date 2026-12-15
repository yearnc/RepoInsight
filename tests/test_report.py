from __future__ import annotations

from repoinsight import charts
from repoinsight.models import EvolutionDiff
from repoinsight.report import (
    AnalysisResult,
    render_markdown,
    resolve_repo_path,
    run_analysis,
    run_pipeline,
)
from repoinsight.storage import RepoDatabase


def test_run_pipeline(sample_repo, tmp_path):
    out_dir = tmp_path / "out"
    result, report_path = run_pipeline(
        repo=str(sample_repo["path"]),
        out_dir=out_dir,
        old_rev=sample_repo["commits"][0],
        new_rev="HEAD",
    )
    assert report_path.exists()
    assert result.summary["total_commits"] == 5
    assert result.evolution is not None
    assert result.type_distribution["fix"] == 1

    for chart_path in result.charts.values():
        assert chart_path.endswith(".png")
        assert (out_dir / "charts").exists()

    report_text = report_path.read_text(encoding="utf-8")
    assert "分析概览" in report_text
    assert "提交类型分布" in report_text
    assert "版本演化分析" in report_text
    assert "`RepoDatabase`" in report_text

    with RepoDatabase(out_dir / "repoinsight.db") as db:
        assert db.count_commits() == 5
        assert db.load_metrics("summary")["total_commits"] == 5
        assert db.load_metrics("evolution") is not None
        assert len(db.load_file_analyses()) >= 1
        assert "bugfix" in db.list_metrics()


def test_run_analysis_without_evolution(sample_repo, tmp_path):
    result = run_analysis(sample_repo["path"], tmp_path / "out2")
    assert result.evolution is None
    report_path = render_markdown(result, tmp_path / "out2")
    assert "未指定对比版本" in report_path.read_text(encoding="utf-8")


def test_render_markdown_empty_result(tmp_path):
    result = AnalysisResult(
        repo_path=str(tmp_path / "demo"),
        repo_info={"branch": "main", "head_sha": "0" * 40},
        generated_at="2024-01-01 00:00:00",
        summary={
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
        },
        evolution=EvolutionDiff(old_rev="v1", new_rev="v2"),
        db_path=str(tmp_path / "demo.db"),
    )
    report_path = render_markdown(result, tmp_path)
    text = report_path.read_text(encoding="utf-8")
    assert "该仓库暂无提交记录" in text
    assert "两个版本之间未检测到函数签名层面的变化" in text


def test_resolve_repo_path(tmp_path, monkeypatch):
    local = tmp_path / "local"
    local.mkdir()
    assert resolve_repo_path(str(local), tmp_path / "out") == local.resolve()

    try:
        resolve_repo_path(str(tmp_path / "missing"), tmp_path / "out")
    except FileNotFoundError:
        pass
    else:  # pragma: no cover
        raise AssertionError("应当抛出 FileNotFoundError")

    def fake_clone(url, destination):
        destination.mkdir(parents=True, exist_ok=True)
        return destination

    monkeypatch.setattr("repoinsight.report.clone_repository", fake_clone)
    remote = resolve_repo_path("https://github.com/example/demo.git", tmp_path / "out")
    assert remote == tmp_path / "out" / "repo_cache" / "demo"


def test_charts_empty_data(tmp_path):
    cases = [
        charts.plot_commit_types({}, tmp_path / "a.png"),
        charts.plot_yearly_commits({}, tmp_path / "b.png"),
        charts.plot_time_distribution({}, tmp_path / "c.png"),
        charts.plot_top_authors([], tmp_path / "d.png"),
        charts.plot_hotspots([], tmp_path / "e.png"),
        charts.plot_top_complexity([], tmp_path / "f.png"),
    ]
    for path in cases:
        assert path.exists()
        assert path.stat().st_size > 0
