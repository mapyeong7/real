$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$env:PYTHONPATH = Join-Path $ProjectRoot "src"

Set-Location $ProjectRoot
python -m auction_tracker run --config (Join-Path $ProjectRoot "config\config.yaml") --analyze-requested
