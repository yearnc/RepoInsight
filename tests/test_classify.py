from __future__ import annotations

import pytest

from repoinsight.classify import apply_classification, classify_commit
from tests.conftest import make_commit


@pytest.mark.parametrize(
    "message, expected_type, expected_scope",
    [
        ("feat(parser): add new syntax", "feat", "parser"),
        ("fix: crash on empty input", "fix", ""),
        ("feature(api): expose endpoint", "feat", "api"),
        ("bugfix: correct typo", "fix", ""),
        ("docs: update readme", "docs", ""),
        ("test: add unit tests", "test", ""),
        ("test(core)!: breaking change", "test", "core"),
        ("refactor: simplify logic", "refactor", ""),
        ("perf: speed up parser", "perf", ""),
        ("ci: update workflow", "ci", ""),
        ("build: adjust wheel config", "build", ""),
        ("revert: revert previous change", "revert", ""),
        ("deps: bump requests", "deps", ""),
        ("Merge pull request #12", "merge", ""),
        ("Revert \"fix: something\"", "revert", ""),
        ("Fix crash in parser", "fix", ""),
        ("resolve issue with timeout", "fix", ""),
        ("Add support for new node", "feat", ""),
        ("Implement parser caching", "feat", ""),
        ("Add tests for the parser", "test", ""),
        ("Update documentation", "docs", ""),
        ("Clean up unused code", "refactor", ""),
        ("Optimize network layer", "perf", ""),
        ("Bump dependencies", "deps", ""),
        ("Update github actions workflow", "ci", ""),
        ("Format code with black", "style", ""),
        ("Build package for release", "build", ""),
        ("chore: tidy repository", "chore", ""),
        ("Random unrelated commit", "other", ""),
        ("custom(unmatched): weird message here", "other", ""),
        ("", "other", ""),
        ("   \n  ", "other", ""),
    ],
)
def test_classify_commit(message, expected_type, expected_scope):
    assert classify_commit(message) == (expected_type, expected_scope)


def test_apply_classification():
    commits = [
        make_commit(sha="1", message="feat(cli): add option"),
        make_commit(sha="2", message="Fix bug"),
    ]
    result = apply_classification(commits)
    assert result is commits
    assert commits[0].change_type == "feat"
    assert commits[0].scope == "cli"
    assert commits[1].change_type == "fix"
