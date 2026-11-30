# Tasks

## 1. Артефакты change

- [x] 1.1 Proposal, design, spec delta и tasks заполнены; проверка — `openspec validate 2026-11-28-ci-github-actions --strict` проходит без ошибок

## 2. Workflow-файлы (параллельно; каждый файл — ровно один писатель)

- [x] 2.1 Создан `.github/workflows/backend.yml`: триггеры `push` в `main` и `pull_request`, Python 3.12, `uv sync --locked`, `pytest`, `ruff check` из `backend/`, `permissions: contents: read`; проверка — YAML валиден (`uv run --with pyyaml python -c "import yaml,sys; yaml.safe_load(open(sys.argv[1], encoding='utf-8'))" <файл>`) и обе команды workflow проходят локально из `backend/`
- [x] 2.2 Создан `.github/workflows/frontend.yml`: триггеры `push` в `main` и `pull_request`, Node 24, `npm ci`, `npm run lint`, `npm run build` из `frontend/`, `permissions: contents: read`; проверка — YAML валиден, и обе команды проходят локально из `frontend/`
- [x] 2.3 Создан `.github/workflows/openspec.yml`: триггеры `push` в `main` и `pull_request`, `npm install -g @fission-ai/openspec@1.16.0`, `openspec validate --all --strict`, `permissions: contents: read`; проверка — YAML валиден, и команда валидации проходит локально с кодом 0
- [x] 2.4 Создан `check.ps1` в корне репозитория, запускающий те же команды, что три workflow (backend, frontend, openspec); проверка — `.\check.ps1` завершается с кодом 0 на чистом дереве
- [x] 2.5 В начало `README.md` добавлены бейджи статуса ветки `main` для трёх workflow; проверка — ссылки бейджей указывают на страницы прогонов соответствующих workflow, а существующий контент README не изменён

## 3. Интеграционная проверка

- [x] 3.1 Команды всех трёх workflow и `check.ps1` зелёные на чистом дереве, YAML всех workflow валиден; проверка — `.\check.ps1` завершается с кодом 0 и `openspec validate --all --strict` даёт `0 failed`

## Workflow follow-up

- Пуш ветки в `remote` и первый прогон CI на GitHub — только после явного OK пользователя.
- Архивировать change после выполнения остальных групп и проверки требований спеки.
- Проверить результат архивации.
