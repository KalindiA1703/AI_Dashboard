param(
    [switch]$Rebuild,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$VenvPython = Join-Path $BackendDir "venv\Scripts\python.exe"
$DistIndex = Join-Path $FrontendDir "dist\index.html"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Backend virtual environment not found at: $VenvPython"
    exit 1
}

if ($Rebuild -or -not (Test-Path $DistIndex)) {
    Write-Host "Building frontend production bundle..." -ForegroundColor Cyan
    Push-Location $FrontendDir
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) {
            throw "Frontend build failed with exit code $LASTEXITCODE"
        }
    }
    finally {
        Pop-Location
    }
}

$BindHost = "127.0.0.1"
$Port = "8002"
$Url = "http://${BindHost}:${Port}/"

Write-Host "Starting Personal AI Data Analyst V4 (Production Mode) at $Url" -ForegroundColor Green

if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($TargetUrl)
        Start-Sleep -Seconds 2
        Start-Process $TargetUrl
    } -ArgumentList $Url | Out-Null
}

& $VenvPython -m uvicorn app.main:app --host $BindHost --port $Port --app-dir $BackendDir
