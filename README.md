# LexDraft — AI Legal Document Generation Platform
## Backend System (Python + FastAPI)

LexDraft is a FastAPI backend prototype for conversational legal-document drafting. It collects information field by field and fills configured Jinja2 templates for wills and NDAs. The project explores structured drafting instead of asking an LLM to write an entire legal document.

**Not legal advice.** Generated documents and extracted values require review by a qualified professional. Assess privacy and security before using sensitive information.

## Implemented workflow and stack

A client starts a session and answers questions via the API. The conversation engine applies validation and guardrails; Groq's OpenAI-compatible API is used for field extraction and clarification. Jinja2 renders collected values; sessions are stored in memory.

Stack: Python, FastAPI, Pydantic, Uvicorn, Jinja2, OpenAI Python client and pytest. The client selects `llama-3.3-70b-versatile` at temperature 0. Availability and identical outputs are not guaranteed.

---

## ⚠️ Python Version Requirement

Python 3.12 is recommended by the original setup guide. The requirements file also mentions Python 3.11 compatibility. Python 3.14 compatibility has not been verified; the pinned Pydantic range may have wheel/build constraints.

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


### 2. Set your API key (PowerShell syntax — NOT `export`)

```powershell
$env:GROQ_API_KEY = "YOUR_GROQ_API_KEY"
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
.\run.ps1 -ApiKey "YOUR_GROQ_API_KEY"

# Run tests (API key requirement unverified):
.\test.ps1
```

---

## Run Tests (API key requirement unverified)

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
│   │   ├── llm_client.py          # Groq OpenAI-compatible client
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
| Template-slot filling (not free-form LLM) | Restricts output to template slots; errors remain possible |
| State machine conversation | Structured field-by-field collection |
| Guardrails as a decoupled service | Easy to test, extend, and replace independently |
| LLM for extraction and clarification | Limits model calls to these tasks |
| temperature=0 | Reduces sampling variability; identical outputs are not guaranteed |


## Limitations and possible improvements

Sessions are in memory and can be lost on restart. The development CORS configuration allows all origins. Review authentication, access controls, data retention and deployment security before real use.

User answers sent for extraction or clarification leave the application for Groq. Model output, guardrails, legal suitability and provider availability are not guaranteed. Tests exist, but their current results and the no-key claim have not been verified here.

Dependabot reports unresolved dependency alerts on the repository; assess compatible upgrades and run tests before deployment. Possible future work includes durable session storage, stronger access controls, dependency remediation and legal-domain evaluation. These are suggestions, not implemented features.

## Getting the repository and other platforms

Clone with `git clone https://github.com/Ashutosh-Gadhave/LexDraft-AI-Legal-Document-Platform.git` and enter the repository directory before following the Windows quickstart.

On Linux/macOS, from the repository root, create a virtual environment with `python3.12 -m venv .venv`, activate it with `source .venv/bin/activate`, and install with `python -m pip install -r requirements.txt`.

Set `GROQ_API_KEY` in the shell, for example `export GROQ_API_KEY="YOUR_GROQ_API_KEY"`, then run `python -m uvicorn app.main:app --reload --port 8000` and open `http://localhost:8000/docs`. These cross-platform steps have not been tested here. Never commit a real key.
