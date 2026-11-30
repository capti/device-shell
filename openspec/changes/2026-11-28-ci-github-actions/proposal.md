# Proposal

## Why

Проверки проекта (pytest, ruff, сборка фронтенда, валидация OpenSpec) выполняются
только вручную и нигде не фиксируются: в репозитории нет ни одного GitHub
Workflow, поэтому push в `main` ничем не проверяется и регрессия может уехать
незамеченной. CI делает проверки обязательными, видимыми на GitHub и одинаковыми
для всех, кто кладёт код.

## What Changes

- Три независимых GitHub Workflow на каждый push в `main` и на каждый PR:
  - `backend.yml` — `uv sync` + `pytest` + `ruff check` (backend);
  - `frontend.yml` — `npm ci` + `npm run lint` (oxlint) + `npm run build` (tsc + vite);
  - `openspec.yml` — `openspec validate --all --strict`.
- Единая локальная точка запуска `check.ps1` — те же команды, что в CI,
  чтобы расхождение «локально зелёное — в CI красное» было невозможно.
- Бейдж статуса ветки `main` в начале `README.md`.

Не входит в изменение:

- настройка branch protection и required status checks (конфигурация
  репозитория, не код проекта);
- деплой, публикация артефактов, кэширование зависимостей (возможное
  ускорение — отдельным изменением);
- исправление уже существующих падающих тестов или изменение их покрытия;
- изменение runtime-кода (`backend/app`, `frontend/src`).

## Capabilities

### New Capabilities

- `continuous-integration`: когда и какие проверки выполняются для push и PR,
  эквивалентность локальных проверок командам CI и отображение статуса ветки.

### Modified Capabilities

- (нет — существующие требования спек не меняются)

## Impact

- Новые файлы: `.github/workflows/backend.yml`, `.github/workflows/frontend.yml`,
  `.github/workflows/openspec.yml`, `check.ps1`.
- Изменяется: `README.md` (бейдж в начале файла).
- Зависимости CI: `actions/checkout`, `actions/setup-python`,
  `astral-sh/setup-uv`, `actions/setup-node`, npm-пакет
  `@fission-ai/openspec@1.16.0` (версия совпадает с локально используемой;
  у пакета `openspec` в npm та же версия отсутствует — это заглушка).
- Runtime-код и API не затрагиваются; поведение сайта не меняется.
