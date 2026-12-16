[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Test', 'Install', 'Update', 'Status', 'Pause', 'Resume', 'Remove')]
    [string]$Action,
    [string]$MorningTime,
    [string]$EveningTime
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'agent_process.ps1')
. (Join-Path $PSScriptRoot 'task_identity.ps1')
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
$agentRunner = Join-Path $projectRoot 'tools\run_scheduled_agent.ps1'
$powershell = (Get-Command powershell.exe -ErrorAction Stop).Source
$testMarker = Join-Path $projectRoot '.tmp\scheduler-manual-test.json'
$taskNames = @('SignalDaily-Morning', 'SignalDaily-Evening')
$filesForFingerprint = @(
    'tools/daily_agent.py', 'tools/schedule_agent.ps1', 'db.py', 'feeds.py',
    'tools/run_scheduled_agent.ps1', 'tools/agent_process.ps1', 'tools/task_identity.ps1',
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
    $result = Invoke-AgentProcess -Python $python -WorkingDirectory $projectRoot -Arguments (@($agent) + $Arguments)
    if ($result.Stdout) { Write-Output $result.Stdout.TrimEnd() }
    if ($result.Stderr) { Write-Warning $result.Stderr.TrimEnd() }
    if ($result.ExitCode -ne 0) { throw "Signal Daily agent control command failed (exit $($result.ExitCode))." }
}

function Get-DefaultTimes {
    $code = "from config import load_env; load_env(); import json,os; print(json.dumps({'morning':os.getenv('AGENT_MORNING_TIME','07:00'),'evening':os.getenv('AGENT_EVENING_TIME','19:00')}))"
    $result = Invoke-AgentProcess -Python $python -WorkingDirectory $projectRoot -Arguments @('-c', $code)
    if ($result.Stderr) { Write-Warning $result.Stderr.TrimEnd() }
    if ($result.ExitCode -ne 0) { throw "Could not read the configured schedule times (exit $($result.ExitCode))." }
    return $result.Stdout | ConvertFrom-Json
}

if ($Action -in @('Test', 'Install', 'Update')) {
    $zone = [TimeZoneInfo]::Local.Id
    if ($zone -notmatch 'India|Kolkata|Calcutta') {
        throw "Windows time zone must be Asia/Kolkata before scheduling; current zone ID is $zone."
    }
}

switch ($Action) {
    'Test' {
        New-Item -ItemType Directory -Path (Split-Path -Parent $testMarker) -Force | Out-Null
        $result = Invoke-AgentProcess -Python $python -WorkingDirectory $projectRoot -Arguments @(
            '-u', $agent, '--edition', 'morning', '--dry-run', '--min-stories', '3'
        )
        if ($result.Stdout) { Write-Output $result.Stdout.TrimEnd() }
        if ($result.Stderr) { Write-Warning $result.Stderr.TrimEnd() }
        if ($result.ExitCode -ne 0) {
            throw "Manual isolated dry-run failed (exit $($result.ExitCode)); recurring tasks were not installed."
        }
        try {
            $testResult = $result.Stdout | ConvertFrom-Json -ErrorAction Stop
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
    { $_ -in @('Install', 'Update') } {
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
        $existingTasks = @{}
        $tasksWithSameNames = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -in $taskNames })
        $unexpectedPaths = @($tasksWithSameNames | Where-Object { $_.TaskPath -ne '\' })
        if ($unexpectedPaths) {
            throw 'A Signal Daily task name already exists outside the expected root folder; inspect it before installing or updating to avoid duplicates.'
        }
        foreach ($name in $taskNames) {
            $existing = Get-ScheduledTask -TaskPath '\' -TaskName $name -ErrorAction SilentlyContinue
            if ($Action -eq 'Install' -and $existing) {
                throw "Task '$name' already exists; use -Action Update only after verifying this is the Signal Daily task."
            }
            if ($Action -eq 'Update' -and $existing) {
                if (-not (Test-TaskPrincipalIsCurrentUser $existing.Principal.UserId) -or
                    "$($existing.Principal.RunLevel)" -notin @('Limited', '0')) {
                    throw "Task '$name' is not a limited-rights task for the current user; refusing to change it."
                }
                $expected = [regex]::Escape($projectRoot)
                $expectedAgent = [regex]::Escape((Join-Path $projectRoot 'tools\daily_agent.py'))
                $expectedRunner = [regex]::Escape($agentRunner)
                $owned = $false
                foreach ($taskAction in $existing.Actions) {
                    if (($taskAction.Execute -match 'python|powershell') -and
                        (($taskAction.Arguments -match $expectedAgent) -or ($taskAction.Arguments -match $expectedRunner))) {
                        $owned = $true
                    }
                }
                if (-not $owned) { throw "Task '$name' does not point to this project checkout; refusing to change it." }
            }
            $existingTasks[$name] = $existing
        }
        $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        $taskSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -StartWhenAvailable -MultipleInstances IgnoreNew -RestartCount 2 `
            -RestartInterval (New-TimeSpan -Minutes 5) -ExecutionTimeLimit (New-TimeSpan -Minutes 20)
        $morningAction = New-ScheduledTaskAction -Execute $powershell `
            -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$agentRunner`" -Edition morning" -WorkingDirectory $projectRoot
        $eveningAction = New-ScheduledTaskAction -Execute $powershell `
            -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$agentRunner`" -Edition evening" -WorkingDirectory $projectRoot
        $morningTrigger = New-ScheduledTaskTrigger -Daily -At ([DateTime]::ParseExact($MorningTime, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture))
        $eveningTrigger = New-ScheduledTaskTrigger -Daily -At ([DateTime]::ParseExact($EveningTime, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture))
        if ($existingTasks[$taskNames[0]]) {
            Set-ScheduledTask -TaskPath '\' -TaskName $taskNames[0] -Action $morningAction -Trigger $morningTrigger | Out-Null
        } else {
            Register-ScheduledTask -TaskPath '\' -TaskName $taskNames[0] -Action $morningAction -Trigger $morningTrigger `
                -Principal $principal -Settings $taskSettings -Description 'Signal Daily morning draft collection; never approves or publishes.' | Out-Null
        }
        try {
            if ($existingTasks[$taskNames[1]]) {
                Set-ScheduledTask -TaskPath '\' -TaskName $taskNames[1] -Action $eveningAction -Trigger $eveningTrigger | Out-Null
            } else {
                Register-ScheduledTask -TaskPath '\' -TaskName $taskNames[1] -Action $eveningAction -Trigger $eveningTrigger `
                    -Principal $principal -Settings $taskSettings -Description 'Signal Daily evening draft collection; never approves or publishes.' | Out-Null
            }
            Invoke-AgentControl @('--set-schedule', 'enabled', '--morning-time', $MorningTime, '--evening-time', $EveningTime)
        } catch {
            if (-not $existingTasks[$taskNames[0]]) { Unregister-ScheduledTask -TaskPath '\' -TaskName $taskNames[0] -Confirm:$false -ErrorAction SilentlyContinue }
            if (-not $existingTasks[$taskNames[1]]) { Unregister-ScheduledTask -TaskPath '\' -TaskName $taskNames[1] -Confirm:$false -ErrorAction SilentlyContinue }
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
