[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Test', 'Install', 'Update', 'Status', 'Start', 'Stop', 'Remove')]
    [string]$Action
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'task_identity.ps1')
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$taskName = 'SignalDaily-LocalDashboard'
$backgroundStarter = Join-Path $PSScriptRoot 'start_dashboard_background.ps1'
$origin = 'http://127.0.0.1:8787'

function Test-Dashboard {
    try {
        $response = Invoke-WebRequest -Uri "$origin/health" -TimeoutSec 3 -UseBasicParsing
        return $response.StatusCode -eq 200
    } catch {
        return $false
    }
}

function Get-ExistingProcess {
    $connections = Get-NetTCPConnection -LocalPort 8787 -State Listen -ErrorAction SilentlyContinue
    foreach ($connection in $connections) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($connection.OwningProcess)" -ErrorAction SilentlyContinue
        if ($process -and $process.CommandLine -match [regex]::Escape((Join-Path $projectRoot 'run.py'))) {
            return $process
        }
    }
    return $null
}

function Start-Dashboard {
    if (Test-Dashboard) {
        Write-Output 'Signal Daily dashboard already responds on loopback.'
        return
    }
    if (Get-ExistingProcess) {
        throw 'A Signal Daily server process is already present but its health check failed. Inspect data\logs before starting another process.'
    }
    & $backgroundStarter
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Milliseconds 500
        if (Test-Dashboard) {
            Write-Output 'Signal Daily dashboard started on http://localhost:8787/admin.'
            return
        }
    }
    throw 'Dashboard did not become healthy. Check the private application log and confirm Ollama and the configured model are available.'
}

