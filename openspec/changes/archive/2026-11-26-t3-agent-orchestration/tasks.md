# Tasks

## 1. Артефакты change

- [x] 1.1 Proposal, design, spec delta и tasks заполнены; `openspec validate --all --strict` проходит для этого change

## 2. Скилл оркестратора

- [x] 2.1 Создан `.opencode/skills/t3-orchestration/SKILL.md` с протоколом диспетчеризации: роли, порядок шагов (capabilities → манифест → брифы → делегаты → гейт → эскалация) и запреты (нет пуша, один писатель на файл)
- [x] 2.2 Создан шаблон самодостаточного брифа `.opencode/skills/t3-orchestration/templates/brief.md`: scope, файлы, критерии приёмки, команды проверки, инварианты, запрет публикации
- [x] 2.3 Создан `.opencode/skills/t3-orchestration/docs/protocol.md` с обоснованием решений design.md и таблицей отказов (по образцу issue-driven-workflow)

## 3. Инструменты манифеста и гейта

- [x] 3.1 Реализован `scripts/orchestration/manifest.py`: загрузка/сохранение `.tmp/orch/<change-id>.json`, переходы состояний и идемпотентность повторной диспетчеризации; тесты покрывают перезапуск и отсутствие манифеста
- [x] 3.2 Реализован `scripts/orchestration/gates.py`: проверка слоя задачи (backend: pytest+ruff, frontend: npm build, spec: openspec validate) с возвратом имени упавшей команды; тесты подменяют запуск проверок
- [x] 3.3 Реализован `scripts/orchestration/cli.py` с командами `init`, `status`, `verify` и `mark` (запись состояний протокола); тесты CLI проходят

## 4. Интеграция с issue-driven-workflow

- [x] 4.1 Реализован импорт закрытых sub-issue: `init` читает `.tmp/issues/<change-id>.json` и `github.get_issue_tree`; закрытая задача блокирует повторную отправку и сбрасывает незавершённое состояние в `pending`
- [x] 4.2 Реализовано отражение верификации: после зелёного гейта `verify` вызывает `issue_workflow check --task <id>`; отсутствие трекинга или сбой GitHub — предупреждение, а не провал гейта; ветка берётся из issue-трекинга

## 5. Валидация

- [x] 5.1 `uv run pytest` и `uv run ruff check .` зелёные для новых модулей (65 тестов, ruff чистый)
- [x] 5.2 Протокол прогнан в dry-run на этом change: `init` (12 задач, слои определены), `status`, цепочка `dispatched → running → verify → failed → pending`; гейт упал на `openspec validate --all --strict` из-за чужого незавершённого change и отработал без traceback
- [x] 5.3 `openspec validate <id> --strict` проходит (`--all` падает только на чужом in-flight change `2026-11-25-soften-notification-highlight`), git status без новых незапланированных файлов (манифест — в git-игнорируемом `.tmp/orch/`)

## 6. Живой прогон

- [x] 6.1 Исправлен путь обёртки в `SKILL.md`: строка 123 ссылается на несуществующий `scripts/orchestration/orchestration.ps1` (настоящий путь — `scripts/orchestration.ps1`)

## Workflow follow-up

- Архивировать change после выполнения остальных групп и проверки требований спеки.
- Проверить результат архивации.
