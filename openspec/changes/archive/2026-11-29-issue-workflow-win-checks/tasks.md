# Tasks

## 1. Артефакты change

- [x] 1.1 Proposal, spec delta и tasks заполнены; проверка — `openspec validate 2026-11-29-issue-workflow-win-checks --strict` проходит без ошибок

## 2. Фикс и тесты

- [x] 2.1 Добавлены тесты в `issue_workflow/tests/test_github.py`: резолюция шим-команды через PATH, `GitHubError` для неизвестной команды, чтение вывода дочернего в cp1251 без исключения; проверка — `uv run --project backend python -m pytest issue_workflow/tests -q` из `.opencode/skills/issue-driven-workflow/scripts` зелёный
- [x] 2.2 `github.py:run` разрешает команду через `shutil.which`, неизвестную команду поднимает `GitHubError`, читает stdout/stderr/stdin как UTF-8 с `errors="replace"`; проверка — тот же pytest зелёный и `uv run --project backend ruff check .` из `scripts` зелёный

## 3. Интеграционная проверка

- [x] 3.1 `issue-workflow finish` (dry-run) на Windows выполняется без `PYTHONUTF8` и печатает `GATE PASSED`; проверка — exit code 0 и в отчёте `GATE PASSED` с зелёными `pytest`, `ruff`, `openspec`, `git-clean`

## Workflow follow-up

- Локальный коммит после выполнения групп; пуш ветки и PR — в рамках
  change `2026-11-28-ci-github-actions` после явного OK пользователя.
- Архивировать change после мержа ветки в `main`.
