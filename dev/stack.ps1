# Starts the local dev stack on Windows, as dev/stack.sh does on a Mac or Linux:
# LiveKit (4070, media 4071), the lecturer agent, and the web app (4072) if it is
# installed. Ctrl-C stops all of them.
#
#   powershell -ExecutionPolicy Bypass -File dev\stack.ps1
#   powershell -ExecutionPolicy Bypass -File dev\stack.ps1 -NoWeb
#   powershell -ExecutionPolicy Bypass -File dev\stack.ps1 -NoLiveKit
#
# -NoLiveKit: the lecturer and the web app use the server in their .env.local
# files, such as LiveKit Cloud.
param([switch]$NoWeb, [switch]$NoLiveKit)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

$python = Join-Path $root 'agent\.venv\Scripts\python.exe'
$next = Join-Path $root 'web\node_modules\next\dist\bin\next'
if (-not (Test-Path $python)) { throw 'The lecturer is not installed: run "uv sync" in agent\ first.' }
$web = (-not $NoWeb) -and (Test-Path $next)

$ports = @()
if (-not $NoLiveKit) { $ports += 4070, 4071 }
if ($web) { $ports += 4072 }
foreach ($port in $ports) {
    $used = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
    if ($used) { throw "Port $port is already in use (process $($used[0].OwningProcess)). Is the stack already running?" }
}

# So that logs can have any character in them, even when they are sent to a file.
$env:PYTHONUTF8 = '1'
# Lessons are looked for in lessons\, then in the test lessons the checks use.
# Folders are separated by ; on Windows, where paths have a : in them.
if (-not $env:CH_LESSONS_DIR) {
    $env:CH_LESSONS_DIR = (Join-Path $root 'lessons') + ';' + (Join-Path $root 'dev\checks\lessons')
}

$started = @()
try {
    if (-not $NoLiveKit) {
        $started += Start-Process livekit-server -PassThru -NoNewWindow -WorkingDirectory $root `
            -ArgumentList '--dev', '--bind', '127.0.0.1', '--config', 'dev/livekit.yaml'
        $up = $false
        foreach ($try in 1..50) {
            try {
                Invoke-WebRequest 'http://127.0.0.1:4070' -UseBasicParsing -TimeoutSec 2 | Out-Null
                $up = $true
                break
            } catch { Start-Sleep -Milliseconds 200 }
        }
        if (-not $up) { throw 'LiveKit did not start.' }
    }

    $started += Start-Process $python -PassThru -NoNewWindow -WorkingDirectory (Join-Path $root 'agent') `
        -ArgumentList '-m', 'lecturer.agent', 'dev', '--no-reload'

    if ($web) {
        # Open rooms (any room name, the lesson from the link): this is a development
        # stack. Listening on this machine only. Next is run by node itself, not pnpm,
        # so that Ctrl-C does not stop at a "Terminate batch job?" question.
        $env:CH_OPEN_ROOMS = '1'
        $started += Start-Process node -PassThru -NoNewWindow -WorkingDirectory (Join-Path $root 'web') `
            -ArgumentList 'node_modules/next/dist/bin/next', 'dev', '--port', '4072', '--hostname', '127.0.0.1'
    }

    $where = 'LiveKit ws://127.0.0.1:4070, lecturer agent'
    if ($NoLiveKit) { $where = 'LiveKit from .env.local, lecturer agent' }
    if ($web) { $where += ', web http://localhost:4072' }
    Write-Host "[stack] $where (Ctrl-C to stop)"
    while (-not ($started | Where-Object { $_.HasExited })) { Start-Sleep -Seconds 1 }
    Write-Host '[stack] one of the servers stopped, so the rest are being stopped too'
} finally {
    Remove-Item Env:CH_OPEN_ROOMS -ErrorAction SilentlyContinue
    foreach ($p in $started) {
        # With /T, the processes each one started are stopped as well.
        if (-not $p.HasExited) { cmd /c "taskkill /PID $($p.Id) /T /F >nul 2>&1" }
    }
}
