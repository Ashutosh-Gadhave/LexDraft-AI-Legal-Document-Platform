"""
main.py — LexDraft API entry point

Run with:
    uvicorn app.main:app --reload --port 8000

Then visit:
    http://localhost:8000/docs     ← Swagger UI
    http://localhost:8000/redoc    ← ReDoc
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.routers import conversation, document, session


# ─────────────────────────────────────────────
# Lifespan (startup/shutdown)
# ─────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: pre-warm singletons
    from app.services.config_loader import get_config_loader
    from app.services.session_store import get_session_store
    from app.services.template_engine import get_template_engine

    loader = get_config_loader()
    available = loader.list_available()
    print(f"\n{'='*55}")
    print(f"  LexDraft API — starting up")
    print(f"  Loaded document types: {[d['doc_type'] for d in available]}")
    print(f"{'='*55}\n")

    get_session_store()
    get_template_engine()

    yield

    # Shutdown
    print("\nLexDraft API — shutting down.\n")


# ─────────────────────────────────────────────
# App
# ─────────────────────────────────────────────

app = FastAPI(
    title="LexDraft — AI Legal Document Platform",
    description="""
## Overview
LexDraft is a config-driven, conversational legal document generation platform.

## Key Design Principles
- **Template-slot filling** (not free-form LLM generation) — eliminates hallucination of legal clauses
- **Config-driven document types** — new documents require only a JSON config + Jinja2 template
- **Layered guardrails** — injection detection, advice deflection, vagueness handling, contradiction flagging
- **Reproducible outputs** — LLM temperature=0, deterministic template rendering

## Adding a New Document Type
1. Create `app/config/<doc_type>.json`
2. Create `app/templates/<doc_type>.j2`
3. Restart the server

No Python code changes required.

## Typical API Flow
```
POST /sessions                          → Start session, get first question
POST /sessions/{id}/message             → Answer questions (repeat until complete)
POST /sessions/{id}/generate            → Generate the document
GET  /sessions/{id}/document            → Download plain text document
```
    """,
    version="1.0.0",
    lifespan=lifespan,
)

# ─────────────────────────────────────────────
# CORS (allow all origins in dev)
# ─────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────
# Routers
# ─────────────────────────────────────────────

app.include_router(session.router)
app.include_router(conversation.router)
app.include_router(document.router)


# ─────────────────────────────────────────────
# Health check
# ─────────────────────────────────────────────

@app.get("/health", tags=["System"])
async def health_check():
    from app.services.config_loader import get_config_loader
    loader = get_config_loader()
    return {
        "status": "ok",
        "version": "1.0.0",
        "available_doc_types": [d["doc_type"] for d in loader.list_available()],
    }


@app.get("/", tags=["System"])
async def root():
    return JSONResponse({
        "service": "LexDraft API",
        "docs": "/docs",
        "health": "/health",
        "doc_types": "/doc-types",
    })
