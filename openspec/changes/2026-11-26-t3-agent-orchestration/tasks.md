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

- [ ] 4.1 Реализован импорт задач из `.tmp/issues/<change-id>.json` и `tasks.md`: манифест оркестрации строится по sub-issues, при расхождении состояний побеждает issue
- [ ] 4.2 Реализована команда отражения верификации в sub-issue (вызов `issue_workflow check --task <id>` после перевода задачи в `verified`); тесты проверяют, что неподтверждённая задача не помечается

## 5. Валидация

- [ ] 5.1 `uv run pytest` и `uv run ruff check .` зелёные для новых модулей
- [ ] 5.2 Протокол прогнан в dry-run на этом change: задачи распределены, манифест заполнен, отчёт продемонстрирован пользователю
- [ ] 5.3 `openspec validate --all --strict` проходит, git status без новых незапланированных файлов

## Workflow follow-up

- Архивировать change после выполнения остальных групп и проверки требований спеки.
- Проверить результат архивации.
