"""
services/session_store.py

In-memory session store for V1.
In production, replace with Redis or a database-backed store.

The store is intentionally a simple dict protected by an asyncio lock.
The interface is clean enough to be swapped out without touching routers.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from app.models.session import Session


class SessionStore:
    """Thread-safe in-memory store for Session objects."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = asyncio.Lock()

    async def create(self, session: Session) -> Session:
        async with self._lock:
            self._sessions[session.id] = session
        return session

    async def get(self, session_id: str) -> Optional[Session]:
        return self._sessions.get(session_id)

    async def save(self, session: Session) -> None:
        async with self._lock:
            self._sessions[session.id] = session

    async def delete(self, session_id: str) -> bool:
        async with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
                return True
        return False

    async def list_all(self) -> list[str]:
        return list(self._sessions.keys())


# Singleton
_store: Optional[SessionStore] = None

def get_session_store() -> SessionStore:
    global _store
    if _store is None:
        _store = SessionStore()
    return _store
