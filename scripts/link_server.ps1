$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$env:PYTHONPATH = Join-Path $ProjectRoot "src"

$PythonCandidates = @(
    $env:AUCTION_PYTHON,
    (Join-Path $ProjectRoot ".venv\Scripts\python.exe"),
    (Join-Path $env:USERPROFILE ".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"),
    "python",
    "py"
) | Where-Object { $_ }

$PythonExe = $null
$PythonArgs = @()
foreach ($Candidate in $PythonCandidates) {
    if (Test-Path $Candidate) {
        $PythonExe = $Candidate
        break
    }

    $Command = Get-Command $Candidate -ErrorAction SilentlyContinue
    if ($Command) {
        $PythonExe = $Candidate
        if ($Candidate -eq "py") {
            $PythonArgs = @("-3")
        }
        break
    }
}

if (-not $PythonExe) {
    throw "Python 실행 파일을 찾지 못했습니다. Python을 설치하거나 AUCTION_PYTHON 환경변수에 python.exe 경로를 지정하세요."
}

Set-Location $ProjectRoot
& $PythonExe @PythonArgs -m auction_tracker link-server --config (Join-Path $ProjectRoot "config\config.yaml")
