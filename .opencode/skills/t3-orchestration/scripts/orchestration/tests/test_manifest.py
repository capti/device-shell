"""Тесты чистой логики манифеста: состояния, переходы, сборка."""

import pytest

from orchestration import manifest


def _entry(**kwargs) -> manifest.TaskEntry:
    base = {"task": "1.1", "title": "Пример"}
    base.update(kwargs)
    return manifest.TaskEntry(**base)


# --- разбор tasks.md -------------------------------------------------------


def test_parse_tasks_reads_numbered_checkboxes():
    text = "## 1. Блок\n\n- [ ] 1.1 Первая задача\n- [x] 1.2 Вторая задача\n"
    specs = manifest.parse_tasks(text)
    assert [spec.task_id for spec in specs] == ["1.1", "1.2"]
    assert specs[0].title == "Первая задача"


def test_parse_tasks_skips_unnumbered_follow_up():
    text = "- [ ] 1.1 Задача\n\n- Архивировать change без номера\n"
    specs = manifest.parse_tasks(text)
    assert len(specs) == 1


def test_parse_tasks_rejects_duplicate_ids():
    text = "- [ ] 1.1 Дубль\n- [ ] 1.1 Ещё дубль\n"
    with pytest.raises(manifest.TransitionError, match="дубликат"):
        manifest.parse_tasks(text)


def test_parse_tasks_rejects_empty_tasks():
    with pytest.raises(manifest.TransitionError, match="нет задач"):
        manifest.parse_tasks("# Tasks\n\n## Workflow follow-up\n")


# --- определение слоя ------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "layer"),
    [
        ("Создан .opencode/skills/t3-orchestration/SKILL.md", "tooling"),
        ("Реализован scripts/orchestration/manifest.py с тестами", "tooling"),
        ("Обновить страницу входа во frontend", "frontend"),
        ("Proposal, design, spec delta и tasks заполнены", "spec"),
        ("Добавить API выдачи в backend", "backend"),
        ("Что-то совсем непонятное", "unknown"),
    ],
)
def test_detect_layer(title, layer):
    assert manifest.detect_layer(title) == layer


# --- отправка и идемпотентность -------------------------------------------


def test_dispatch_increments_attempts_and_records_delegate():
    entry = manifest.dispatch(_entry(), "task-42", worktree="wt-1")
    assert entry.state == manifest.DISPATCHED
    assert entry.attempts == 1
    assert entry.delegate_task_id == "task-42"
    assert entry.worktree == "wt-1"


def test_dispatch_is_idempotent_for_sent_tasks():
    sent = manifest.dispatch(_entry(), "task-42")
    with pytest.raises(manifest.TransitionError, match="повторная отправка"):
        manifest.dispatch(sent, "task-43")
    assert sent.attempts == 1


@pytest.mark.parametrize("state", ["dispatched", "running", "verified", "cancelled"])
def test_dispatch_blocked_for_non_pending_states(state):
    entry = _entry(state=state)
    assert not manifest.can_dispatch(entry)
    with pytest.raises(manifest.TransitionError):
        manifest.dispatch(entry, "task-43")


def test_dispatch_blocked_when_issue_closed():
    entry = _entry(issue_closed=True)
    assert not manifest.can_dispatch(entry)


def test_dispatch_blocked_after_retry_budget_spent():
    entry = _entry(state=manifest.PENDING, attempts=manifest.MAX_ATTEMPTS)
    assert not manifest.can_dispatch(entry)
    with pytest.raises(manifest.TransitionError, match="лимит"):
        manifest.retry(_entry(state=manifest.FAILED, attempts=manifest.MAX_ATTEMPTS))


# --- переходы состояний -----------------------------------------------------


def test_mark_running_is_idempotent():
    running = manifest.mark_running(manifest.dispatch(_entry(), "t1"))
    assert manifest.mark_running(running) is running


def test_mark_running_rejected_from_pending():
    with pytest.raises(manifest.TransitionError):
        manifest.mark_running(_entry())


def test_verify_only_from_dispatched_or_running():
    assert manifest.verify(manifest.dispatch(_entry(), "t1")).state == manifest.VERIFIED
    with pytest.raises(manifest.TransitionError):
        manifest.verify(_entry())
    with pytest.raises(manifest.TransitionError):
        manifest.verify(_entry(state=manifest.VERIFIED))


