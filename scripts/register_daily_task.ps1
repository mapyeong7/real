param(
    [string]$TaskName = "AuctionTrackerDaily",
    [string]$At = "09:00",
    [switch]$WithDocs
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$ScriptName = if ($WithDocs) { "run_with_docs.ps1" } else { "run_daily.ps1" }
$ScriptPath = Join-Path $ProjectRoot "scripts\$ScriptName"

if (-not (Test-Path $ScriptPath)) {
    throw "Script not found: $ScriptPath"
}

$RunAt = [datetime]::ParseExact($At, "HH:mm", [Globalization.CultureInfo]::InvariantCulture)
$Action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`"" `
    -WorkingDirectory $ProjectRoot
$Trigger = New-ScheduledTaskTrigger -Daily -At $RunAt
$Settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew
$Principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel LeastPrivilege

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Principal $Principal `
    -Description "Run Auction Tracker daily from $ProjectRoot" `
    -Force | Out-Null

Write-Host "Scheduled task registered: $TaskName"
Write-Host "Time: $At"
Write-Host "Script: $ScriptPath"
