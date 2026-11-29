# Локальный прогон тех же проверок, что в workflow GitHub Actions (backend,
# frontend, openspec). Тексты команд совпадают с workflow — эквивалентность
# зафиксирована в спеке openspec/specs/continuous-integration/spec.md, поэтому
# состав проверок меняется в обоих местах разом.
# Запуск из корня репозитория:  .\check.ps1
$ErrorActionPreference = "Stop"

# Одна каноническая команда в заданном каталоге. Push-Location делает запуск
# независимым от текущей директории: пути считаются от $PSScriptRoot.
function Invoke-Step {
    param(
        # Каталог выполнения: backend, frontend или корень репозитория.
        [string]$Dir,
        # Исполняемый файл: uv, npm или openspec.
        [string]$File,
        # Аргументы команды — их набор повторяет команды workflow.
        [string[]]$Arguments
    )
    $command = "$File $($Arguments -join ' ')"
    Write-Host "  > $command"
    Push-Location $Dir
    try {
        & $File @Arguments
        # $ErrorActionPreference не превращает коды возврата внешних команд в
        # ошибку, поэтому проверяем $LASTEXITCODE сами и встаём на первой
        # неудаче — дальше секции не выполняются.
        if ($LASTEXITCODE -ne 0) {
            throw "Команда завершилась с кодом ${LASTEXITCODE}: $command"
        }
    }
    finally {
        Pop-Location
    }
}

$backendDir = Join-Path $PSScriptRoot "backend"
$frontendDir = Join-Path $PSScriptRoot "frontend"

try {
    Write-Host "=== Backend (backend/) ==="
    Invoke-Step -Dir $backendDir -File "uv" -Arguments @("sync", "--locked")
    Invoke-Step -Dir $backendDir -File "uv" -Arguments @("run", "pytest")
    Invoke-Step -Dir $backendDir -File "uv" -Arguments @("run", "ruff", "check", ".")

    Write-Host "=== Frontend (frontend/) ==="
    Invoke-Step -Dir $frontendDir -File "npm" -Arguments @("ci")
    Invoke-Step -Dir $frontendDir -File "npm" -Arguments @("run", "lint")
    Invoke-Step -Dir $frontendDir -File "npm" -Arguments @("run", "build")

    Write-Host "=== OpenSpec (корень репозитория) ==="
    Invoke-Step -Dir $PSScriptRoot -File "openspec" -Arguments @("validate", "--all", "--strict")
}
catch {
    # Первая ошибка — стоп и ненулевой код возврата.
    Write-Host ""
    Write-Host "ПРОВАЛ: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Все проверки прошли: backend, frontend, openspec." -ForegroundColor Green
exit 0
