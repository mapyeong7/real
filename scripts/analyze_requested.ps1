$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$env:PYTHONPATH = Join-Path $ProjectRoot "src"
$ExcelPath = Join-Path $ProjectRoot "output\latest.xlsx"

Set-Location $ProjectRoot
python -m auction_tracker docs analyze-requested --config (Join-Path $ProjectRoot "config\config.yaml") --excel $ExcelPath
