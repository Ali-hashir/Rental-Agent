"""Session management for voice conversations."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Dict, Optional

from app.core.config import settings
from app.services.agent.llm import ConversationContext

logger = logging.getLogger(__name__)


@dataclass
class SessionEntry:
    """A session entry with TTL tracking."""
    context: ConversationContext
    created_at: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    
    def touch(self) -> None:
        """Update last activity time."""
        self.last_activity = time.time()
        
    def is_expired(self, ttl_seconds: int) -> bool:
        """Check if the session has expired."""
        return time.time() - self.last_activity > ttl_seconds


class SessionStore:
    """In-memory session store with TTL eviction."""
    
    def __init__(self, ttl_seconds: Optional[int] = None):
        self.ttl_seconds = ttl_seconds or settings.session_ttl_seconds
        self._sessions: Dict[str, SessionEntry] = {}
        self._cleanup_task: Optional[asyncio.Task] = None
        
    async def start(self) -> None:
        """Start the background cleanup task."""
        if self._cleanup_task is None:
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            logger.info("Session store cleanup task started")
            
    async def stop(self) -> None:
        """Stop the background cleanup task."""
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            self._cleanup_task = None
            logger.info("Session store cleanup task stopped")
    
    def get(self, session_id: str) -> Optional[ConversationContext]:
        """Get a session's conversation context."""
        entry = self._sessions.get(session_id)
        if entry is None:
            return None
        if entry.is_expired(self.ttl_seconds):
            del self._sessions[session_id]
            return None
        entry.touch()
        return entry.context
        
    def create(self, session_id: str) -> ConversationContext:
        """Create a new session."""
        context = ConversationContext(session_id=session_id)
        self._sessions[session_id] = SessionEntry(context=context)
        logger.info(f"Created session: {session_id}")
        return context
        
    def get_or_create(self, session_id: str) -> ConversationContext:
        """Get an existing session or create a new one."""
        context = self.get(session_id)
        if context is None:
            context = self.create(session_id)
        return context
        
    def delete(self, session_id: str) -> None:
        """Delete a session."""
        if session_id in self._sessions:
            del self._sessions[session_id]
            logger.info(f"Deleted session: {session_id}")
            
    def touch(self, session_id: str) -> None:
        """Update session activity timestamp."""
        entry = self._sessions.get(session_id)
        if entry:
            entry.touch()
            
    async def _cleanup_loop(self) -> None:
        """Periodically clean up expired sessions."""
        while True:
            try:
                await asyncio.sleep(60)  # Check every minute
                self._evict_expired()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in session cleanup: {e}")
                
    def _evict_expired(self) -> None:
        """Remove expired sessions."""
        now = time.time()
        expired = [
            sid for sid, entry in self._sessions.items()
            if entry.is_expired(self.ttl_seconds)
        ]
        for sid in expired:
            del self._sessions[sid]
            logger.debug(f"Evicted expired session: {sid}")
        if expired:
            logger.info(f"Evicted {len(expired)} expired sessions")


# Global session store instance
session_store = SessionStore()
