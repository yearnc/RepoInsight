from __future__ import annotations

import textwrap

from repoinsight.ast_analysis import (
    aggregate_ast,
    analyze_revision,
    analyze_source,
    compare_revisions,
    compare_sources,
    evolution_to_dict,
    extract_signatures,
    top_complex_functions,
)
from repoinsight.models import FileAnalysis, FunctionInfo

SAMPLE_SOURCE = textwrap.dedent(
    '''\
    class Foo:
        def method(self, a: int, b=2, *args, c: str = "x", **kwargs) -> bool:
            if a > 0 and b > 0:
                return True
            for i in range(3):
                print(i)
            return False

    def top(x):
        try:
            return [i for i in x if i > 0]
        except ValueError:
            return []
        finally:
            pass

    def outer():
        def inner():
            if True:
                pass
        inner()
    '''
)

LIBCST_SOURCE = textwrap.dedent(
    '''\
    class A:
        def m(self, a: int, /, b: str = "x", *args: int, c: bool = True, **kwargs: Any) -> None:
            def inner(x):
                return x
            return None

    async def f(pos):
        return pos
    '''
)


def test_analyze_source_structure():
    analysis = analyze_source(SAMPLE_SOURCE, "sample.py")
    assert analysis.path == "sample.py"
    assert analysis.parse_error is None
    assert analysis.lines == len(SAMPLE_SOURCE.splitlines())
    assert analysis.classes == ["Foo"]
    names = {func.qualified_name for func in analysis.functions}
    assert {"Foo.method", "top", "outer", "outer.inner"} <= names

    method = next(f for f in analysis.functions if f.qualified_name == "Foo.method")
    assert method.complexity == 4  # 1 + if + and + for
    assert "a: int" in method.params
    assert "*args" in method.params
    assert "**kwargs" in method.params
    assert method.returns == "bool"

    top_func = next(f for f in analysis.functions if f.qualified_name == "top")
    assert top_func.complexity == 3  # 1 + except + comprehension if
    inner = next(f for f in analysis.functions if f.qualified_name == "outer.inner")
    assert inner.complexity == 2
    assert analysis.max_complexity == 4
    assert analysis.total_complexity == sum(f.complexity for f in analysis.functions)


def test_analyze_source_syntax_error_and_empty():
    broken = analyze_source("def broken(:\n    pass\n", "broken.py")
    assert broken.parse_error is not None
    assert broken.functions == []
    empty = analyze_source("", "empty.py")
    assert empty.parse_error is None
    assert empty.lines == 0
    assert empty.avg_complexity == 0.0


def test_aggregate_and_top_complex_functions():
    analyses = [
        analyze_source(SAMPLE_SOURCE, "sample.py"),
        FileAnalysis(path="bad.py", parse_error="syntax error"),
        FileAnalysis(
            path="other.py",
            lines=5,
            classes=["B"],
            functions=[FunctionInfo("B.x", 1, 9), FunctionInfo("B.y", 2, 2)],
        ),
    ]
    summary = aggregate_ast(analyses, top_n=3)
    assert summary["analyzed_files"] == 2
    assert summary["parse_errors"] == 1
    assert summary["total_functions"] == 6
    assert summary["total_classes"] == 2
    assert len(summary["top_complex_functions"]) == 3
    assert summary["top_complex_functions"][0]["qualified_name"] == "B.x"

    top = top_complex_functions(analyses, top_n=2)
    assert [item["complexity"] for item in top] == [9, 4]


def test_extract_signatures():
    signatures = extract_signatures(LIBCST_SOURCE)
    assert signatures["A.m"] == (
        "m(self, a: int, /, b: str, *args: int, c: bool, **kwargs: Any) -> None"
    )
    assert signatures["A.m.inner"] == "inner(x)"
    assert signatures["f"] == "f(pos)"
    assert extract_signatures("def broken(:") == {}
    assert extract_signatures("") == {}


def test_compare_sources():
    old = "def f(a):\n    return a\n\ndef g():\n    pass\n"
    new = "def f(a, b=1):\n    return a\n\ndef h():\n    pass\n"
    diff = compare_sources(old, new, "mod.py")
    assert diff.path == "mod.py"
    assert diff.added == ["h"]
    assert diff.removed == ["g"]
    assert diff.modified == [("f", "f(a)", "f(a, b)")]
    assert not diff.is_empty

    unchanged = compare_sources(old, old, "mod.py")
    assert unchanged.is_empty


def test_analyze_revision(sample_repo):
    analyses = analyze_revision(sample_repo["path"], rev="HEAD")
    paths = {item.path for item in analyses}
    assert "pkg/core.py" in paths
    assert "tests/test_core.py" in paths
    assert all(item.parse_error is None for item in analyses)

    limited = analyze_revision(sample_repo["path"], max_files=1)
    assert len(limited) == 1


def test_compare_revisions(sample_repo):
    old_rev = sample_repo["commits"][0]
    diff = compare_revisions(sample_repo["path"], old_rev, "HEAD")
    assert diff.old_rev == old_rev
    assert diff.new_rev == "HEAD"
    assert "pkg/util.py" in diff.added_files
    assert "pkg/feature.py" in diff.added_files
    module_paths = {module.path for module in diff.modules}
    assert "pkg/core.py" in module_paths
    core = next(m for m in diff.modules if m.path == "pkg/core.py")
    assert ("Engine.run", "run(self, x)", "run(self, x, y)") in core.modified
    assert diff.modified_signatures >= 1

    limited = compare_revisions(sample_repo["path"], old_rev, "HEAD", max_files=1)
    assert len(limited.added_files) + len(limited.modules) <= 1

    payload = evolution_to_dict(diff)
    assert payload["old_rev"] == old_rev
    assert payload["new_rev"] == "HEAD"
    assert isinstance(payload["modules"], list)
