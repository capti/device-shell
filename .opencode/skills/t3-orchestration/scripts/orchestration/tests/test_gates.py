"""Тесты гейта: состав проверок по слоям и запуск с подменённым runner."""

from pathlib import Path

import pytest

from orchestration import gates


def _fake_runner(results: dict[str, int]):
    """Runner, возвращающий заранее заданный код по имени первой команды."""
    calls: list[tuple[tuple[str, ...], Path]] = []

    def run(argv, cwd):
        calls.append((tuple(argv), cwd))
        # uv run <проверка> → ключ по имени проверки, иначе по первой команде.
        if len(argv) >= 3 and argv[0] == "uv" and argv[1] == "run":
            key = argv[2]
        else:
            key = argv[0] if argv else ""
        return results.get(key, 0), f"выполнено {key}"

    run.calls = calls  # type: ignore[attr-defined]
    return run


def test_commands_for_known_layers():
    root = Path("/repo")
    assert [c.name for c in gates.commands_for("backend", root)] == ["pytest", "ruff"]
    assert [c.name for c in gates.commands_for("frontend", root)] == ["build"]
    assert [c.name for c in gates.commands_for("spec", root)] == ["openspec"]
    assert [c.name for c in gates.commands_for("tooling", root)] == [
        "pytest",
        "ruff",
        "openspec",
    ]


def test_commands_for_unknown_layer_refuses_to_guess():
    with pytest.raises(gates.UnknownLayerError, match="укажи --layer"):
        gates.commands_for("unknown", Path("/repo"))


def test_tooling_pytest_runs_this_skills_tests():
    commands = gates.commands_for("tooling", Path("/repo"))
    pytest_cmd = commands[0]
    assert "orchestration/tests" in pytest_cmd.argv
    assert pytest_cmd.cwd == gates.SKILL_SCRIPTS


def test_run_gate_passes_when_all_commands_succeed():
    runner = _fake_runner({})
    result = gates.run_gate("backend", Path("/repo"), runner=runner)
    assert result.ok
    assert result.failed is None
    assert len(runner.calls) == 2


def test_run_gate_stops_at_first_failure():
    runner = _fake_runner({"ruff": 1})
    result = gates.run_gate("backend", Path("/repo"), runner=runner)
    assert not result.ok
    assert result.failed == "ruff"
    # pytest успел отработать до ruff, дальше — стоп.
    assert len(runner.calls) == 2


def test_run_gate_receives_argv_as_list_and_path_cwd():
    seen = {}

    def run(argv, cwd):
        seen["argv"] = argv
        seen["cwd"] = cwd
        return 0, ""

    gates.run_gate("spec", Path("/repo"), runner=run)
    assert isinstance(seen["argv"], (tuple, list))
    assert not isinstance(seen["argv"], str)
    assert isinstance(seen["cwd"], Path)


def test_default_runner_resolves_command_and_skips_shell(monkeypatch):
    captured = {}

    class FakeProc:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def fake_run(argv, **kwargs):
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return FakeProc()

    monkeypatch.setattr(gates.shutil, "which", lambda name: r"C:\tools\uv.exe")
    monkeypatch.setattr(gates.subprocess, "run", fake_run)
    code, output = gates._run(("uv", "run", "pytest"), Path("/repo/backend"))
    assert code == 0
    assert output == "ok"
    assert captured["argv"][0] == r"C:\tools\uv.exe"
    assert isinstance(captured["argv"], list)
    assert captured["kwargs"]["cwd"] == str(Path("/repo/backend"))
    assert "shell" not in captured["kwargs"]


def test_default_runner_reports_missing_command_without_traceback(monkeypatch):
    monkeypatch.setattr(gates.shutil, "which", lambda name: None)
    code, output = gates._run(("нет-такой-команды",), Path("/repo"))
    assert code == 127
    assert "не найдена в PATH" in output
    assert "нет-такой-команды" in output
