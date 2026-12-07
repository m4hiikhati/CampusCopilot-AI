$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot "venv\Scripts\python.exe"
if (-not (Test-Path $python)) { throw "Activate or create the existing venv first." }
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw "Node.js LTS is required. Install it from https://nodejs.org/ and reopen the terminal." }
& $python -m pip install -r requirements-portfolio.txt
if ($LASTEXITCODE -ne 0) { throw "Python dependency installation failed." }
Push-Location frontend
try {
    & npm.cmd install --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed." }
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed." }
} finally { Pop-Location }
Write-Host "Open http://127.0.0.1:8000 in your browser."
& $python -m uvicorn portfolio.server:app --host 127.0.0.1 --port 8000
