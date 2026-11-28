"""Гейт верификации задачи: команды проверок по слоям и их запуск.

Каждая команда выполняется списком аргументов без shell-интерполяции —
текст задач или issue не должен попасть в командную строку. Запуск вынесен
за пределы логики через ``Runner``, чтобы тесты подменяли проверки.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "SKILL_SCRIPTS",
    "Command",
    "GateResult",
    "Runner",
    "UnknownLayerError",
    "commands_for",
    "run_gate",
]

# Каталог scripts скилла: гейт тулинга гоняет тесты этого же скилла.
SKILL_SCRIPTS = Path(__file__).resolve().parent.parent


class UnknownLayerError(ValueError):
    """Слой задачи не распознан: оркестратор должен задать его явно."""


@dataclass(frozen=True)
class Command:
    """Одна проверка гейта: имя для отчёта, argv и рабочий каталог."""

    name: str
    argv: tuple[str, ...]
    cwd: Path


@dataclass(frozen=True)
class GateResult:
    ok: bool
    layer: str
    failed: str | None
    output: str


# Возвращает (код возврата, объединённый вывод). Инъекция для тестов.
Runner = Callable[[Sequence[str], Path], tuple[int, str]]


def commands_for(layer: str, root: Path) -> tuple[Command, ...]:
    """Проверки слоя относительно корня репозитория.

    Слой ``unknown`` не угадывается молча: гейт обязан отказать, иначе
    «verified» означало бы «неизвестно, что проверяли».
    """
    backend = root / "backend"
    openspec = Command("openspec", ("openspec", "validate", "--all", "--strict"), root)
    if layer == "backend":
        return (
            Command("pytest", ("uv", "run", "pytest"), backend),
            Command("ruff", ("uv", "run", "ruff", "check", "."), backend),
        )
    if layer == "frontend":
        return (Command("build", ("npm", "run", "build"), root / "frontend"),)
    if layer == "spec":
        return (openspec,)
    if layer == "tooling":
        # Тесты и линт скилла идут через окружение backend (там pytest и ruff),
        # каталог запуска — scripts скилла, чтобы conftest поднял пакет.
        return (
            Command(
                "pytest",
                (
                    "uv",
                    "run",
                    "--project",
                    str(backend),
                    "python",
                    "-m",
                    "pytest",
                    "-q",
                    "orchestration/tests",
                ),
                SKILL_SCRIPTS,
            ),
            Command(
                "ruff",
                ("uv", "run", "--project", str(backend), "ruff", "check", "."),
                SKILL_SCRIPTS,
            ),
            openspec,
        )
    raise UnknownLayerError(f"неизвестный слой: {layer!r}, укажи --layer явно")


def _run(argv: Sequence[str], cwd: Path) -> tuple[int, str]:
    """Выполнить команду без shell: разрешить exe через PATH, иначе отказ 127.

    На Windows CreateProcess ищет только ``.exe``, поэтому ``openspec`` из
    npm (``openspec.CMD``) нужно разрешить явно через ``shutil.which``.
    Отсутствие команды — провал гейта с понятной причиной, а не traceback.
    """
    resolved = list(argv)
    found = shutil.which(resolved[0])
    if found is None:
        return 127, f"команда не найдена в PATH: {resolved[0]}"
    resolved[0] = found
    proc = subprocess.run(
        resolved,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return proc.returncode, f"{proc.stdout or ''}{proc.stderr or ''}"


def run_gate(layer: str, root: Path, runner: Runner | None = None) -> GateResult:
    """Прогнать проверки слоя по порядку; первая упавшая — причина отказа."""
    commands = commands_for(layer, root)
    execute = runner if runner is not None else _run
    transcript: list[str] = []
    for command in commands:
        code, output = execute(command.argv, command.cwd)
        transcript.append(f"$ {' '.join(command.argv)}\n{output}")
        if code != 0:
            return GateResult(
                ok=False,
                layer=layer,
                failed=command.name,
                output="\n".join(transcript),
            )
    return GateResult(ok=True, layer=layer, failed=None, output="\n".join(transcript))
