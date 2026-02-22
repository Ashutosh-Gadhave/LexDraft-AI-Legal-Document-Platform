"""
routers/document.py

POST /sessions/{session_id}/generate  → Generate the document
GET  /sessions/{session_id}/document  → Retrieve the generated document
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse

from app.models.session import GenerateDocumentResponse, SessionStatus
from app.services.config_loader import ConfigLoader, get_config_loader
from app.services.document_generator import DocumentGenerator
from app.services.session_store import SessionStore, get_session_store
from app.services.template_engine import get_template_engine, TemplateEngine

router = APIRouter(tags=["Document"])


@router.post(
    "/sessions/{session_id}/generate",
    response_model=GenerateDocumentResponse,
    summary="Generate the legal document",
    description=(
        "Triggers document generation for a completed session. "
        "Renders the Jinja2 template with collected data and runs post-generation validation. "
        "Session must be in COMPLETE status."
    ),
)
async def generate_document(
    session_id: str,
    config_loader: ConfigLoader = Depends(get_config_loader),
    store: SessionStore = Depends(get_session_store),
    template_engine: TemplateEngine = Depends(get_template_engine),
) -> GenerateDocumentResponse:

    session = await store.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")

    if session.status == SessionStatus.DOCUMENT_GENERATED:
        # Idempotent: return already-generated doc
        return GenerateDocumentResponse(
            session_id=session.id,
            doc_type=session.doc_type,
            document_text=session.generated_document or "",
            validation_passed=True,
            validation_notes=["Document was previously generated."],
            generated_at=session.updated_at,
        )

    if session.status != SessionStatus.COMPLETE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Session is not ready for document generation. "
                f"Status: {session.status.value}. "
                "Complete the conversation first."
            ),
        )

    config = config_loader.get(session.doc_type)
    generator = DocumentGenerator(template_engine)
    result = generator.generate(session, config)

    if not result.success:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Document generation failed: {result.error}",
        )

    # Persist the generated document
    session.generated_document = result.document_text
    session.status = SessionStatus.DOCUMENT_GENERATED
    await store.save(session)

    return GenerateDocumentResponse(
        session_id=session.id,
        doc_type=session.doc_type,
        document_text=result.document_text or "",
        validation_passed=result.validation_passed,
        validation_notes=result.validation_notes,
        generated_at=result.generated_at,
    )


@router.get(
    "/sessions/{session_id}/document",
    response_class=PlainTextResponse,
    summary="Retrieve the generated document as plain text",
)
async def get_document(
    session_id: str,
    store: SessionStore = Depends(get_session_store),
) -> str:
    session = await store.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")

    if session.status != SessionStatus.DOCUMENT_GENERATED or not session.generated_document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No document has been generated for this session yet.",
        )

    return session.generated_document
