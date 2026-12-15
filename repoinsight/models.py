"""项目数据模型定义。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class FileChange:
    """单个提交中对某个文件的变更记录。"""

    path: str
    added: int
    deleted: int
    is_binary: bool = False


@dataclass
class CommitRecord:
    """一条 Git 提交记录及其文件变更统计。"""

    sha: str
    author: str
    email: str
    date: datetime
    message: str
    parents: list[str] = field(default_factory=list)
    changes: list[FileChange] = field(default_factory=list)
    change_type: str = "other"
    scope: str = ""

    @property
    def subject(self) -> str:
        """提交信息的首行标题。"""
        return self.message.strip().splitlines()[0] if self.message.strip() else ""

    @property
    def is_merge(self) -> bool:
        """是否为合并提交（父提交多于一个）。"""
        return len(self.parents) > 1

    @property
    def additions(self) -> int:
        """新增代码行数（不统计二进制文件）。"""
        return sum(c.added for c in self.changes if not c.is_binary)

    @property
    def deletions(self) -> int:
        """删除代码行数（不统计二进制文件）。"""
        return sum(c.deleted for c in self.changes if not c.is_binary)

    @property
    def files_changed(self) -> int:
        """本次提交涉及的文件数量。"""
        return len(self.changes)


@dataclass(frozen=True)
class FunctionInfo:
    """函数级静态分析结果。"""

    qualified_name: str
    lineno: int
    complexity: int
    params: tuple[str, ...] = ()
    returns: str = ""


@dataclass
class FileAnalysis:
    """单个 Python 源文件的 AST 静态分析结果。"""

    path: str
    lines: int = 0
    classes: list[str] = field(default_factory=list)
    functions: list[FunctionInfo] = field(default_factory=list)
    parse_error: str | None = None

    @property
    def total_complexity(self) -> int:
        return sum(f.complexity for f in self.functions)

    @property
    def max_complexity(self) -> int:
        return max((f.complexity for f in self.functions), default=0)

    @property
    def avg_complexity(self) -> float:
        if not self.functions:
            return 0.0
        return self.total_complexity / len(self.functions)


@dataclass
class ModuleDiff:
    """单个模块在两个版本之间的签名级变化。"""

    path: str
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    modified: list[tuple[str, str, str]] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not (self.added or self.removed or self.modified)


@dataclass
class EvolutionDiff:
    """两个版本之间的代码演化对比结果。"""

    old_rev: str
    new_rev: str
    added_files: list[str] = field(default_factory=list)
    removed_files: list[str] = field(default_factory=list)
    modules: list[ModuleDiff] = field(default_factory=list)

    @property
    def added_signatures(self) -> int:
        return sum(len(m.added) for m in self.modules)

    @property
    def removed_signatures(self) -> int:
        return sum(len(m.removed) for m in self.modules)

    @property
    def modified_signatures(self) -> int:
        return sum(len(m.modified) for m in self.modules)
