# LexDraft — AI Legal Document Generation Platform
## Backend System (Python + FastAPI)

---

## ⚠️ Python Version Requirement

**You must use Python 3.12.** Python 3.14 is not supported yet because
`pydantic-core` does not have a pre-built wheel for it and requires Rust to compile.

Download Python 3.12: https://www.python.org/downloads/release/python-3128/

During install, check **"Add Python to PATH"**.

---

## Quickstart (Windows PowerShell)

### 1. Install dependencies

```powershell
# In the lexdraft\ folder:
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> If you see an error about running scripts being disabled, run:
> `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`

### 2. Set your API key (PowerShell syntax — NOT `export`)

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-your-key-here"
```

To set it permanently so you don't have to do this every session:
```powershell
[System.Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", "sk-ant-your-key-here", "User")
```

### 3. Start the server

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

### 4. Open the API docs

```
http://localhost:8000/docs
```

---

## One-command setup (using the included scripts)

```powershell
# Full setup (first time):
.\setup.ps1

# Start server:
.\run.ps1 -ApiKey "sk-ant-your-key-here"

# Run tests (no API key needed):
.\test.ps1
```

---

## Run Tests (no API key needed)

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest tests/ -v
```

---

## Project Structure

```
lexdraft/
├── setup.ps1                      ← Windows: first-time setup
├── run.ps1                        ← Windows: start the server
├── test.ps1                       ← Windows: run tests
├── requirements.txt
├── app/
│   ├── main.py                    # FastAPI entry point → /docs
│   ├── config/
│   │   ├── will.json              # Will document config
│   │   └── nda.json               # NDA config (add more here — no code changes)
│   ├── models/
│   │   └── session.py             # All Pydantic schemas
│   ├── routers/
│   │   ├── session.py             # POST /sessions, GET /sessions/{id}
│   │   ├── conversation.py        # POST /sessions/{id}/message
│   │   └── document.py            # POST /sessions/{id}/generate
│   ├── services/
│   │   ├── config_loader.py       # Loads JSON doc type configs
│   │   ├── conversation.py        # State machine conversation engine
│   │   ├── guardrails.py          # All input/output validation
│   │   ├── llm_client.py          # Anthropic Claude wrapper
│   │   ├── template_engine.py     # Jinja2 slot filler
│   │   ├── document_generator.py  # Orchestrates generation
│   │   └── session_store.py       # In-memory session persistence
│   └── templates/
│       ├── will.j2                # Will legal template
│       └── nda.j2                 # NDA legal template
└── tests/
    ├── test_guardrails.py         # 20+ guardrail unit tests
    ├── test_conversation.py       # State machine tests
    └── test_document_generator.py # Template + validation tests
```

---

## API Flow

```
POST /sessions                     → Start session, pick doc type, get first question
POST /sessions/{id}/message        → Answer questions (repeat until complete)
POST /sessions/{id}/generate       → Generate the document
GET  /sessions/{id}/document       → Download plain text document
GET  /doc-types                    → List available document types
GET  /health                       → Health check
```

---

## Adding a New Document Type (zero code changes)

1. Create `app/config/employment_contract.json`
2. Create `app/templates/employment_contract.j2`
3. Restart server

**That's it.**

---

## Architecture Decisions

| Decision | Rationale |
|---|---|
| Config-driven doc types | New doc = new JSON + Jinja2 template. Zero Python changes. |
| Template-slot filling (not free-form LLM) | Eliminates hallucination of legal clauses |
| State machine conversation | Reproducible, auditable, field-by-field collection |
| Guardrails as a decoupled service | Easy to test, extend, and replace independently |
| LLM only for extraction + clarification | Minimal LLM surface area = fewer failure modes |
| temperature=0 | Reproducible outputs every time |
