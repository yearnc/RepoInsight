"""Python 代码静态分析模块。

本模块结合标准库 ``ast`` 与开源解析库 ``libcst``：

* 使用 ``ast`` 统计文件行数、类与函数数量、圈复杂度等结构指标；
* 使用 ``libcst`` 提取函数签名，并对两个版本之间的 Python 模块进行
  API 级别的演化对比。
"""

from __future__ import annotations

import ast
from pathlib import Path

import libcst as cst

from .collector import CollectorError, _run_git
from .models import EvolutionDiff, FileAnalysis, FunctionInfo, ModuleDiff

_CODE_MODULE = cst.Module([])


# ----------------------------------------------------------------------
# 基于 ast 的代码结构分析
# ----------------------------------------------------------------------
class _ComplexityVisitor(ast.NodeVisitor):
    """圈复杂度计算器（McCabe 复杂度）。"""

    def __init__(self) -> None:
        self.complexity = 1

    def visit_If(self, node: ast.If) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_While(self, node: ast.While) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        self.complexity += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        self.complexity += max(0, len(node.values) - 1)
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        self.complexity += len(node.ifs)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        # 嵌套函数单独统计，此处不向下遍历
        return

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        return

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        return


def _function_complexity(node: ast.AST) -> int:
    visitor = _ComplexityVisitor()
    for stmt in node.body:  # type: ignore[attr-defined]
        visitor.visit(stmt)
    return visitor.complexity


def _format_params(args: ast.arguments) -> list[str]:
    params: list[str] = []
    positional = list(getattr(args, "posonlyargs", [])) + list(args.args)
    for arg in positional:
        text = arg.arg
        if arg.annotation is not None:
            text += ": " + ast.unparse(arg.annotation)
        params.append(text)
    if args.vararg is not None:
        text = "*" + args.vararg.arg
        if args.vararg.annotation is not None:
            text += ": " + ast.unparse(args.vararg.annotation)
        params.append(text)
    for arg in args.kwonlyargs:
        text = arg.arg
        if arg.annotation is not None:
            text += ": " + ast.unparse(arg.annotation)
        params.append(text)
    if args.kwarg is not None:
        text = "**" + args.kwarg.arg
        if args.kwarg.annotation is not None:
            text += ": " + ast.unparse(args.kwarg.annotation)
        params.append(text)
    return params


def _collect_definitions(
    body: list[ast.stmt],
    prefix: str,
    functions: list[FunctionInfo],
    classes: list[str],
) -> None:
    for node in body:
        if isinstance(node, ast.ClassDef):
            name = f"{prefix}{node.name}"
            classes.append(name)
            _collect_definitions(node.body, f"{name}.", functions, classes)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            name = f"{prefix}{node.name}"
            returns = ast.unparse(node.returns) if node.returns is not None else ""
            functions.append(
                FunctionInfo(
                    qualified_name=name,
                    lineno=node.lineno,
                    complexity=_function_complexity(node),
                    params=tuple(_format_params(node.args)),
                    returns=returns,
                )
            )
            _collect_definitions(node.body, f"{name}.", functions, classes)


def analyze_source(source: str, path: str = "<string>") -> FileAnalysis:
    """对单个 Python 源文件进行 AST 静态分析。"""
    lines = len(source.splitlines())
    try:
        tree = ast.parse(source, filename=path)
    except (SyntaxError, ValueError) as exc:
        return FileAnalysis(path=path, lines=lines, parse_error=str(exc))

    functions: list[FunctionInfo] = []
    classes: list[str] = []
    _collect_definitions(tree.body, "", functions, classes)
    return FileAnalysis(path=path, lines=lines, classes=classes, functions=functions)


def analyze_revision(
    repo_path: str | Path,
    rev: str = "HEAD",
    max_files: int | None = None,
) -> list[FileAnalysis]:
    """读取仓库指定修订版本中的全部 Python 文件并逐一进行静态分析。"""
    listing = _run_git(repo_path, "ls-tree", "-r", "--name-only", rev)
    py_files = sorted(p for p in listing.splitlines() if p.endswith(".py"))
    if max_files is not None:
        py_files = py_files[:max_files]

    results: list[FileAnalysis] = []
    for path in py_files:
        try:
            source = _run_git(repo_path, "show", f"{rev}:{path}")
        except CollectorError as exc:
            results.append(FileAnalysis(path=path, parse_error=str(exc)))
            continue
        results.append(analyze_source(source, path=path))
    return results


def aggregate_ast(analyses: list[FileAnalysis], top_n: int = 10) -> dict:
    """汇总多个文件的静态分析指标。"""
    valid = [a for a in analyses if a.parse_error is None]
    total_functions = sum(len(a.functions) for a in valid)
    total_complexity = sum(a.total_complexity for a in valid)
    total_lines = sum(a.lines for a in valid)
    return {
        "analyzed_files": len(valid),
        "parse_errors": len(analyses) - len(valid),
        "total_lines": total_lines,
        "total_classes": sum(len(a.classes) for a in valid),
        "total_functions": total_functions,
        "avg_complexity": round(total_complexity / total_functions, 2) if total_functions else 0.0,
        "top_complex_functions": top_complex_functions(analyses, top_n=top_n),
    }


