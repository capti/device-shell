"""Чистая логика манифеста оркестрации: состояния задач и сборка манифеста.

Без ввода-вывода и внешних вызовов: файлами владеет ``cli``, запуском
проверок — ``gates``. Модуль тестируется изолированно.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from typing import Any

__all__ = [
    "CANCELLED",
    "DISPATCHED",
    "MANIFEST_VERSION",
    "MAX_ATTEMPTS",
    "PENDING",
    "RUNNING",
    "STATES",
    "TRANSITIONS",
    "VERIFIED",
    "TaskEntry",
    "TaskSpec",
    "TransitionError",
    "build_entries",
    "can_dispatch",
    "cancel",
    "detect_layer",
    "dispatch",
    "entry_from_dict",
    "fail",
    "mark_running",
    "parse_tasks",
    "retry",
    "to_dict",
    "verify",
]

MANIFEST_VERSION = 1
# Первая отправка плюс не более двух повторов (требование «Отказ и эскалация»).
MAX_ATTEMPTS = 3

PENDING = "pending"
DISPATCHED = "dispatched"
RUNNING = "running"
VERIFIED = "verified"
FAILED = "failed"
CANCELLED = "cancelled"
STATES = (PENDING, DISPATCHED, RUNNING, VERIFIED, FAILED, CANCELLED)

# Обратные переходы из verified/cancelled запрещены: результат меняется только
# новой задачей, а отмена окончательна.
TRANSITIONS: dict[str, frozenset[str]] = {
    PENDING: frozenset({DISPATCHED, CANCELLED}),
    DISPATCHED: frozenset({RUNNING, VERIFIED, FAILED, CANCELLED}),
    RUNNING: frozenset({VERIFIED, FAILED, CANCELLED}),
    VERIFIED: frozenset(),
    FAILED: frozenset({PENDING, CANCELLED}),
    CANCELLED: frozenset(),
}

_TASK_RE = re.compile(r"^\s*-\s*\[[ xX]\]\s+(?P<id>\d+(?:\.\d+)*)\.?(?:\s+|$)(?P<title>.*)$")

# Слои проверяются в этом порядке: «скилл/скрипт» встречается в задачах
# тулинга чаще, чем «тест» — в задачах бэкенда.
_LAYER_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("tooling", ("skill", "скилл", "scripts/", "скрипт", "тулинг", "оркестр", "манифест")),
    ("frontend", ("frontend", "ui", "страниц", "компонент", "стил", "визуал", "vite", "react")),
    ("spec", ("spec", "спек", "proposal", "design", "tasks.md", "документ", "артефакт")),
    ("backend", ("backend", "api", "миграц", "alembic", "бэкенд", "сервис")),
)


class TransitionError(ValueError):
    """Недопустимый переход состояния, повторная отправка или лимит повторов."""


@dataclass(frozen=True)
class TaskSpec:
    """Задача из tasks.md: идентификатор и заголовок."""

    task_id: str
    title: str


@dataclass(frozen=True)
class TaskEntry:
    """Состояние одной задачи в манифесте оркестрации."""

    task: str
    title: str
    layer: str = "unknown"
    state: str = PENDING
    delegate_task_id: str | None = None
    attempts: int = 0
    issue_closed: bool = False
    last_error: str | None = None
    worktree: str | None = None


def parse_tasks(text: str) -> tuple[TaskSpec, ...]:
    """Разобрать нумерованные пункты-чекбоксы tasks.md.

    Пункты без номера («Workflow follow-up») и заголовки игнорируются.
    Повтор идентификатора — ошибка: гейт сравнивает число задач и число
    sub-issues, дубликат сделал бы такое сравнение обманчивым.
    """
    specs: list[TaskSpec] = []
    seen: set[str] = set()
    for line in text.splitlines():
        match = _TASK_RE.match(line)
        if match is None:
            continue
        task_id = match.group("id")
        if task_id in seen:
            raise TransitionError(f"дубликат задачи в tasks.md: {task_id}")
        seen.add(task_id)
        specs.append(TaskSpec(task_id=task_id, title=match.group("title").strip()))
    if not specs:
        raise TransitionError("в tasks.md нет задач-чекбоксов")
    return tuple(specs)


def detect_layer(title: str) -> str:
    """Определить слой проверок по заголовку задачи.

    Эвристика: при неопределённости возвращается ``unknown``, и оркестратор
    задаёт слой явно через ``--layer``. Молчаливое угадывание слоя опаснее,
    чем явный отказ гейта.
    """
    lowered = title.lower()
    for layer, keywords in _LAYER_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return layer
    return "unknown"


def can_dispatch(entry: TaskEntry) -> bool:
    """Можно ли отправлять задачу: только pending, лимит не исчерпан, issue не закрыт."""
    return (
        entry.state == PENDING
        and not entry.issue_closed
        and entry.attempts < MAX_ATTEMPTS
    )


def _transition(entry: TaskEntry, to: str, **changes: Any) -> TaskEntry:
    if to not in TRANSITIONS[entry.state]:
        raise TransitionError(f"{entry.task}: переход {entry.state} → {to} не разрешён")
    return replace(entry, state=to, **changes)


def dispatch(entry: TaskEntry, delegate_task_id: str, worktree: str | None = None) -> TaskEntry:
    """pending → dispatched: первая или повторная отправка делегату."""
    if not can_dispatch(entry):
        raise TransitionError(
            f"{entry.task}: повторная отправка запрещена "
            f"(state={entry.state}, attempts={entry.attempts}, issue_closed={entry.issue_closed})"
        )
    return replace(
        entry,
        state=DISPATCHED,
        delegate_task_id=delegate_task_id,
        attempts=entry.attempts + 1,
        worktree=worktree if worktree is not None else entry.worktree,
    )


def mark_running(entry: TaskEntry) -> TaskEntry:
    """dispatched → running. Идемпотентно: повторное уведомление не ломает состояние."""
    if entry.state == RUNNING:
        return entry
    return _transition(entry, RUNNING)


def verify(entry: TaskEntry) -> TaskEntry:
    """dispatched/running → verified. Вызывается только по зелёному гейту."""
    return _transition(entry, VERIFIED, last_error=None)


def fail(entry: TaskEntry, error: str) -> TaskEntry:
    """dispatched/running → failed с причиной для суженного повтора."""
    if not error.strip():
        raise TransitionError(f"{entry.task}: для failed нужна причина")
    return _transition(entry, FAILED, last_error=error)


def retry(entry: TaskEntry) -> TaskEntry:
    """failed → pending. Не более MAX_ATTEMPTS отправок суммарно."""
    if entry.state != FAILED:
        raise TransitionError(f"{entry.task}: повтор возможен только из failed, сейчас {entry.state}")
    if entry.attempts >= MAX_ATTEMPTS:
        raise TransitionError(
            f"{entry.task}: лимит отправок исчерпан ({entry.attempts}/{MAX_ATTEMPTS})"
        )
    return replace(entry, state=PENDING, delegate_task_id=None)


def cancel(entry: TaskEntry, reason: str = "") -> TaskEntry:
    """Любое состояние кроме verified/cancelled → cancelled. Идемпотентно."""
    if entry.state == CANCELLED:
        return entry
    return _transition(entry, CANCELLED, last_error=reason or None)


def build_entries(
    tasks: Sequence[TaskSpec],
    existing: Mapping[str, TaskEntry] | None = None,
    issue_closed: Iterable[str] = (),
) -> tuple[dict[str, TaskEntry], list[str]]:
    """Собрать записи манифеста: из tasks.md, сохраняя уже накопленное состояние.

    Правило «issue — источник правды»: закрытый sub-issue не даёт повторной
    отправки (``issue_closed``), а незавершённые состояния сбрасываются в
    pending. Открытый sub-issue снимает флаг, не трогая verified.
    Возвращается также список задач, исчезнувших из tasks.md.
    """
    previous = dict(existing or {})
    closed = set(issue_closed)
    entries: dict[str, TaskEntry] = {}
    for spec in tasks:
        entry = previous.get(spec.task_id)
        if entry is None:
            entries[spec.task_id] = TaskEntry(
                task=spec.task_id,
                title=spec.title,
                layer=detect_layer(spec.title),
                issue_closed=spec.task_id in closed,
            )
            continue
        updates: dict[str, Any] = {"title": spec.title}
        if spec.task_id in closed:
            updates["issue_closed"] = True
            if entry.state in (PENDING, DISPATCHED, RUNNING, FAILED):
                updates.update(state=PENDING, delegate_task_id=None)
        else:
            updates["issue_closed"] = False
        entries[spec.task_id] = replace(entry, **updates)
    dropped = sorted(set(previous) - set(entries))
    return entries, dropped


def to_dict(entry: TaskEntry) -> dict[str, Any]:
    return {field.name: getattr(entry, field.name) for field in fields(entry)}


def entry_from_dict(data: Mapping[str, Any]) -> TaskEntry:
    """Восстановить запись из JSON, игнорируя неизвестные ключи прошлых версий."""
    known = {field.name for field in fields(TaskEntry)}
    return TaskEntry(**{key: value for key, value in data.items() if key in known})
