"""Тесты CLI: init, status, verify, mark на временной рабочей копии."""

import json
import sys
import types

import pytest

from orchestration import cli, gates, manifest

TASKS = """# Tasks

## 1. Первый блок

- [ ] 1.1 Создан SKILL.md с протоколом диспетчеризации
- [ ] 1.2 Обновить страницу входа во frontend

## Workflow follow-up

- Архивировать change после выполнения остальных групп.
"""


@pytest.fixture()
def workspace(tmp_path, monkeypatch):
    """Временный корень: change c tasks.md и каталог манифестов."""
    change_id = "2026-01-01-test-change"
    tasks_file = tmp_path / "changes" / change_id / "tasks.md"
    tasks_file.parent.mkdir(parents=True)
    tasks_file.write_text(TASKS, encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "CHANGES", tmp_path / "changes")
    monkeypatch.setattr(cli, "MANIFESTS", tmp_path / "orch")
    monkeypatch.setattr(cli, "ISSUE_MANIFESTS", tmp_path / "issues")
    return change_id


@pytest.fixture()
def ok_gate(monkeypatch):
    def fake_gate(layer, root):
        return gates.GateResult(ok=True, layer=layer, failed=None, output="всё зелёное")

    monkeypatch.setattr(gates, "run_gate", fake_gate)


@pytest.fixture()
def failing_gate(monkeypatch):
    def fake_gate(layer, root):
        return gates.GateResult(ok=False, layer=layer, failed="pytest", output="1 failed")

    monkeypatch.setattr(gates, "run_gate", fake_gate)


def _load(change_id):
    return json.loads(
        (cli.MANIFESTS / f"{change_id}.json").read_text(encoding="utf-8")
    )


def _state(change_id, task_id):
    return _load(change_id)["tasks"][task_id]["state"]


# --- init -------------------------------------------------------------------


def test_init_builds_manifest_from_tasks(workspace, capsys):
    change_id = workspace
    assert cli.main(["init", "--change-id", change_id]) == 0
    data = _load(change_id)
    assert set(data["tasks"]) == {"1.1", "1.2"}
    assert data["tasks"]["1.1"]["layer"] == "tooling"
    assert data["tasks"]["1.2"]["layer"] == "frontend"
    assert data["branch"] == f"change/{change_id}"
    out = capsys.readouterr().out
    assert "Задач: 2" in out
    assert "Готовы к отправке: 2" in out


def test_init_is_idempotent_and_keeps_state(workspace):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    cli.main(["init", "--change-id", change_id])
    tasks = _load(change_id)["tasks"]
    assert tasks["1.1"]["state"] == "dispatched"
    assert tasks["1.1"]["attempts"] == 1
    assert tasks["1.2"]["state"] == "pending"


def test_init_missing_change_exits(workspace):
    with pytest.raises(SystemExit, match="Change не найден"):
        cli.main(["init", "--change-id", "1999-01-01-nope"])


# --- status ------------------------------------------------------------------


