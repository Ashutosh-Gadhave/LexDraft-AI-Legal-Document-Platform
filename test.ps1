# test.ps1 — Run the LexDraft test suite (no API key needed)

if (Test-Path ".\.venv\Scripts\Activate.ps1") {
    & .\.venv\Scripts\Activate.ps1
}

Write-Host ""
Write-Host "Running LexDraft tests (no API key required)..." -ForegroundColor Cyan
Write-Host ""

python -m pytest tests/ -v
