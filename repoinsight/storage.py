"""基于 SQLite 的持久化存储层。

本模块实现 RepoInsight 的核心数据库访问类 ``RepoDatabase``，
该类封装了提交记录、文件变更、静态分析结果与指标数据的读写操作。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .models import CommitRecord, FileAnalysis, FileChange, FunctionInfo

SCHEMA = """
CREATE TABLE IF NOT EXISTS commits (
    sha TEXT PRIMARY KEY,
    author TEXT NOT NULL,
    email TEXT NOT NULL,
    date TEXT NOT NULL,
    message TEXT NOT NULL,
    parents TEXT NOT NULL,
    change_type TEXT NOT NULL,
    scope TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS file_changes (
    sha TEXT NOT NULL,
    path TEXT NOT NULL,
    added INTEGER NOT NULL,
    deleted INTEGER NOT NULL,
    is_binary INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (sha, path)
);

CREATE INDEX IF NOT EXISTS idx_changes_path ON file_changes(path);

CREATE TABLE IF NOT EXISTS file_analyses (
    path TEXT PRIMARY KEY,
    lines INTEGER NOT NULL,
    total_complexity INTEGER NOT NULL,
    max_complexity INTEGER NOT NULL,
    classes TEXT NOT NULL DEFAULT '[]',
    parse_error TEXT
);

CREATE TABLE IF NOT EXISTS function_complexity (
    path TEXT NOT NULL,
    qualified_name TEXT NOT NULL,
    lineno INTEGER NOT NULL,
    complexity INTEGER NOT NULL,
    params TEXT NOT NULL DEFAULT '',
    returns TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (path, qualified_name)
);

CREATE TABLE IF NOT EXISTS metrics (
    name TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);
"""


class RepoDatabase:
    """RepoInsight 的核心数据访问类（SQLite 持久化）。

    类名由 Repository 与 Database 组合而成，承担提交历史与静态
    分析结果的存储、查询职责。
    """

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "RepoDatabase":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # ------------------------------------------------------------------
    # 提交历史
    # ------------------------------------------------------------------
    def save_commits(self, commits: list[CommitRecord]) -> int:
        """批量保存提交记录及其文件变更，返回写入的提交数量。"""
        with self.conn:
            for commit in commits:
                self.conn.execute(
                    "INSERT OR REPLACE INTO commits "
                    "(sha, author, email, date, message, parents, change_type, scope) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        commit.sha,
                        commit.author,
                        commit.email,
                        commit.date.isoformat(),
                        commit.message,
                        json.dumps(commit.parents, ensure_ascii=False),
                        commit.change_type,
                        commit.scope,
                    ),
                )
                self.conn.execute("DELETE FROM file_changes WHERE sha = ?", (commit.sha,))
                self.conn.executemany(
                    "INSERT INTO file_changes (sha, path, added, deleted, is_binary) "
                    "VALUES (?, ?, ?, ?, ?)",
                    [
                        (
                            commit.sha,
                            change.path,
                            change.added,
                            change.deleted,
                            int(change.is_binary),
                        )
                        for change in commit.changes
                    ],
                )
        return len(commits)

    def load_commits(self) -> list[CommitRecord]:
        """按提交时间顺序读取全部提交记录。"""
        change_map: dict[str, list[FileChange]] = {}
        for row in self.conn.execute(
            "SELECT sha, path, added, deleted, is_binary FROM file_changes"
        ):
            change_map.setdefault(row["sha"], []).append(
                FileChange(
                    path=row["path"],
                    added=row["added"],
                    deleted=row["deleted"],
                    is_binary=bool(row["is_binary"]),
                )
            )

        commits: list[CommitRecord] = []
        for row in self.conn.execute("SELECT * FROM commits ORDER BY date ASC, sha ASC"):
            commits.append(
                CommitRecord(
                    sha=row["sha"],
                    author=row["author"],
                    email=row["email"],
                    date=datetime.fromisoformat(row["date"]),
                    message=row["message"],
                    parents=json.loads(row["parents"]),
                    changes=change_map.get(row["sha"], []),
                    change_type=row["change_type"],
                    scope=row["scope"],
                )
            )
        return commits

    def count_commits(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) AS cnt FROM commits").fetchone()
        return int(row["cnt"])

    # ------------------------------------------------------------------
    # 静态分析结果
    # ------------------------------------------------------------------
    def save_file_analyses(self, analyses: list[FileAnalysis]) -> int:
        """保存文件级与函数级静态分析结果。"""
        with self.conn:
            for analysis in analyses:
                self.conn.execute(
                    "INSERT OR REPLACE INTO file_analyses "
                    "(path, lines, total_complexity, max_complexity, classes, parse_error) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        analysis.path,
                        analysis.lines,
                        analysis.total_complexity,
                        analysis.max_complexity,
                        json.dumps(analysis.classes, ensure_ascii=False),
                        analysis.parse_error,
                    ),
                )
                self.conn.execute(
                    "DELETE FROM function_complexity WHERE path = ?", (analysis.path,)
                )
                self.conn.executemany(
                    "INSERT OR REPLACE INTO function_complexity "
                    "(path, qualified_name, lineno, complexity, params, returns) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        (
                            analysis.path,
                            func.qualified_name,
                            func.lineno,
                            func.complexity,
                            ",".join(func.params),
                            func.returns,
                        )
                        for func in analysis.functions
                    ],
                )
        return len(analyses)

    def load_file_analyses(self) -> list[FileAnalysis]:
        """读取全部文件级静态分析结果及其函数明细。"""
        func_map: dict[str, list[FunctionInfo]] = {}
        for row in self.conn.execute(
            "SELECT path, qualified_name, lineno, complexity, params, returns "
            "FROM function_complexity ORDER BY path, lineno"
        ):
            params = tuple(p for p in row["params"].split(",") if p)
            func_map.setdefault(row["path"], []).append(
                FunctionInfo(
                    qualified_name=row["qualified_name"],
                    lineno=row["lineno"],
                    complexity=row["complexity"],
                    params=params,
                    returns=row["returns"],
                )
            )

        analyses: list[FileAnalysis] = []
        for row in self.conn.execute(
            "SELECT path, lines, classes, parse_error FROM file_analyses ORDER BY path"
        ):
            analyses.append(
                FileAnalysis(
                    path=row["path"],
                    lines=row["lines"],
                    classes=json.loads(row["classes"]),
                    functions=func_map.get(row["path"], []),
                    parse_error=row["parse_error"],
                )
            )
        return analyses

    # ------------------------------------------------------------------
    # 通用指标
    # ------------------------------------------------------------------
    def save_metrics(self, name: str, payload: dict) -> None:
        """将任意统计指标以 JSON 形式保存。"""
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO metrics (name, payload) VALUES (?, ?)",
                (name, json.dumps(payload, ensure_ascii=False, indent=2)),
            )

    def load_metrics(self, name: str) -> dict | None:
        """读取指定名称的指标数据。"""
        row = self.conn.execute(
            "SELECT payload FROM metrics WHERE name = ?", (name,)
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["payload"])

    def list_metrics(self) -> list[str]:
        """返回已保存的全部指标名称。"""
        return [row["name"] for row in self.conn.execute("SELECT name FROM metrics ORDER BY name")]
