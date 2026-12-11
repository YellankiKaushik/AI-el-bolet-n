[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Test', 'Install', 'Status', 'Pause', 'Resume', 'Remove')]
    [string]$Action,
    [string]$MorningTime,
    [string]$EveningTime
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$pythonCandidates = @()
if ($env:SIGNAL_DAILY_PYTHON) { $pythonCandidates += $env:SIGNAL_DAILY_PYTHON }
$projectPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (Test-Path -LiteralPath $projectPython) { $pythonCandidates += $projectPython }
$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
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
if (-not $python) { throw 'A verified Python 3.11+ executable was not found.' }

$agent = Join-Path $projectRoot 'tools\daily_agent.py'
$testMarker = Join-Path $projectRoot '.tmp\scheduler-manual-test.json'
$taskNames = @('SignalDaily-Morning', 'SignalDaily-Evening')
$filesForFingerprint = @(
    'tools/daily_agent.py', 'tools/schedule_agent.ps1', 'db.py', 'feeds.py',
    'llm.py', 'config.py', 'validation.py'
)

function Get-AgentFingerprint {
    $fingerprint = @{}
    foreach ($relative in $filesForFingerprint) {
        $path = Join-Path $projectRoot $relative
        $fingerprint[$relative] = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
    }
    return $fingerprint
}

function Invoke-AgentControl([string[]]$Arguments) {
    & $python $agent @Arguments
    if ($LASTEXITCODE -ne 0) { throw 'Signal Daily agent control command failed.' }
}

function Get-DefaultTimes {
    $code = "from config import load_env; load_env(); import json,os; print(json.dumps({'morning':os.getenv('AGENT_MORNING_TIME','07:00'),'evening':os.getenv('AGENT_EVENING_TIME','19:00')}))"
    Push-Location -LiteralPath $projectRoot
    try {
        $json = & $python -c $code
        if ($LASTEXITCODE -ne 0) { throw 'Could not read the configured schedule times.' }
        return $json | ConvertFrom-Json
    } finally {
        Pop-Location
    }
}

if ($Action -in @('Test', 'Install')) {
    $zone = [TimeZoneInfo]::Local.Id
    if ($zone -notmatch 'India|Kolkata|Calcutta') {
        throw "Windows time zone must be Asia/Kolkata before scheduling; current zone ID is $zone."
    }
}

switch ($Action) {
    'Test' {
        New-Item -ItemType Directory -Path (Split-Path -Parent $testMarker) -Force | Out-Null
        $output = & $python $agent --edition morning --dry-run --min-stories 3 2>&1
        $exitCode = $LASTEXITCODE
        $output
        if ($exitCode -ne 0) { throw 'Manual isolated dry-run failed; recurring tasks were not installed.' }
        $jsonLine = $output | Where-Object { $_ -match '^\s*\{' } | Select-Object -Last 1
        try {
            $testResult = $jsonLine | ConvertFrom-Json -ErrorAction Stop
        } catch {
            throw 'Manual isolated dry-run returned no valid result; recurring tasks were not installed.'
        }
        if ($testResult.status -ne 'completed' -or
            $testResult.outcome -ne 'draft_created' -or
            -not $testResult.isolated_draft_validated) {
            throw 'Manual isolated dry-run did not validate a draft with three current stories; recurring tasks were not installed.'
        }
        $marker = @{
            passedAt = (Get-Date).ToUniversalTime().ToString('o')
            python = $python
            files = Get-AgentFingerprint
        }
        $marker | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $testMarker -Encoding UTF8
        Write-Output 'Manual isolated dry-run passed. No production database write was made.'
    }
    'Install' {
        if (-not (Test-Path -LiteralPath $testMarker)) {
            throw 'Run -Action Test successfully before installing recurring tasks.'
        }
        $marker = Get-Content -Raw -LiteralPath $testMarker | ConvertFrom-Json
        $current = Get-AgentFingerprint
        foreach ($relative in $filesForFingerprint) {
            if ($marker.files.PSObject.Properties[$relative].Value -ne $current[$relative]) {
                throw 'Agent code changed after the manual dry-run. Run -Action Test again.'
            }
        }
        $configured = Get-DefaultTimes
        if (-not $MorningTime) { $MorningTime = $configured.morning }
        if (-not $EveningTime) { $EveningTime = $configured.evening }
        foreach ($time in @($MorningTime, $EveningTime)) {
            [void][DateTime]::ParseExact($time, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture)
        }
        foreach ($name in $taskNames) {
            if (Get-ScheduledTask -TaskPath '\' -TaskName $name -ErrorAction SilentlyContinue) {
                throw "Task '$name' already exists; refusing to overwrite it."
            }
        }
        $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        $taskSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -StartWhenAvailable -MultipleInstances IgnoreNew -RestartCount 2 `
            -RestartInterval (New-TimeSpan -Minutes 5) -ExecutionTimeLimit (New-TimeSpan -Minutes 20)
        $morningAction = New-ScheduledTaskAction -Execute $python `
            -Argument "`"$agent`" --scheduled --edition morning" -WorkingDirectory $projectRoot
        $eveningAction = New-ScheduledTaskAction -Execute $python `
            -Argument "`"$agent`" --scheduled --edition evening" -WorkingDirectory $projectRoot
        $morningTrigger = New-ScheduledTaskTrigger -Daily -At ([DateTime]::ParseExact($MorningTime, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture))
        $eveningTrigger = New-ScheduledTaskTrigger -Daily -At ([DateTime]::ParseExact($EveningTime, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture))
        Register-ScheduledTask -TaskPath '\' -TaskName $taskNames[0] -Action $morningAction -Trigger $morningTrigger `
            -Principal $principal -Settings $taskSettings -Description 'Signal Daily morning draft collection; never approves or publishes.' | Out-Null
        try {
            Register-ScheduledTask -TaskPath '\' -TaskName $taskNames[1] -Action $eveningAction -Trigger $eveningTrigger `
                -Principal $principal -Settings $taskSettings -Description 'Signal Daily evening draft collection; never approves or publishes.' | Out-Null
            Invoke-AgentControl @('--set-schedule', 'enabled', '--morning-time', $MorningTime, '--evening-time', $EveningTime)
        } catch {
            Unregister-ScheduledTask -TaskPath '\' -TaskName $taskNames[0] -Confirm:$false -ErrorAction SilentlyContinue
            Unregister-ScheduledTask -TaskPath '\' -TaskName $taskNames[1] -Confirm:$false -ErrorAction SilentlyContinue
            throw
        }
        Get-ScheduledTask -TaskPath '\' | Where-Object { $_.TaskName -in $taskNames } | Select-Object TaskName, State
        Write-Output 'Tasks run only in this signed-in Windows account. Sign-in and local Ollama are required; StartWhenAvailable handles missed triggers.'
    }
    'Status' {
        $found = Get-ScheduledTask -TaskPath '\' -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -in $taskNames }
        if ($found) { $found | Select-Object TaskName, State } else { Write-Output 'No Signal Daily scheduled tasks are installed.' }
    }
    'Pause' {
        foreach ($name in $taskNames) {
            if (Get-ScheduledTask -TaskPath '\' -TaskName $name -ErrorAction SilentlyContinue) {
                Disable-ScheduledTask -TaskPath '\' -TaskName $name | Out-Null
            }
        }
        Invoke-AgentControl @('--pause')
        Write-Output 'Scheduled triggers paused. A run already in progress is allowed to finish.'
    }
    'Resume' {
        foreach ($name in $taskNames) {
            if (Get-ScheduledTask -TaskPath '\' -TaskName $name -ErrorAction SilentlyContinue) {
                Enable-ScheduledTask -TaskPath '\' -TaskName $name | Out-Null
            }
        }
        Invoke-AgentControl @('--resume')
        Write-Output 'Scheduled triggers resumed.'
    }
    'Remove' {
        foreach ($name in $taskNames) {
            if (Get-ScheduledTask -TaskPath '\' -TaskName $name -ErrorAction SilentlyContinue) {
                Unregister-ScheduledTask -TaskPath '\' -TaskName $name -Confirm:$false
            }
        }
        Invoke-AgentControl @('--set-schedule', 'disabled')
        Write-Output 'Signal Daily recurring tasks removed; run history and drafts were preserved.'
    }
}
