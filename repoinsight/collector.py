"""Git 仓库历史采集模块。

使用 GitPython 访问仓库元信息，并通过 ``git log --numstat`` 一次性批量
读取提交历史与文件级增删行数，避免逐提交计算差异带来的性能开销。
"""

from __future__ import annotations

import re
import subprocess
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from git import InvalidGitRepositoryError, NoSuchPathError, Repo

from .models import CommitRecord, FileChange

# 记录分隔符（US/RS 控制字符，提交信息中不会出现）
_FIELD_SEP = "\x1f"
_RECORD_SEP = "\x1e"
_BODY_END = "\x1d"
_LOG_PREFIX = "__COMMIT__"
# 记录分隔符置于每条提交的头部：git 会先输出 format，再输出该提交的 numstat
_LOG_FORMAT = (
    f"{_RECORD_SEP}{_LOG_PREFIX}{_FIELD_SEP}%H{_FIELD_SEP}%an{_FIELD_SEP}%ae"
    f"{_FIELD_SEP}%aI{_FIELD_SEP}%P{_FIELD_SEP}%B{_BODY_END}"
)
_NUMSTAT_RE = re.compile(r"^(\d+|-)\t(\d+|-)\t(.+)$")


class CollectorError(RuntimeError):
    """采集仓库历史失败时抛出的异常。"""


def _run_git(repo_path: str | Path, *args: str) -> str:
    """在指定仓库中执行 git 命令并返回标准输出。"""
    cmd = ["git", "-C", str(repo_path), *args]
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            check=True,
        )
    except FileNotFoundError as exc:  # pragma: no cover - 环境缺少 git
        raise CollectorError("未找到 git 可执行文件，请先安装 Git") from exc
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr.decode("utf-8", errors="replace").strip()
        raise CollectorError(f"git 命令执行失败: {stderr}") from exc
    return completed.stdout.decode("utf-8", errors="replace")


def get_repo_info(repo_path: str | Path) -> dict[str, str]:
    """读取仓库的基本元信息（分支、最新提交、工作区状态）。"""
    try:
        repo = Repo(str(repo_path))
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        raise CollectorError(f"不是有效的 Git 仓库: {repo_path}") from exc

    try:
        branch = repo.active_branch.name
    except TypeError:  # 分离头指针状态
        branch = "(detached)"
    head_commit = repo.head.commit
    return {
        "path": str(Path(repo_path).resolve()),
        "branch": branch,
        "head_sha": head_commit.hexsha,
        "head_summary": head_commit.summary,
    }


def parse_log_output(output: str) -> list[CommitRecord]:
    """解析 ``git log`` 输出的原始文本，转换为提交记录列表。"""
    records: list[CommitRecord] = []
    for chunk in output.split(_RECORD_SEP):
        chunk = chunk.strip("\r\n")
        if not chunk:
            continue
        if _BODY_END not in chunk:
            continue
        header, numstat_part = chunk.split(_BODY_END, 1)
        header = header.lstrip("\r\n")
        if not header.startswith(_LOG_PREFIX):
            continue
        fields = header[len(_LOG_PREFIX):].lstrip(_FIELD_SEP).split(_FIELD_SEP, 5)
        if len(fields) < 6:
            continue
        sha, author, email, date_text, parents_text, message = fields[:6]
        # 统一姓名 Unicode 规范化形式，避免同一作者因组合字符被拆成多条记录
        author = unicodedata.normalize("NFC", author)
        try:
            date = datetime.fromisoformat(date_text)
        except ValueError:
            date = datetime.strptime(date_text[:10], "%Y-%m-%d").replace(
                tzinfo=timezone.utc
            )
        if date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)

        changes: list[FileChange] = []
        for line in numstat_part.splitlines():
            line = line.strip()
            if not line:
                continue
            match = _NUMSTAT_RE.match(line)
            if not match:
                continue
            added_text, deleted_text, path = match.groups()
            if added_text == "-" or deleted_text == "-":
                changes.append(FileChange(path=path, added=0, deleted=0, is_binary=True))
            else:
                changes.append(
                    FileChange(
                        path=path,
                        added=int(added_text),
                        deleted=int(deleted_text),
                        is_binary=False,
                    )
                )

        records.append(
            CommitRecord(
                sha=sha,
                author=author,
                email=email,
                date=date,
                message=message,
                parents=parents_text.split(),
                changes=changes,
            )
        )
    return records


def collect_history(
    repo_path: str | Path,
    max_commits: int | None = None,
    rev: str = "HEAD",
) -> list[CommitRecord]:
    """采集仓库指定修订之前的全部提交历史。

    Args:
        repo_path: 本地 Git 仓库路径。
        max_commits: 最多采集的提交数量；``None`` 表示不限制。
        rev: 起始修订版本，默认为 ``HEAD``。

    Returns:
        按时间倒序排列的提交记录列表。
    """
    if not Path(repo_path).exists():
        raise CollectorError(f"仓库路径不存在: {repo_path}")
    args = [
        "log",
        rev,
        "--no-renames",
        "--date=iso-strict",
        f"--pretty=format:{_LOG_FORMAT}",
        "--numstat",
    ]
    if max_commits is not None:
        if max_commits <= 0:
            raise CollectorError("max_commits 必须为正整数")
        args.append(f"-n{max_commits}")
    output = _run_git(repo_path, *args)
    return parse_log_output(output)


def clone_repository(url: str, destination: str | Path) -> Path:
    """克隆远程仓库到本地目录，返回仓库路径。"""
    dest = Path(destination)
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        Repo.clone_from(url, str(dest))
    except Exception as exc:  # GitPython 抛出多种异常类型
        raise CollectorError(f"克隆仓库失败: {exc}") from exc
    return dest
