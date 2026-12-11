[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Test', 'Install', 'Status', 'Start', 'Stop', 'Remove')]
    [string]$Action
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$taskName = 'SignalDaily-LocalDashboard'
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$starter = Join-Path $projectRoot 'Start-Local.ps1'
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
    if (-not (Test-Path -LiteralPath $python)) { return $null }
    $connections = Get-NetTCPConnection -LocalPort 8787 -State Listen -ErrorAction SilentlyContinue
    foreach ($connection in $connections) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($connection.OwningProcess)" -ErrorAction SilentlyContinue
        if ($process -and
            $process.ExecutablePath -eq $python -and
            $process.CommandLine -match [regex]::Escape((Join-Path $projectRoot 'run.py'))) {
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
    $powershell = (Get-Command powershell.exe -ErrorAction Stop).Source
    Start-Process -FilePath $powershell -WindowStyle Hidden -WorkingDirectory $projectRoot -ArgumentList @(
        '-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden', '-ExecutionPolicy', 'Bypass',
        '-File', "`"$starter`""
    ) | Out-Null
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
        if (-not (Test-Path -LiteralPath $python)) { throw 'The project Python environment is missing; run the documented environment setup first.' }
        Push-Location -LiteralPath $projectRoot
        try {
            $check = & $python -c "from config import load_env; load_env(); import os, mailer, llm; assert os.getenv('HOST', '127.0.0.1') in ('127.0.0.1','localhost','::1'); assert os.getenv('EMAIL_DELIVERY_ENABLED','false').lower() != 'true'; assert not mailer.configured(); assert llm.OLLAMA_MODEL; print('Local dashboard preflight passed; loopback binding and email-off state verified.')"
            if ($LASTEXITCODE -ne 0) { throw 'Dashboard preflight failed.' }
            $check
        } finally {
            Pop-Location
        }
    }
    'Install' {
        if (Get-ScheduledTask -TaskPath '\' -TaskName $taskName -ErrorAction SilentlyContinue) {
            throw "Task '$taskName' already exists; refusing to replace it."
        }
        & $PSCommandPath -Action Test
        $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
        $powershell = (Get-Command powershell.exe -ErrorAction Stop).Source
        $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -Hidden
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
        $arguments = "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$starter`""
        $taskAction = New-ScheduledTaskAction -Execute $powershell -Argument $arguments -WorkingDirectory $projectRoot
        Register-ScheduledTask -TaskPath '\' -TaskName $taskName -Action $taskAction -Trigger $trigger `
            -Principal $principal -Settings $settings -Description 'Start the private loopback-only Signal Daily editorial dashboard at user sign-in.' | Out-Null
        Write-Output 'Installed a limited-rights, current-user sign-in task. It starts only this project dashboard.'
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
