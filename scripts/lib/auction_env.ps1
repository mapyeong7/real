$ErrorActionPreference = "Stop"

function Get-AuctionPython {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ProjectRoot
    )

    $userProfilePython = $null
    if ($env:USERPROFILE) {
        $userProfilePython = Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
    }

    $candidates = @(
        $env:AUCTION_PYTHON,
        (Join-Path $ProjectRoot ".venv\Scripts\python.exe"),
        (Join-Path $ProjectRoot ".venv\bin\python"),
        $userProfilePython,
        "python",
        "python3",
        "py"
    ) | Where-Object { $_ }

    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) {
            return [pscustomobject]@{
                Exe = $candidate
                Args = @()
            }
        }

        $command = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($command) {
            $args = @()
            if ($candidate -eq "py") {
                $args = @("-3")
            }
            return [pscustomobject]@{
                Exe = $candidate
                Args = $args
            }
        }
    }

    throw "Python 실행 파일을 찾지 못했습니다. Python을 설치하거나 AUCTION_PYTHON 환경변수에 Python 경로를 지정하세요."
}

function Initialize-AuctionEnvironment {
    param(
        [Parameter(Mandatory = $true)]
        [string]$ScriptDirectory
    )

    $projectRoot = Split-Path -Parent $ScriptDirectory
    $python = Get-AuctionPython -ProjectRoot $projectRoot
    $env:PYTHONPATH = Join-Path $projectRoot "src"

    return [pscustomobject]@{
        ProjectRoot = $projectRoot
        ConfigPath = Join-Path $projectRoot "config\config.yaml"
        PythonExe = $python.Exe
        PythonArgs = $python.Args
    }
}

function Invoke-Auction {
    param(
        [Parameter(Mandatory = $true)]
        [pscustomobject]$Environment,

        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    Set-Location $Environment.ProjectRoot
    & $Environment.PythonExe @($Environment.PythonArgs + @("-m", "auction_tracker") + $Arguments)
}
