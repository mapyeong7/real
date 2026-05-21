$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "lib\auction_env.ps1")

$AuctionEnv = Initialize-AuctionEnvironment -ScriptDirectory $PSScriptRoot
Invoke-Auction -Environment $AuctionEnv -Arguments @("db", "backup", "--config", $AuctionEnv.ConfigPath)