def test_status_json_reports_states_and_dispatch_flag(workspace, capsys):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    capsys.readouterr()  # выбросить вывод init/mark, в буфере должен остаться только json
    assert cli.main(["status", "--change-id", change_id, "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["tasks"]["1.1"]["state"] == "dispatched"
    assert payload["tasks"]["1.1"]["can_dispatch"] is False
    assert payload["tasks"]["1.2"]["can_dispatch"] is True


def test_status_json_payload(workspace, capsys):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    capsys.readouterr()  # выбросить вывод init
    cli.main(["status", "--change-id", change_id, "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["change_id"] == change_id
    assert payload["tasks"]["1.1"]["state"] == "pending"
    assert payload["tasks"]["1.1"]["can_dispatch"] is True


def test_status_missing_manifest_exits(workspace):
    with pytest.raises(SystemExit, match="Манифест не найден"):
        cli.main(["status", "--change-id", workspace])


def test_status_table_prints_delegate(workspace, capsys):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    cli.main(["status", "--change-id", change_id])
    out = capsys.readouterr().out
    assert "task-7" in out
    assert "dispatched" in out


# --- verify ------------------------------------------------------------------


def test_verify_marks_verified_on_green_gate(workspace, ok_gate):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    assert cli.main(["verify", "--change-id", change_id, "--task", "1.1"]) == 0
    assert _state(change_id, "1.1") == "verified"


def test_verify_failure_marks_failed_with_command(workspace, failing_gate, capsys):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    assert cli.main(["verify", "--change-id", change_id, "--task", "1.1"]) == 1
    data = _load(change_id)
    assert data["tasks"]["1.1"]["state"] == "failed"
    assert "pytest" in data["tasks"]["1.1"]["last_error"]


def test_verify_rejected_outside_dispatched(workspace, ok_gate):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    with pytest.raises(SystemExit, match="только из dispatched/running"):
        cli.main(["verify", "--change-id", change_id, "--task", "1.1"])


def test_verify_unknown_layer_requires_explicit_flag(workspace, ok_gate, monkeypatch):
    change_id = workspace
    monkeypatch.setattr(cli, "_read_tasks", lambda _cid: (manifest.TaskSpec("1.1", "Загадка"),))
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    with pytest.raises(SystemExit, match="--layer"):
        cli.main(["verify", "--change-id", change_id, "--task", "1.1"])
    # Явный слой снимает отказ.
    assert cli.main(
        ["verify", "--change-id", change_id, "--task", "1.1", "--layer", "tooling"]
    ) == 0


# --- mark ---------------------------------------------------------------------


def test_mark_dispatch_requires_delegate_id(workspace):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    with pytest.raises(SystemExit, match="delegate-id"):
        cli.main(["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched"])


def test_mark_full_protocol_chain(workspace):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7", "--worktree", "wt-1"]
    )
    cli.main(["mark", "--change-id", change_id, "--task", "1.1", "--state", "running"])
    assert _state(change_id, "1.1") == "running"
    cli.main(["mark", "--change-id", change_id, "--task", "1.1", "--state", "failed",
              "--error", "сборка упала"])
    assert _state(change_id, "1.1") == "failed"
    cli.main(["mark", "--change-id", change_id, "--task", "1.1", "--state", "pending"])
    assert _state(change_id, "1.1") == "pending"
    assert _load(change_id)["tasks"]["1.1"]["attempts"] == 1
    cli.main(["mark", "--change-id", change_id, "--task", "1.1", "--state", "cancelled",
              "--reason", "неактуальна"])
    assert _state(change_id, "1.1") == "cancelled"


def test_mark_verified_is_routed_to_verify(workspace):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    with pytest.raises(SystemExit, match="verify"):
        cli.main(["mark", "--change-id", change_id, "--task", "1.1", "--state", "verified"])


def test_mark_unknown_task_exits(workspace):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    with pytest.raises(SystemExit, match="отсутствует"):
        cli.main(
            ["mark", "--change-id", change_id, "--task", "9.9", "--state", "cancelled"]
        )


def test_mark_failed_requires_error(workspace):
    change_id = workspace
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    with pytest.raises(SystemExit, match="error"):
        cli.main(["mark", "--change-id", change_id, "--task", "1.1", "--state", "failed"])


# --- интеграция с issue-workflow --------------------------------------------


@pytest.fixture()
def issue_tracking(workspace, monkeypatch):
    """Манифест issue-workflow в tmp: репозиторий, ветка, главный issue."""
    change_id = workspace
    cli.ISSUE_MANIFESTS.mkdir(parents=True, exist_ok=True)
    (cli.ISSUE_MANIFESTS / f"{change_id}.json").write_text(
        json.dumps(
            {
                "repo": "owner/repo",
                "branch": "change/from-issue",
                "main_issue": {"number": 7},
            }
        ),
        encoding="utf-8",
    )
    return change_id


def test_init_marks_closed_sub_issue_and_blocks_dispatch(workspace, issue_tracking,
                                                          monkeypatch):
    change_id = issue_tracking
    monkeypatch.setattr(cli, "_fetch_issue_tree", lambda repo, number: {"1.1"})
    cli.main(["init", "--change-id", change_id])
    data = _load(change_id)
    tasks = data["tasks"]
    assert tasks["1.1"]["issue_closed"] is True
    assert tasks["1.1"]["state"] == "pending"
    assert data["branch"] == "change/from-issue"
    # Повторная отправка закрытой в issue задачи запрещена.
    with pytest.raises(SystemExit, match="issue"):
        cli.main(
            ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
             "--delegate-id", "task-7"]
        )


def test_init_resets_dispatched_state_when_issue_closed(workspace, issue_tracking,
                                                        monkeypatch):
    change_id = issue_tracking
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    monkeypatch.setattr(cli, "_fetch_issue_tree", lambda repo, number: {"1.1"})
    cli.main(["init", "--change-id", change_id])
    tasks = _load(change_id)["tasks"]
    assert tasks["1.1"]["state"] == "pending"
    assert tasks["1.1"]["delegate_task_id"] is None
    assert tasks["1.2"]["state"] == "pending"


def test_init_offline_when_github_unreachable(workspace, issue_tracking, monkeypatch,
                                              capsys):
    change_id = issue_tracking

    def boom(repo, number):
        raise RuntimeError("gh недоступен")

    monkeypatch.setattr(cli, "_fetch_issue_tree", boom)
    assert cli.main(["init", "--change-id", change_id]) == 0
    err = capsys.readouterr().err
    assert "продолжаю без них" in err
    assert _load(change_id)["tasks"]["1.1"]["issue_closed"] is False


def test_init_without_issue_tracking_is_silent(workspace, monkeypatch, capsys):
    change_id = workspace

    def boom(repo, number):
        raise AssertionError("GitHub не должен вызываться без манифеста issue")

    monkeypatch.setattr(cli, "_fetch_issue_tree", boom)
    assert cli.main(["init", "--change-id", change_id]) == 0
    assert capsys.readouterr().err == ""


def test_verify_reflects_to_sub_issue(workspace, ok_gate, issue_tracking, monkeypatch):
    change_id = issue_tracking
    called = {}
    fake_cli = types.SimpleNamespace(
        cmd_check=lambda ns: called.update(change_id=ns.change_id, task=ns.task) or 0
    )
    fake_pkg = types.ModuleType("issue_workflow")
    fake_pkg.cli = fake_cli
    monkeypatch.setitem(sys.modules, "issue_workflow", fake_pkg)
    monkeypatch.setitem(sys.modules, "issue_workflow.cli", fake_cli)
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    assert cli.main(["verify", "--change-id", change_id, "--task", "1.1"]) == 0
    assert called == {"change_id": change_id, "task": "1.1"}


def test_verify_without_tracking_skips_issue_reflect(workspace, ok_gate, monkeypatch):
    change_id = workspace

    def boom(*args, **kwargs):
        raise AssertionError("issue_workflow не должен вызываться без трекинга")

    fake_cli = types.SimpleNamespace(cmd_check=boom)
    fake_pkg = types.ModuleType("issue_workflow")
    fake_pkg.cli = fake_cli
    monkeypatch.setitem(sys.modules, "issue_workflow", fake_pkg)
    monkeypatch.setitem(sys.modules, "issue_workflow.cli", fake_cli)
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    # Нет манифеста issue-workflow → check не вызывается, гейт зелёный.
    assert cli.main(["verify", "--change-id", change_id, "--task", "1.1"]) == 0
    assert _state(change_id, "1.1") == "verified"


def test_verify_keeps_verified_when_issue_check_fails(workspace, ok_gate,
                                                      issue_tracking, monkeypatch,
                                                      capsys):
    change_id = issue_tracking
    fake_cli = types.SimpleNamespace(cmd_check=lambda ns: 1)
    fake_pkg = types.ModuleType("issue_workflow")
    fake_pkg.cli = fake_cli
    monkeypatch.setitem(sys.modules, "issue_workflow", fake_pkg)
    monkeypatch.setitem(sys.modules, "issue_workflow.cli", fake_cli)
    cli.main(["init", "--change-id", change_id])
    cli.main(
        ["mark", "--change-id", change_id, "--task", "1.1", "--state", "dispatched",
         "--delegate-id", "task-7"]
    )
    assert cli.main(["verify", "--change-id", change_id, "--task", "1.1"]) == 0
    assert _state(change_id, "1.1") == "verified"
    assert "не отмечены" in capsys.readouterr().err
