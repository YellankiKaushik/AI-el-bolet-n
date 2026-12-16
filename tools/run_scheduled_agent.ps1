[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('morning', 'evening')]
    [string]$Edition
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'agent_process.ps1')
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$pythonCandidates = @()
if ($env:SIGNAL_DAILY_PYTHON) { $pythonCandidates += $env:SIGNAL_DAILY_PYTHON }
$projectPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $projectPython) { $pythonCandidates += $projectPython }
$localPython = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
if (Test-Path -LiteralPath $localPython) { $pythonCandidates += $localPython }
$localPython = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
if (Test-Path -LiteralPath $localPython) { $pythonCandidates += $localPython }
$profilePython = Join-Path $env:USERPROFILE 'AppData\Local\Programs\Python\Python311\python.exe'
if (Test-Path -LiteralPath $profilePython) { $pythonCandidates += $profilePython }
$profilePython = Join-Path $env:USERPROFILE 'AppData\Local\Programs\Python\Python312\python.exe'
if (Test-Path -LiteralPath $profilePython) { $pythonCandidates += $profilePython }
$pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
if ($pythonCommand -and $pythonCommand.Source -notlike '*\WindowsApps\*') {
    $pythonCandidates += $pythonCommand.Source
}
$bundledPython = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
if (Test-Path -LiteralPath $bundledPython) { $pythonCandidates += $bundledPython }

$python = $null
foreach ($candidate in $pythonCandidates) {
    try {
        & $candidate -c 'import sys; assert sys.version_info >= (3, 11)' 2>$null
        if ($LASTEXITCODE -eq 0) { $python = (Resolve-Path -LiteralPath $candidate).Path; break }
    } catch { continue }
}

$logDirectory = Join-Path $projectRoot 'data\logs'
$logPath = Join-Path $logDirectory "agent-$Edition.log"
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
if ((Test-Path -LiteralPath $logPath) -and (Get-Item -LiteralPath $logPath).Length -gt 5MB) {
    Move-Item -LiteralPath $logPath -Destination "$logPath.1" -Force
}
Add-Content -LiteralPath $logPath -Encoding UTF8 -Value "`n[$([DateTimeOffset]::Now.ToString('o'))] $Edition scheduled run starting."
function Notify-LauncherFailure {
    $notifier = Join-Path $PSScriptRoot 'desktop_notify.ps1'
    if (Test-Path -LiteralPath $notifier) {
        try { & $notifier -Kind ExecutionFailed } catch { }
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $projectRoot '.env'))) {
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value 'Private .env configuration is missing; run tools/setup_local.py and review it privately.'
    Notify-LauncherFailure
    exit 1
}
if (-not $python) {
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value 'No Python 3.11+ executable was found; no agent run occurred.'
    Notify-LauncherFailure
    exit 1
}

$agent = Join-Path $projectRoot 'tools\daily_agent.py'
try {
    $result = Invoke-AgentProcess -Python $python -WorkingDirectory $projectRoot -Arguments @(
        '-u', $agent, '--scheduled', '--edition', $Edition
    )
    if ($result.Stdout) {
        Add-Content -LiteralPath $logPath -Encoding UTF8 -Value $result.Stdout.TrimEnd()
    }
    if ($result.Stderr) {
        Add-Content -LiteralPath $logPath -Encoding UTF8 -Value $result.Stderr.TrimEnd()
    }
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value "[$([DateTimeOffset]::Now.ToString('o'))] Agent exited with code $($result.ExitCode)."
    exit $result.ExitCode
} catch {
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value "[$([DateTimeOffset]::Now.ToString('o'))] Launcher error: $($_.Exception.GetType().Name)"
    Notify-LauncherFailure
    exit 1
}
