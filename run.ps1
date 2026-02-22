# run.ps1 — Start the LexDraft API server
# Usage: .\run.ps1 -ApiKey "gsk_your_groq_key_here"

param(
    [string]$ApiKey = ""
)

if ($ApiKey) {
    $env:GROQ_API_KEY = $ApiKey
}

if (-not $env:GROQ_API_KEY) {
    Write-Host ""
    Write-Host "❌ No GROQ_API_KEY found." -ForegroundColor Red
    Write-Host "   Get a free key at: https://console.groq.com" -ForegroundColor Yellow
    Write-Host "   Then run: .\run.ps1 -ApiKey `"gsk_your_key_here`"" -ForegroundColor Yellow
    exit 1
}

if (Test-Path ".\.venv\Scripts\Activate.ps1") {
    & .\.venv\Scripts\Activate.ps1
}

Write-Host ""
Write-Host "Starting LexDraft API (powered by Groq)..." -ForegroundColor Cyan
Write-Host "Swagger UI → http://localhost:8000/docs" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop." -ForegroundColor Gray
Write-Host ""

python -m uvicorn app.main:app --reload --port 8000
