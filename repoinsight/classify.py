"""提交信息分类模块。

优先解析 Conventional Commits 规范的前缀（如 ``fix(parser): ...``），
对于不符合规范的历史提交，则依据提交标题中的关键词进行启发式归类。
"""

from __future__ import annotations

import re

from .models import CommitRecord

CONVENTIONAL_RE = re.compile(
    r"^(?P<type>[A-Za-z][A-Za-z-]*)(?:\((?P<scope>[^)]*)\))?!?:\s*(?P<desc>.+)$"
)

KNOWN_TYPES = {
    "feat",
    "fix",
    "docs",
    "test",
    "tests",
    "refactor",
    "perf",
    "style",
    "chore",
    "ci",
    "build",
    "revert",
    "merge",
    "deps",
}

TYPE_ALIASES = {
    "feature": "feat",
    "bugfix": "fix",
    "hotfix": "fix",
    "doc": "docs",
    "test": "test",
    "tests": "test",
    "dependencies": "deps",
    "dependency": "deps",
    "remove": "chore",
}

# 关键词规则按优先级从高到低排列
KEYWORD_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("merge", re.compile(r"^\s*merge\b", re.IGNORECASE)),
    ("revert", re.compile(r"^\s*revert\b", re.IGNORECASE)),
    (
        "fix",
        re.compile(
            r"\b(fix|fixes|fixed|bug|bugs|bugfix|hotfix|patch|resolve|resolves|resolved)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "perf",
        re.compile(r"\b(perf|performance|optimize|optimise|speed\s+up)\b", re.IGNORECASE),
    ),
    (
        "refactor",
        re.compile(
            r"\b(refactor|refactoring|cleanup|clean\s+up|rename|restructure|simplify)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "test",
        re.compile(r"\b(test|tests|testing|pytest|unittest|coverage)\b", re.IGNORECASE),
    ),
    (
        "docs",
        re.compile(r"\b(doc|docs|documentation|readme|docstring|comment|comments)\b", re.IGNORECASE),
    ),
    (
        "deps",
        re.compile(r"\b(dependabot|bump|dependencies|dependency|upgrade)\b", re.IGNORECASE),
    ),
    (
        "ci",
        re.compile(r"\b(ci|travis|workflow|github\s+actions|tox)\b", re.IGNORECASE),
    ),
    (
        "build",
        re.compile(r"\b(build|packaging|setuptools|wheel)\b", re.IGNORECASE),
    ),
    (
        "style",
        re.compile(r"\b(style|format|formatting|lint|pep8|flake8|black)\b", re.IGNORECASE),
    ),
    (
        "feat",
        re.compile(
            r"^\s*(add|adds|added|implement|implemented|introduce|introduced|"
            r"support|supports|allow|allows|enable|enables|new|feature)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "chore",
        re.compile(
            r"^\s*(chore|release|version|update|move|remove|delete|drop)\b",
            re.IGNORECASE,
        ),
    ),
]


def classify_commit(message: str) -> tuple[str, str]:
    """对单条提交信息进行分类。

    Returns:
        ``(change_type, scope)`` 二元组；无法识别时类型为 ``other``。
    """
    subject = message.strip().splitlines()[0].strip() if message.strip() else ""
    if not subject:
        return "other", ""

    match = CONVENTIONAL_RE.match(subject)
    if match:
        raw_type = match.group("type").lower()
        scope = (match.group("scope") or "").strip()
        normalized = TYPE_ALIASES.get(raw_type, raw_type)
        if normalized in KNOWN_TYPES:
            return normalized, scope

    for change_type, pattern in KEYWORD_RULES:
        if pattern.search(subject):
            return change_type, ""

    return "other", ""


def apply_classification(commits: list[CommitRecord]) -> list[CommitRecord]:
    """为提交记录列表填充 ``change_type`` 与 ``scope`` 字段。"""
    for commit in commits:
        change_type, scope = classify_commit(commit.message)
        commit.change_type = change_type
        commit.scope = scope
    return commits