def top_complex_functions(analyses: list[FileAnalysis], top_n: int = 10) -> list[dict]:
    """返回圈复杂度最高的函数列表。"""
    entries: list[dict] = []
    for analysis in analyses:
        for func in analysis.functions:
            entries.append(
                {
                    "path": analysis.path,
                    "qualified_name": func.qualified_name,
                    "lineno": func.lineno,
                    "complexity": func.complexity,
                }
            )
    entries.sort(key=lambda item: (-item["complexity"], item["path"], item["lineno"]))
    return entries[:top_n]


# ----------------------------------------------------------------------
# 基于 libcst 的签名提取与版本演化对比
# ----------------------------------------------------------------------
def _code_of(node: cst.CSTNode) -> str:
    return _CODE_MODULE.code_for_node(node).strip()


def _param_text(param: cst.Param) -> str:
    text = f"{param.star}{param.name.value}"
    if param.annotation is not None:
        text += ": " + _code_of(param.annotation.annotation)
    return text


def _render_params(params: cst.Parameters) -> list[str]:
    items: list[str] = []
    posonly = list(params.posonly_params)
    for param in posonly:
        items.append(_param_text(param))
    if posonly:
        items.append("/")
    for param in params.params:
        items.append(_param_text(param))

    star_arg = params.star_arg
    if isinstance(star_arg, cst.Param):
        items.append(_param_text(star_arg))
    elif params.kwonly_params:
        items.append("*")

    for param in params.kwonly_params:
        items.append(_param_text(param))
    if params.star_kwarg is not None:
        items.append(_param_text(params.star_kwarg))
    return items


def _render_signature(node: cst.FunctionDef) -> str:
    params = ", ".join(_render_params(node.params))
    returns = ""
    if node.returns is not None:
        returns = " -> " + _code_of(node.returns.annotation)
    return f"{node.name.value}({params}){returns}"


class _SignatureCollector(cst.CSTVisitor):
    """从 libcst 语法树中收集所有函数的限定名与签名。"""

    def __init__(self) -> None:
        self.scope: list[str] = []
        self.signatures: dict[str, str] = {}

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        self.scope.append(node.name.value)

    def leave_ClassDef(self, original_node: cst.ClassDef) -> None:
        self.scope.pop()

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        qualified = ".".join([*self.scope, node.name.value])
        self.signatures[qualified] = _render_signature(node)
        self.scope.append(node.name.value)

    def leave_FunctionDef(self, original_node: cst.FunctionDef) -> None:
        self.scope.pop()


def extract_signatures(source: str) -> dict[str, str]:
    """提取源码中所有函数的完整签名映射（限定名 -> 签名字符串）。"""
    try:
        module = cst.parse_module(source)
    except (cst.ParserSyntaxError, ValueError):
        return {}
    collector = _SignatureCollector()
    module.visit(collector)
    return collector.signatures


def compare_sources(old_source: str, new_source: str, path: str) -> ModuleDiff:
    """基于 libcst 签名对比两个版本的同一模块。"""
    old_sigs = extract_signatures(old_source)
    new_sigs = extract_signatures(new_source)

    old_names = set(old_sigs)
    new_names = set(new_sigs)
    added = sorted(new_names - old_names)
    removed = sorted(old_names - new_names)
    modified = sorted(
        (name, old_sigs[name], new_sigs[name])
        for name in old_names & new_names
        if old_sigs[name] != new_sigs[name]
    )
    return ModuleDiff(path=path, added=added, removed=removed, modified=modified)


def compare_revisions(
    repo_path: str | Path,
    old_rev: str,
    new_rev: str,
    max_files: int | None = None,
) -> EvolutionDiff:
    """对比仓库两个修订版本之间发生变化的所有 Python 模块。"""
    status_output = _run_git(
        repo_path,
        "diff",
        "--name-status",
        "--no-renames",
        old_rev,
        new_rev,
        "--",
        "*.py",
    )
    entries: list[tuple[str, str]] = []
    for line in status_output.splitlines():
        if "\t" not in line:
            continue
        status, path = line.split("\t", 1)
        entries.append((status.strip(), path.strip()))
    if max_files is not None:
        entries = entries[:max_files]

    result = EvolutionDiff(old_rev=old_rev, new_rev=new_rev)
    for status, path in entries:
        if status == "A":
            result.added_files.append(path)
            continue
        if status == "D":
            result.removed_files.append(path)
            continue
        try:
            old_source = _run_git(repo_path, "show", f"{old_rev}:{path}")
            new_source = _run_git(repo_path, "show", f"{new_rev}:{path}")
        except CollectorError:
            continue
        module_diff = compare_sources(old_source, new_source, path)
        if not module_diff.is_empty:
            result.modules.append(module_diff)
    return result


def evolution_to_dict(diff: EvolutionDiff) -> dict:
    """将演化对比结果转换为可序列化的字典。"""
    return {
        "old_rev": diff.old_rev,
        "new_rev": diff.new_rev,
        "added_files": diff.added_files,
        "removed_files": diff.removed_files,
        "added_signatures": diff.added_signatures,
        "removed_signatures": diff.removed_signatures,
        "modified_signatures": diff.modified_signatures,
        "modules": [
            {
                "path": module.path,
                "added": module.added,
                "removed": module.removed,
                "modified": [
                    {"name": name, "old": old, "new": new}
                    for name, old, new in module.modified
                ],
            }
            for module in diff.modules
        ],
    }
