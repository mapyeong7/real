$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$env:PYTHONPATH = Join-Path $ProjectRoot "src"

Set-Location $ProjectRoot
python -m auction_tracker export excel --config (Join-Path $ProjectRoot "config\config.yaml")
