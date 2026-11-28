"""CLI оркестрации: init, status, verify, mark.

Файлы манифеста живут в ``.tmp/orch/`` (вне git), как и манифесты
issue-workflow в ``.tmp/issues/``. Вся логика состояний — в ``manifest``,
весь запуск проверок — в ``gates``; здесь только ввод-вывод и argparse.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from . import gates, manifest

_ERROR_TAIL = 600


def _find_repo_root() -> Path:
    """Найти корень репозитория независимо от расположения скилла."""
    for parent in Path(__file__).resolve().parents:
        if (parent / ".git").exists():
            return parent
    raise SystemExit("корень git-репозитория не найден")


ROOT = _find_repo_root()
MANIFESTS = ROOT / ".tmp" / "orch"
ISSUE_MANIFESTS = ROOT / ".tmp" / "issues"
CHANGES = ROOT / "openspec" / "changes"


def _manifest_path(change_id: str) -> Path:
    return MANIFESTS / f"{change_id}.json"


def _load(change_id: str) -> dict[str, Any]:
    path = _manifest_path(change_id)
    if not path.exists():
        raise SystemExit(f"Манифест не найден: {path}. Сначала выполните init.")
    return json.loads(path.read_text(encoding="utf-8"))


def _save(change_id: str, data: dict[str, Any]) -> None:
    path = _manifest_path(change_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _entries(data: dict[str, Any]) -> dict[str, manifest.TaskEntry]:
    raw = data.get("tasks")
    if not isinstance(raw, dict):
        raise SystemExit("манифест повреждён: нет раздела tasks")
    return {task_id: manifest.entry_from_dict(value) for task_id, value in raw.items()}


def _write_entries(data: dict[str, Any], entries: dict[str, manifest.TaskEntry]) -> None:
    data["tasks"] = {task_id: manifest.to_dict(entry) for task_id, entry in entries.items()}


def _read_tasks(change_id: str) -> tuple[manifest.TaskSpec, ...]:
    folder = CHANGES / change_id
    if not folder.is_dir():
        raise SystemExit(f"Change не найден: {folder}")
    tasks_file = folder / "tasks.md"
    if not tasks_file.exists():
        raise SystemExit(f"tasks.md не найден: {tasks_file}")
    return manifest.parse_tasks(tasks_file.read_text(encoding="utf-8"))


def _fetch_issue_tree(repo: str, main_number: int) -> set[str]:
    """Закрытые sub-issue из GitHub: номера задач берутся из маркеров тел."""
    from issue_workflow import core as issue_core
    from issue_workflow import github as issue_github

    tree = issue_github.get_issue_tree(repo, main_number)
    closed: set[str] = set()
    for sub in tree.subs:
        if sub.state != "CLOSED":
            continue
        try:
            task_id = issue_core.parse_markers(sub.body).task_id
        except issue_core.MarkerError:
            continue
        if task_id:
            closed.add(task_id)
    return closed


def _issue_context(change_id: str) -> tuple[set[str], str | None]:
    """Закрытые sub-issue и ветка из трекинга issue-workflow.

    Трекинга может не быть, а GitHub — быть недоступным: тогда работа
    продолжается офлайн, без пометок о закрытии. Закрытый sub-issue —
    единственный способ узнать, что задача уже выполнена вне оркестратора.
    """
    path = ISSUE_MANIFESTS / f"{change_id}.json"
    if not path.exists():
        return set(), None
    data = json.loads(path.read_text(encoding="utf-8"))
    branch = data.get("branch") or None
    repo = data.get("repo")
    main_number = (data.get("main_issue") or {}).get("number")
    if not repo or not main_number:
        return set(), branch
    try:
        return _fetch_issue_tree(repo, main_number), branch
    except Exception as exc:  # noqa: BLE001 - офлайн-режим важнее диагностики
        print(
            f"Предупреждение: sub-issue не прочитаны ({exc}); продолжаю без них",
            file=sys.stderr,
        )
        return set(), branch


def _reflect_to_issue(change_id: str, task_id: str) -> None:
    """Отметить критерии sub-issue после verified (шаг 7 протокола).

    Отсутствие трекинга — не ошибка; сбой отметки печатается как
    предупреждение: состояние verified уже сохранено, повтор возможен
    вручную через issue_workflow check.
    """
    if not (ISSUE_MANIFESTS / f"{change_id}.json").exists():
        return
    try:
        from issue_workflow import cli as issue_cli

        code = issue_cli.cmd_check(
            argparse.Namespace(change_id=change_id, task=task_id, main=False)
        )
        if code:
            print(
                f"Предупреждение: критерии sub-issue не отмечены (код {code})",
                file=sys.stderr,
            )
    except (SystemExit, Exception) as exc:  # noqa: BLE001 - tracking не валит гейт
        print(f"Предупреждение: критерии sub-issue не отмечены: {exc}", file=sys.stderr)


def _require_task(entries: dict[str, manifest.TaskEntry], task_id: str) -> manifest.TaskEntry:
    entry = entries.get(task_id)
    if entry is None:
        known = ", ".join(sorted(entries)) or "нет"
        raise SystemExit(f"Задача {task_id} отсутствует в манифесте. Есть: {known}")
    return entry


def _resolve_layer(entry: manifest.TaskEntry, explicit: str | None) -> str:
    layer = explicit or entry.layer
    if layer == "unknown":
        raise SystemExit(
            f"Слой задачи {entry.task} не распознан по заголовку — укажи --layer "
            "(backend | frontend | spec | tooling)"
        )
    return layer


def cmd_init(args: argparse.Namespace) -> int:
    specs = _read_tasks(args.change_id)
    path = _manifest_path(args.change_id)
    existing: dict[str, manifest.TaskEntry] | None = None
    previous: dict[str, Any] | None = None
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        existing = _entries(previous)
    issue_closed, issue_branch = _issue_context(args.change_id)
    entries, dropped = manifest.build_entries(specs, existing, issue_closed=issue_closed)
    data: dict[str, Any] = {
        "version": manifest.MANIFEST_VERSION,
        "change_id": args.change_id,
        "branch": issue_branch
        or (previous or {}).get("branch")
        or f"change/{args.change_id}",
        "tasks": {},
    }
    _write_entries(data, entries)
    _save(args.change_id, data)

    counts: dict[str, int] = {}
    for entry in entries.values():
        counts[entry.state] = counts.get(entry.state, 0) + 1
    summary = ", ".join(f"{state}={count}" for state, count in sorted(counts.items()))
    print(f"Манифест: {path}")
    print(f"Задач: {len(entries)} ({summary})")
    if issue_closed:
        print(f"Закрыто в issue (без повторной отправки): {', '.join(sorted(issue_closed))}")
    if dropped:
        print(f"Убраны, исчезнувшие из tasks.md: {', '.join(dropped)}")
    ready = sum(1 for entry in entries.values() if manifest.can_dispatch(entry))
    print(f"Готовы к отправке: {ready}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    data = _load(args.change_id)
    entries = _entries(data)
    if args.json:
        payload = {
            "change_id": data.get("change_id"),
            "branch": data.get("branch"),
            "tasks": {
                task_id: {
                    **manifest.to_dict(entry),
                    "can_dispatch": manifest.can_dispatch(entry),
                }
                for task_id, entry in sorted(entries.items())
            },
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(f"Change: {data.get('change_id')}  Ветка: {data.get('branch')}")
    header = f"{'ЗАДАЧА':<8}{'СОСТОЯНИЕ':<12}{'ПОПЫТКИ':<9}{'СЛОЙ':<10}{'ДЕЛЕГАТ':<24}ЗАГОЛОВОК"
    print(header)
    print("-" * len(header))
    for task_id, entry in sorted(entries.items()):
        delegate = entry.delegate_task_id or "-"
        title = entry.title if len(entry.title) <= 46 else entry.title[:43] + "..."
        print(
            f"{task_id:<8}{entry.state:<12}{entry.attempts:<9}{entry.layer:<10}"
            f"{delegate:<24}{title}"
        )
    failed = [e for e in entries.values() if e.state == manifest.FAILED]
    for entry in failed:
        print(f"  причина {entry.task}: {entry.last_error}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    data = _load(args.change_id)
    entries = _entries(data)
    entry = _require_task(entries, args.task)
    if entry.state not in (manifest.DISPATCHED, manifest.RUNNING):
        raise SystemExit(
            f"verify только из dispatched/running, задача {entry.task} в состоянии {entry.state}"
        )
    layer = _resolve_layer(entry, args.layer)
    result = gates.run_gate(layer, ROOT)
    if result.ok:
        entries[args.task] = manifest.verify(entry)
        _write_entries(data, entries)
        _save(args.change_id, data)
        checks = ", ".join(command.name for command in gates.commands_for(layer, ROOT))
        print(f"VERIFIED {args.task} (слой {layer}: {checks})")
        _reflect_to_issue(args.change_id, args.task)
        return 0
    error = f"{layer}/{result.failed}: {result.output[-_ERROR_TAIL:]}"
    entries[args.task] = manifest.fail(entry, error)
    _write_entries(data, entries)
    _save(args.change_id, data)
    print(f"ГЕЙТ ПРОВАЛЕН {args.task}: упала проверка '{result.failed}' (слой {layer})", file=sys.stderr)
    print(result.output, file=sys.stderr)
    return 1


def cmd_mark(args: argparse.Namespace) -> int:
    data = _load(args.change_id)
    entries = _entries(data)
    entry = _require_task(entries, args.task)
    state = args.state
    try:
        if state == manifest.VERIFIED:
            raise SystemExit("verified ставит только verify — после зелёного гейта")
        if state == manifest.DISPATCHED:
            if not args.delegate_id:
                raise SystemExit("для dispatched нужен --delegate-id")
            updated = manifest.dispatch(entry, args.delegate_id, worktree=args.worktree)
        elif state == manifest.RUNNING:
            updated = manifest.mark_running(entry)
        elif state == manifest.FAILED:
            if not args.error:
                raise SystemExit("для failed нужен --error")
            updated = manifest.fail(entry, args.error)
        elif state == manifest.CANCELLED:
            updated = manifest.cancel(entry, reason=args.reason or "")
        elif state == manifest.PENDING:
            updated = manifest.retry(entry)
        else:
            raise SystemExit(f"неизвестное состояние: {state}")
    except manifest.TransitionError as exc:
        # Недопустимый переход (в том числе запрет отправки закрытой в issue
        # задачи) — сообщение для оркестратора, а не traceback.
        raise SystemExit(str(exc)) from None
    entries[args.task] = updated
    _write_entries(data, entries)
    _save(args.change_id, data)
    print(
        f"{args.task}: {state} (attempts={updated.attempts}"
        + (f", delegate={updated.delegate_task_id}" if updated.delegate_task_id else "")
        + ")"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orchestration",
        description="Оркестрация задач OpenSpec change по дочерним агентам T3 Code",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="собрать манифест из tasks.md")
    init.add_argument("--change-id", required=True)
    init.set_defaults(func=cmd_init)

    status = sub.add_parser("status", help="таблица состояний задач")
    status.add_argument("--change-id", required=True)
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=cmd_status)

    verify = sub.add_parser("verify", help="гейт слоя: dispatched/running -> verified/failed")
    verify.add_argument("--change-id", required=True)
    verify.add_argument("--task", required=True)
    verify.add_argument("--layer", choices=("backend", "frontend", "spec", "tooling"))
    verify.set_defaults(func=cmd_verify)

    mark = sub.add_parser("mark", help="перевести задачу в состояние по протоколу")
    mark.add_argument("--change-id", required=True)
    mark.add_argument("--task", required=True)
    mark.add_argument("--state", required=True, choices=manifest.STATES)
    mark.add_argument("--delegate-id")
    mark.add_argument("--worktree")
    mark.add_argument("--error")
    mark.add_argument("--reason")
    mark.set_defaults(func=cmd_mark)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
