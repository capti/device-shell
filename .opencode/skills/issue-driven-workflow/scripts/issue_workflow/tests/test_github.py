import sys

import pytest

from issue_workflow import github


@pytest.fixture(autouse=True)
def _identity_which(monkeypatch):
    """В тестах резолюция PATH не участвует; её поведение покрыто ниже."""
    monkeypatch.setattr(github.shutil, "which", lambda name: name)


class Result:
    returncode = 0
    stdout = "ok"
    stderr = ""


def test_run_passes_argument_list_without_shell(monkeypatch):
    captured = {}

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return Result()

    monkeypatch.setattr(github.subprocess, "run", fake_run)

    assert github.run(["git", "status", "--porcelain"]) == "ok"
    assert captured["argv"] == ["git", "status", "--porcelain"]
    assert captured["kwargs"]["input"] is None


def test_run_raises_github_error_on_failure(monkeypatch):
    class Failed(Result):
        returncode = 1
        stderr = "permission denied"

    monkeypatch.setattr(github.subprocess, "run", lambda *a, **k: Failed())

    try:
        github.run(["gh", "issue", "close", "1"])
    except github.GitHubError as exc:
        assert "permission denied" in str(exc)
    else:
        raise AssertionError("ожидался GitHubError")


def test_run_resolves_cmd_shim_through_path(monkeypatch):
    captured = {}

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return Result()

    monkeypatch.setattr(github.shutil, "which", lambda name: "C:/npm/openspec.CMD")
    monkeypatch.setattr(github.subprocess, "run", fake_run)

    assert github.run(["openspec", "validate", "--all"]) == "ok"

    assert captured["argv"][0] == "C:/npm/openspec.CMD"
    assert captured["kwargs"]["encoding"] == "utf-8"
    assert captured["kwargs"]["errors"] == "replace"


def test_run_missing_command_is_github_error(monkeypatch):
    monkeypatch.setattr(github.shutil, "which", lambda name: None)

    try:
        github.run(["openspec", "validate"])
    except github.GitHubError as exc:
        assert "не найдена в PATH" in str(exc)
    else:
        raise AssertionError("ожидался GitHubError")


def test_run_reads_child_output_in_system_encoding():
    argv = [
        sys.executable,
        "-c",
        "import sys; sys.stdout.buffer.write(b'\\xce\\xd2 ok')",
    ]

    out = github.run(argv)

    assert "ok" in out
    assert "\ufffd" in out


def test_graphql_unwraps_data_envelope(monkeypatch):
    payload = '{"data":{"repository":{"issue":{"number":2}}}}'
    monkeypatch.setattr(github, "run", lambda args: payload)
    assert github._graphql("query", {}) == {"repository": {"issue": {"number": 2}}}


def test_graphql_raises_on_errors(monkeypatch):
    payload = '{"errors":[{"message":"Not Found"}]}'
    monkeypatch.setattr(github, "run", lambda args: payload)
    try:
        github._graphql("query", {})
    except github.GitHubError as exc:
        assert "Not Found" in str(exc)
    else:
        raise AssertionError("ожидался GitHubError")


def test_get_issue_tree_follows_pagination(monkeypatch):
    def node(number):
        return {
            "number": number,
            "title": f"Задача {number}",
            "state": "CLOSED",
            "url": f"https://github.com/o/r/issues/{number}",
            "body": "тело",
        }

    first = {
        "repository": {
            "issue": {
                "body": "главный",
                "state": "OPEN",
                "subIssues": {
                    "nodes": [node(2)],
                    "pageInfo": {"hasNextPage": True, "endCursor": "CURSOR"},
                },
            }
        }
    }
    second = {
        "repository": {
            "issue": {
                "body": "главный",
                "state": "OPEN",
                "subIssues": {
                    "nodes": [node(3)],
                    "pageInfo": {"hasNextPage": False, "endCursor": "END"},
                },
            }
        }
    }
    calls = []
    pages = iter((first, second))

    def fake_graphql(query, variables):
        calls.append(variables)
        return next(pages)

    monkeypatch.setattr(github, "_graphql", fake_graphql)

    tree = github.get_issue_tree("o/r", 1)

    assert tree.main_body == "главный"
    assert [item.number for item in tree.subs] == [2, 3]
    assert "after" not in calls[0]
    assert calls[1]["after"] == "CURSOR"
