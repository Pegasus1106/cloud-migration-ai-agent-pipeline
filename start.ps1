# One-command launcher for Windows (PowerShell):  .\start.ps1          -> Streamlit analyst console
#                                                  .\start.ps1 -Web     -> web app + API on http://localhost:8000
#                                                  .\start.ps1 -Cli     -> terminal run on D1
#                                                  .\start.ps1 -Check   -> test the configured LLM provider
param([switch]$Cli, [switch]$Check, [switch]$Web, [string]$Provider = "")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:PYTHONUTF8 = "1"
if (-not (Test-Path "venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment..."
    python -m venv venv
    & venv\Scripts\python.exe -m pip install --upgrade pip -q
    & venv\Scripts\python.exe -m pip install -r requirements.txt
}
if (-not (Test-Path ".env")) { Copy-Item .env.example .env; Write-Host "Created .env from .env.example - add your API key(s)." }
$py = "venv\Scripts\python.exe"
$prov = @(); if ($Provider) { $prov = @("--provider", $Provider) }
if ($Web) { Start-Process "http://localhost:8000"; & $py -m uvicorn web.server:app --host 127.0.0.1 --port 8000; exit $LASTEXITCODE }
if ($Check) { & $py run_p1.py --check-llm @prov; exit $LASTEXITCODE }
if ($Cli) {
    & $py run_p1.py --dataset data/sample.csv @prov --yes `
        --request "Keep each wave under 2.5 TB, move the CRM app early, and start with a pilot wave"
    exit $LASTEXITCODE
}
& $py -m streamlit run app.py