switch ($Action) {
    'Test' {
        if (-not (Test-Path -LiteralPath (Join-Path $projectRoot '.env'))) {
            throw 'Private .env configuration is missing; run tools/setup_local.py and review it privately first.'
        }
        $candidates = @()
        if ($env:SIGNAL_DAILY_PYTHON) { $candidates += $env:SIGNAL_DAILY_PYTHON }
        $projectPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
        if (Test-Path -LiteralPath $projectPython) { $candidates += $projectPython }
        $localPython = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
        if (Test-Path -LiteralPath $localPython) { $candidates += $localPython }
        $localPython = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
        if (Test-Path -LiteralPath $localPython) { $candidates += $localPython }
        $profilePython = Join-Path $env:USERPROFILE 'AppData\Local\Programs\Python\Python311\python.exe'
        if (Test-Path -LiteralPath $profilePython) { $candidates += $profilePython }
        $profilePython = Join-Path $env:USERPROFILE 'AppData\Local\Programs\Python\Python312\python.exe'
        if (Test-Path -LiteralPath $profilePython) { $candidates += $profilePython }
        $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
        if ($pythonCommand -and $pythonCommand.Source -notlike '*\WindowsApps\*') { $candidates += $pythonCommand.Source }
        $python = $null
        foreach ($candidate in $candidates) {
            try {
                & $candidate -c 'import sys; assert sys.version_info >= (3, 11)' 2>$null
                if ($LASTEXITCODE -eq 0) { $python = (Resolve-Path -LiteralPath $candidate).Path; break }
            } catch { continue }
        }
        if (-not $python) { throw 'Python 3.11+ was not found; install Python or set SIGNAL_DAILY_PYTHON.' }
        Push-Location -LiteralPath $projectRoot
        try {
            $check = & $python -c "from config import load_env; load_env(); import os, mailer, llm; assert os.getenv('HOST', '127.0.0.1') in ('127.0.0.1','localhost','::1'); assert os.getenv('EMAIL_DELIVERY_ENABLED','false').lower() != 'true'; assert not mailer.configured(); assert llm.OLLAMA_MODEL; print('Local dashboard preflight passed; loopback binding and email-off state verified.')"
            if ($LASTEXITCODE -ne 0) { throw 'Dashboard preflight failed.' }
            $check
        } finally {
            Pop-Location
        }
    }
    { $_ -in @('Install', 'Update') } {
        $existing = Get-ScheduledTask -TaskPath '\' -TaskName $taskName -ErrorAction SilentlyContinue
        $namedTasks = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -eq $taskName })
        if (@($namedTasks | Where-Object { $_.TaskPath -ne '\' })) {
            throw 'A Signal Daily dashboard task name already exists outside the expected root folder; inspect it before installing or updating to avoid duplicates.'
        }
        if ($Action -eq 'Install' -and $existing) {
            throw "Task '$taskName' already exists; refusing to replace it."
        }
        if ($Action -eq 'Update' -and $existing) {
            if (-not (Test-TaskPrincipalIsCurrentUser $existing.Principal.UserId) -or
                "$($existing.Principal.RunLevel)" -notin @('Limited', '0')) {
                throw "Task '$taskName' is not a limited-rights task for the current user; refusing to change it."
            }
            $expected = [regex]::Escape($projectRoot)
            $expectedStarter = [regex]::Escape((Join-Path $projectRoot 'Start-Local.ps1'))
            $expectedBackground = [regex]::Escape($backgroundStarter)
            $expectedRun = [regex]::Escape((Join-Path $projectRoot 'run.py'))
            $owned = $false
            foreach ($taskAction in $existing.Actions) {
                if (($taskAction.Arguments -match $expectedStarter) -or
                    ($taskAction.Arguments -match $expectedBackground) -or
                    ($taskAction.Arguments -match $expectedRun)) { $owned = $true }
            }
            if (-not $owned) { throw "Task '$taskName' does not point to this project checkout; refusing to change it." }
        }
        & $PSCommandPath -Action Test
        $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $powershell = (Get-Command powershell.exe -ErrorAction Stop).Source
        $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -Hidden
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
        $arguments = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$backgroundStarter`""
        $taskAction = New-ScheduledTaskAction -Execute $powershell -Argument $arguments -WorkingDirectory $projectRoot
        if ($existing) {
            Set-ScheduledTask -TaskPath '\' -TaskName $taskName -Action $taskAction | Out-Null
            Write-Output 'Updated the existing Signal Daily sign-in task action; its current trigger, identity and settings were preserved.'
        } else {
            Register-ScheduledTask -TaskPath '\' -TaskName $taskName -Action $taskAction -Trigger $trigger `
                -Principal $principal -Settings $settings -Description 'Start the private loopback-only Signal Daily editorial dashboard at user sign-in.' | Out-Null
            Write-Output 'Installed a limited-rights, current-user sign-in task. It starts only this project dashboard.'
        }
    }
    'Status' {
        $task = Get-ScheduledTask -TaskPath '\' -TaskName $taskName -ErrorAction SilentlyContinue
        if ($task) { $task | Select-Object TaskName, State } else { Write-Output 'No Signal Daily dashboard sign-in task is installed.' }
        Write-Output "Dashboard health: $(if (Test-Dashboard) { 'available' } else { 'stopped' })"
    }
    'Start' {
        $task = Get-ScheduledTask -TaskPath '\' -TaskName $taskName -ErrorAction SilentlyContinue
        if ($task) {
            if ($task.State -ne 'Running' -and -not (Test-Dashboard)) {
                Start-ScheduledTask -TaskPath '\' -TaskName $taskName
                for ($attempt = 0; $attempt -lt 20 -and -not (Test-Dashboard); $attempt++) { Start-Sleep -Milliseconds 500 }
                if (-not (Test-Dashboard)) { throw 'Installed task did not start a healthy local dashboard.' }
            }
        } else {
            Start-Dashboard
        }
    }
    'Stop' {
        $process = Get-ExistingProcess
        if (-not $process) { Write-Output 'No Signal Daily dashboard process owned by this checkout is listening on port 8787.'; break }
        Stop-Process -Id $process.ProcessId -Force
        Write-Output 'Stopped only the Signal Daily Python process verified against this project path.'
    }
    'Remove' {
        $task = Get-ScheduledTask -TaskPath '\' -TaskName $taskName -ErrorAction SilentlyContinue
        if ($task) {
            if ($task.State -eq 'Running') { Stop-ScheduledTask -TaskPath '\' -TaskName $taskName }
            Unregister-ScheduledTask -TaskPath '\' -TaskName $taskName -Confirm:$false
        }
        $process = Get-ExistingProcess
        if ($process) { Stop-Process -Id $process.ProcessId -Force }
        Write-Output 'Removed the Signal Daily dashboard sign-in task and stopped only its verified project process.'
    }
}
