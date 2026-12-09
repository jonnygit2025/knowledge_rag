# Weekly radar run, meant for Windows Task Scheduler (Monday 07:00).
#
# 1. builds last week's digest inside the worker container (events, explanations, Markdown);
# 2. commits and pushes only the radar/ folder, so the e-mail links already work;
# 3. sends the e-mail (once per recipient and week).
#
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\weekly-radar.ps1 [-Week 2026-W49] [-NoEmail]

param(
    [string]$Week = "",
    [switch]$NoEmail
)

$ErrorActionPreference = "Stop"

function Test-DockerEngine {
    # In Windows PowerShell 5.1 stderr of a native command can stop the script under "Stop".
    $ErrorActionPreference = "Continue"
    try {
        docker info *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$log = Join-Path $repo "data\weekly-radar.log"
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
Start-Transcript -Path $log -Append | Out-Null

try {
    $weekArgs = @()
    if ($Week) { $weekArgs = @("--week", $Week) }

    # At 07:00 Docker Desktop may not be running yet: start it and wait for the engine.
    if (-not (Test-DockerEngine)) {
        $desktop = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
        if (Test-Path $desktop) { Start-Process $desktop }
        $deadline = (Get-Date).AddMinutes(3)
        do {
            Start-Sleep -Seconds 10
            $ready = Test-DockerEngine
        } while (-not $ready -and (Get-Date) -lt $deadline)
        if (-not $ready) { throw "Docker non risponde dopo 3 minuti" }
    }

    docker compose up -d
    if ($LASTEXITCODE -ne 0) { throw "docker compose up failed" }

    docker compose exec -T worker knowledge-rag digest @weekArgs
    if ($LASTEXITCODE -ne 0) { throw "digest failed" }

    git add -- radar
    git diff --cached --quiet -- radar
    if ($LASTEXITCODE -ne 0) {
        $label = if ($Week) { $Week } else { "settimana precedente" }
        git commit -m "docs(radar): digest $label" -- radar
        if ($LASTEXITCODE -ne 0) { throw "git commit failed" }
        git push origin HEAD
        if ($LASTEXITCODE -ne 0) { throw "git push failed" }
    } else {
        Write-Output "Nessuna modifica nel radar da committare."
    }

    if (-not $NoEmail) {
        docker compose exec -T worker knowledge-rag send-digest @weekArgs
        if ($LASTEXITCODE -ne 0) { throw "send-digest failed" }
    }
    Write-Output "Radar settimanale completato."
}
finally {
    Stop-Transcript | Out-Null
}
