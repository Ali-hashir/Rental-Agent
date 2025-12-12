"""Text-based chat endpoint for testing LLM without voice."""

from __future__ import annotations

import logging
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db.session import AsyncSessionLocal
from app.services.session import session_store
from app.services.agent.llm import get_agent

router = APIRouter()
logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    """Request body for chat endpoint."""
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    """Response body for chat endpoint."""
    response: str
    session_id: str


@router.post("", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Send a text message to the agent and get a response.
    
    This endpoint is useful for testing the LLM flow without voice.
    """
    session_id = request.session_id or str(uuid4())
    
    # Get or create session context
    context = session_store.get_or_create(session_id)
    
    agent = get_agent()
    
    try:
        async with AsyncSessionLocal() as db:
            response = await agent.process_message(
                request.message,
                context,
                db,
            )
        
        logger.info(f"Chat response for session {session_id}: {response[:100]}...")
        
        return ChatResponse(
            response=response,
            session_id=session_id,
        )
        
    except Exception as e:
        logger.error(f"Chat error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/greeting")
async def get_greeting():
    """Get the agent's greeting message."""
    agent = get_agent()
    
    try:
        greeting = await agent.generate_greeting()
        return {"greeting": greeting}
    except Exception as e:
        logger.error(f"Greeting error: {e}")
        return {"greeting": "Hello! How can I help you find a rental property today?"}
