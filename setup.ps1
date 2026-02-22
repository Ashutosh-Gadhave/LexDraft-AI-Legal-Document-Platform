# setup.ps1 — LexDraft Windows Setup Script
# Run this in PowerShell from the lexdraft\ directory
# Right-click PowerShell → "Run as Administrator" if you hit permission errors

# ── Step 1: Check Python version ──────────────────────────────────────────────
Write-Host "`n[1/5] Checking Python version..." -ForegroundColor Cyan
$pyVersion = python --version 2>&1
Write-Host "Found: $pyVersion"

if ($pyVersion -match "3\.14") {
    Write-Host ""
    Write-Host "⚠️  WARNING: Python 3.14 detected!" -ForegroundColor Yellow
    Write-Host "   pydantic-core does not yet have a pre-built wheel for Python 3.14."
    Write-Host "   Please install Python 3.12 from: https://www.python.org/downloads/release/python-3128/"
    Write-Host "   Then re-run this script."
    Write-Host ""
    exit 1
}

# ── Step 2: Create virtual environment ────────────────────────────────────────
Write-Host "`n[2/5] Creating virtual environment (.venv)..." -ForegroundColor Cyan
python -m venv .venv

# ── Step 3: Activate venv ─────────────────────────────────────────────────────
Write-Host "`n[3/5] Activating virtual environment..." -ForegroundColor Cyan
& .\.venv\Scripts\Activate.ps1

# ── Step 4: Install dependencies ──────────────────────────────────────────────
Write-Host "`n[4/5] Installing dependencies..." -ForegroundColor Cyan
pip install --upgrade pip
pip install -r requirements.txt

# ── Step 5: Check for API key ─────────────────────────────────────────────────
Write-Host "`n[5/5] Checking for ANTHROPIC_API_KEY..." -ForegroundColor Cyan
if (-not $env:ANTHROPIC_API_KEY) {
    Write-Host ""
    Write-Host "⚠️  ANTHROPIC_API_KEY is not set." -ForegroundColor Yellow
    Write-Host "   Set it now in this session with:"
    Write-Host '   $env:ANTHROPIC_API_KEY = "sk-ant-your-key-here"' -ForegroundColor Green
    Write-Host ""
    Write-Host "   Or set it permanently (User level):"
    Write-Host '   [System.Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY","sk-ant-your-key","User")' -ForegroundColor Green
    Write-Host ""
} else {
    Write-Host "✓ ANTHROPIC_API_KEY is set." -ForegroundColor Green
}

Write-Host ""
Write-Host "═══════════════════════════════════════════" -ForegroundColor Green
Write-Host "  Setup complete! To start the server:" -ForegroundColor Green
Write-Host ""
Write-Host '  $env:ANTHROPIC_API_KEY = "sk-ant-your-key-here"' -ForegroundColor White
Write-Host "  python -m uvicorn app.main:app --reload --port 8000" -ForegroundColor White
Write-Host ""
Write-Host "  Then open: http://localhost:8000/docs" -ForegroundColor White
Write-Host "═══════════════════════════════════════════" -ForegroundColor Green
