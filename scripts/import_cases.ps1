$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$env:PYTHONPATH = Join-Path $ProjectRoot "src"
$CasesPath = Join-Path $ProjectRoot "input\cases.xlsx"

Set-Location $ProjectRoot
python -m auction_tracker cases import $CasesPath --config (Join-Path $ProjectRoot "config\config.yaml")

