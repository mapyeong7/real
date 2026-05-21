$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "lib\auction_env.ps1")

$AuctionEnv = Initialize-AuctionEnvironment -ScriptDirectory $PSScriptRoot
$CasesPath = Join-Path $AuctionEnv.ProjectRoot "input\cases.xlsx"
Invoke-Auction -Environment $AuctionEnv -Arguments @("cases", "import", $CasesPath, "--config", $AuctionEnv.ConfigPath)
