param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$CliArgs
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
# Добавляем к существующему PYTHONPATH: оркестрация читает манифесты и
# команды issue-workflow (интеграция в задании 4.x).
$issueWf = Resolve-Path (Join-Path $here '..\..\issue-driven-workflow\scripts') -ErrorAction SilentlyContinue
$env:PYTHONPATH = if ($issueWf) { "$here;$issueWf" } else { $here }
python -m orchestration @CliArgs
exit $LASTEXITCODE
