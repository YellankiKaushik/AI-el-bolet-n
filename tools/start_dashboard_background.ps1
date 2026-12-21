[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$origin = 'http://127.0.0.1:8787'
if (-not (Test-Path -LiteralPath (Join-Path $projectRoot '.env'))) {
    throw 'Private .env configuration is missing. Run tools/setup_local.py and review it privately before starting the dashboard.'
}
try {
    $health = Invoke-WebRequest -Uri "$origin/health" -TimeoutSec 2 -UseBasicParsing
    if ($health.StatusCode -eq 200) { exit 0 }
} catch { }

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
if (-not $python) { throw 'Python 3.11+ was not found. Install Python or set SIGNAL_DAILY_PYTHON.' }

$logDirectory = Join-Path $projectRoot 'data\logs'
$stdoutLog = Join-Path $logDirectory 'dashboard.log'
$stderrLog = Join-Path $logDirectory 'dashboard-error.log'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
foreach ($path in @($stdoutLog, $stderrLog)) {
    if ((Test-Path -LiteralPath $path) -and (Get-Item -LiteralPath $path).Length -gt 5MB) {
        Move-Item -LiteralPath $path -Destination "$path.1" -Force
    }
}

$env:HOST = '127.0.0.1'
$env:PORT = '8787'
$env:APP_ENV = 'development'
$env:PUBLIC_URL = 'http://localhost:8787'
$env:EMAIL_DELIVERY_ENABLED = 'false'
$env:ENABLE_LOCAL_GENERATION = 'true'
$env:STATIC_PUBLICATION_MODE = 'true'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8:strict'
$runScript = Join-Path $projectRoot 'run.py'
$process = Start-Process -FilePath $python -ArgumentList @('-u', "`"$runScript`"") `
    -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog

for ($attempt = 0; $attempt -lt 24; $attempt++) {
    Start-Sleep -Milliseconds 500
    try {
        $health = Invoke-WebRequest -Uri "$origin/health" -TimeoutSec 2 -UseBasicParsing
        if ($health.StatusCode -eq 200) { exit 0 }
    } catch { }
    $process.Refresh()
    if ($process.HasExited) { break }
}
throw "Dashboard did not become healthy. Review the private logs: $stdoutLog and $stderrLog"