def test_fail_requires_reason_and_keeps_it():
    failed = manifest.fail(manifest.mark_running(manifest.dispatch(_entry(), "t1")), "pytest упал")
    assert failed.state == manifest.FAILED
    assert failed.last_error == "pytest упал"
    with pytest.raises(manifest.TransitionError, match="причина"):
        manifest.fail(manifest.dispatch(_entry(), "t1"), "  ")


def test_retry_returns_to_pending_and_clears_delegate():
    sent = manifest.dispatch(_entry(), "t1")
    retried = manifest.retry(manifest.fail(sent, "ошибка"))
    assert retried.state == manifest.PENDING
    assert retried.delegate_task_id is None
    assert retried.attempts == 1


def test_retry_rejected_outside_failed():
    with pytest.raises(manifest.TransitionError, match="только из failed"):
        manifest.retry(_entry(state=manifest.VERIFIED))


def test_cancel_is_idempotent_and_stores_reason():
    cancelled = manifest.cancel(manifest.dispatch(_entry(), "t1"), "задача неактуальна")
    assert cancelled.state == manifest.CANCELLED
    assert cancelled.last_error == "задача неактуальна"
    assert manifest.cancel(cancelled) is cancelled


def test_cancel_rejected_from_verified():
    with pytest.raises(manifest.TransitionError):
        manifest.cancel(_entry(state=manifest.VERIFIED))


# --- сборка манифеста -------------------------------------------------------


def test_build_entries_creates_pending_with_detected_layer():
    specs = (manifest.TaskSpec("1.1", "Создан SKILL.md"),)
    entries, dropped = manifest.build_entries(specs)
    assert entries["1.1"].state == manifest.PENDING
    assert entries["1.1"].layer == "tooling"
    assert dropped == []


def test_build_entries_preserves_accumulated_state():
    specs = (manifest.TaskSpec("1.1", "Новый заголовок"),)
    existing = {"1.1": manifest.dispatch(_entry(delegate_task_id="t9"), "t9")}
    entries, _ = manifest.build_entries(specs, existing)
    assert entries["1.1"].state == manifest.DISPATCHED
    assert entries["1.1"].attempts == 1
    assert entries["1.1"].title == "Новый заголовок"


def test_build_entries_closed_issue_blocks_resend():
    specs = (manifest.TaskSpec("1.1", "Задача"),)
    entries, _ = manifest.build_entries(specs, issue_closed={"1.1"})
    assert entries["1.1"].issue_closed
    assert not manifest.can_dispatch(entries["1.1"])


def test_build_entries_closed_issue_resets_unfinished_state():
    specs = (manifest.TaskSpec("1.1", "Задача"),)
    existing = {"1.1": manifest.dispatch(_entry(delegate_task_id="t9"), "t9")}
    entries, _ = manifest.build_entries(specs, existing, issue_closed={"1.1"})
    assert entries["1.1"].state == manifest.PENDING
    assert entries["1.1"].delegate_task_id is None


def test_build_entries_reopened_issue_clears_flag():
    specs = (manifest.TaskSpec("1.1", "Задача"),)
    closed = {"1.1": _entry(issue_closed=True)}
    entries, _ = manifest.build_entries(specs, closed)
    assert not entries["1.1"].issue_closed
    assert manifest.can_dispatch(entries["1.1"])


def test_build_entries_reports_tasks_removed_from_tasks_md():
    specs = (manifest.TaskSpec("1.1", "Осталась"),)
    existing = {"1.1": _entry(), "9.9": _entry(task="9.9")}
    entries, dropped = manifest.build_entries(specs, existing)
    assert set(entries) == {"1.1"}
    assert dropped == ["9.9"]


# --- сериализация -----------------------------------------------------------


def test_dict_roundtrip():
    entry = manifest.dispatch(_entry(layer="backend", worktree="wt"), "t1", worktree="wt")
    restored = manifest.entry_from_dict(manifest.to_dict(entry))
    assert restored == entry


def test_entry_from_dict_ignores_unknown_keys():
    restored = manifest.entry_from_dict({"task": "1.1", "title": "x", "future_field": 1})
    assert restored.task == "1.1"
