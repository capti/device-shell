# Proposal

## Why

Команды гейта `issue-driven-workflow` (`status`, `finish`) падают на Windows —
основной платформе проекта: `subprocess.run(["openspec", ...])` не находит
CLI, потому что npm ставит его только шимом `.cmd` (CreateProcess ищет `.exe`),
а вывод дочернего pytest с русским сообщением ошибки ОС приходит в cp1251 и
роняет UTF-8-декодер Python 3.15. Гейт, который обязан проверять зелёность
локальных проверок, сам невыполним на платформе проекта.

## What Changes

- `github.run` разрешает имя команды через `shutil.which` (по аналогии с
  уже работающим `gates.py` оркестрации) и поднимает `GitHubError` с причиной,
  если команда не найдена, вместо неперехваченного `FileNotFoundError`.
- Вывод и вход дочерних процессов читаются как UTF-8 с `errors="replace"`
  (по аналогии с `gates._run`): байты в системной кодировке не прерывают
  проверку, результат определяется кодом возврата.
- Тесты на оба инварианта в `tests/test_github.py`.

Не входит в изменение:

- изменение состава проверок, самих проверок или их порядка;
- изменение поведения `init`/`check`/`sync`/`finish` и формата issue;
- правки `orchestration/gates.py` (уже работает корректно).

## Capabilities

### New Capabilities

- (нет)

### Modified Capabilities

- `issue-driven-workflow`: локальные проверки гейта выполняются на
  поддерживаемых платформах проекта (Windows) при шим-установке CLI и при
  выводе дочерних процессов в системной кодировке.

## Impact

- Изменяется: `.opencode/skills/issue-driven-workflow/scripts/issue_workflow/github.py`
  (функция `run`), `.opencode/skills/issue-driven-workflow/scripts/issue_workflow/tests/test_github.py`.
  Три файла тестов (`test_cli.py`, `test_pr_linking.py`,
  `test_review_hardening.py`) получают только автофикс `ruff --fix` (I001:
  пустая строка между импортами) — раньше каталог не проверялся ruff целиком.
- API, спеки остальных capability и runtime-код (`backend/app`, `frontend/src`)
  не затрагиваются; поведение сайта не меняется.
