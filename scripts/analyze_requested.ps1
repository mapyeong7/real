$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "lib\auction_env.ps1")

$AuctionEnv = Initialize-AuctionEnvironment -ScriptDirectory $PSScriptRoot
$ExcelPath = Join-Path $AuctionEnv.ProjectRoot "output\latest.xlsx"
Invoke-Auction -Environment $AuctionEnv -Arguments @("docs", "analyze-requested", "--config", $AuctionEnv.ConfigPath, "--excel", $ExcelPath)
