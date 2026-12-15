from __future__ import annotations

from repoinsight.models import FileAnalysis, FunctionInfo
from repoinsight.storage import RepoDatabase


def test_commit_roundtrip(tmp_path, synthetic_commits):
    db_path = tmp_path / "data" / "test.db"
    with RepoDatabase(db_path) as db:
        assert db.count_commits() == 0
        assert db.save_commits(synthetic_commits) == 5
        assert db.count_commits() == 5

        loaded = db.load_commits()
        assert len(loaded) == 5
        first = loaded[0]
        assert first.sha == "c1"
        assert first.change_type == "feat"
        assert first.parents == ["parent0"]
        assert {c.path for c in first.changes} == {"pkg/core.py", "README.md"}

        # 重复保存应覆盖而非报错
        db.save_commits(synthetic_commits[:1])
        assert db.count_commits() == 5


def test_file_analyses_roundtrip(tmp_path):
    db_path = tmp_path / "analyses.db"
    analyses = [
        FileAnalysis(
            path="pkg/core.py",
            lines=20,
            classes=["Engine"],
            functions=[
                FunctionInfo("Engine.run", 3, 3, ("self", "x"), "int"),
                FunctionInfo("Engine.stop", 10, 1),
            ],
        ),
        FileAnalysis(path="broken.py", lines=2, parse_error="invalid syntax"),
    ]
    with RepoDatabase(db_path) as db:
        assert db.save_file_analyses(analyses) == 2
        loaded = db.load_file_analyses()
        assert len(loaded) == 2
        core = next(item for item in loaded if item.path == "pkg/core.py")
        assert core.lines == 20
        assert core.classes == ["Engine"]
        assert len(core.functions) == 2
        assert core.total_complexity == 4
        assert core.max_complexity == 3
        assert core.avg_complexity == 2.0
        broken = next(item for item in loaded if item.path == "broken.py")
        assert broken.parse_error == "invalid syntax"


def test_metrics_roundtrip(tmp_path):
    db_path = tmp_path / "metrics.db"
    with RepoDatabase(db_path) as db:
        assert db.load_metrics("missing") is None
        db.save_metrics("summary", {"total": 3, "label": "测试"})
        db.save_metrics("other", [1, 2, 3])
        assert db.load_metrics("summary") == {"total": 3, "label": "测试"}
        assert set(db.list_metrics()) == {"other", "summary"}
