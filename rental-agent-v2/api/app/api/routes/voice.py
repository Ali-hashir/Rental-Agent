"""WebSocket voice endpoint for real-time voice conversations."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.services.session import session_store
from app.services.voice.pipeline import VoicePipeline

router = APIRouter()
logger = logging.getLogger(__name__)


class VoiceSessionInfo(BaseModel):
    """Voice session information."""
    session_id: str
    status: str


@router.websocket("")
async def voice_websocket(websocket: WebSocket):
    """
    WebSocket endpoint for real-time voice conversations.
    
    Protocol:
    ---------
    Client -> Server:
        - Binary frames: Raw audio (16kHz, 16-bit PCM, mono)
        - JSON messages:
            - {"type": "start", "session_id": "optional"} - Start session
            - {"type": "stop"} - End session gracefully
            - {"type": "interrupt"} - Trigger barge-in manually
    
    Server -> Client:
        - Binary frames: Audio response (mp3)
        - JSON messages:
            - {"type": "session_started", "session_id": "..."}
            - {"type": "transcript", "text": "...", "is_final": bool}
            - {"type": "agent_thinking"} - Agent processing
            - {"type": "agent_speaking", "text": "..."} - Agent response text
            - {"type": "agent_done"} - Agent finished speaking
            - {"type": "interrupted"} - Barge-in detected
            - {"type": "error", "message": "..."}
            - {"type": "session_ended"}
    """
    await websocket.accept()
    
    session_id: Optional[str] = None
    pipeline: Optional[VoicePipeline] = None
    audio_task: Optional[asyncio.Task] = None
    connection_state = {"is_closing": False}
    
    async def send_json(data: dict):
        """Send JSON message to client."""
        if connection_state["is_closing"]:
            return
        try:
            await websocket.send_text(json.dumps(data))
        except Exception as e:
            logger.debug(f"Could not send JSON (connection may be closed): {e}")
    
    async def send_audio(audio_bytes: bytes):
        """Send audio bytes to client."""
        if connection_state["is_closing"]:
            return
        try:
            await websocket.send_bytes(audio_bytes)
        except Exception as e:
            logger.debug(f"Could not send audio (connection may be closed): {e}")
    
    async def handle_pipeline_events():
        """Process events from the voice pipeline."""
        if not pipeline:
            return
            
        async for event in pipeline.events():
            event_type = event.get("type")
            
            if event_type == "transcript_interim":
                await send_json({
                    "type": "transcript",
                    "text": event.get("text", ""),
                    "is_final": False
                })
                
            elif event_type == "transcript_final":
                await send_json({
                    "type": "transcript",
                    "text": event.get("text", ""),
                    "is_final": True
                })
                
            elif event_type == "processing":
                await send_json({"type": "agent_thinking"})
                
            elif event_type == "agent_response":
                await send_json({
                    "type": "agent_speaking",
                    "text": event.get("text", "")
                })
                
            elif event_type == "audio":
                # Send audio chunk to client
                audio_data = event.get("data")
                if audio_data:
                    await send_audio(audio_data)
                    
            elif event_type == "agent_done_speaking":
                await send_json({"type": "agent_done"})
                
            elif event_type in ("interrupted", "barge_in"):
                await send_json({"type": "interrupted"})
                
            elif event_type == "error":
                await send_json({
                    "type": "error",
                    "message": event.get("message", "Unknown error")
                })
                
            elif event_type == "session_ended":
                break
    
    try:
        while True:
            message = await websocket.receive()
            
            if "bytes" in message:
                # Binary audio data from client
                if pipeline:
                    await pipeline.send_audio(message["bytes"])
                    
            elif "text" in message:
                # JSON control message
                try:
                    data = json.loads(message["text"])
                    msg_type = data.get("type")
                    
                    if msg_type == "start":
                        # Start new session or resume existing
                        session_id = data.get("session_id") or str(uuid4())
                        
                        # Get or create session
                        session = session_store.get(session_id)
                        if not session:
                            session = session_store.create(session_id)
                        
                        # Create voice pipeline
                        pipeline = VoicePipeline(session_id=session_id)
                        await pipeline.start()
                        
                        # Start event handler task
                        audio_task = asyncio.create_task(handle_pipeline_events())
                        
                        await send_json({
                            "type": "session_started",
                            "session_id": session_id
                        })
                        
                        logger.info(f"Voice session started: {session_id}")
                        
                    elif msg_type == "stop":
                        # End session gracefully
                        connection_state["is_closing"] = True
                        if pipeline:
                            await pipeline.stop()
                            pipeline = None
                        if audio_task:
                            audio_task.cancel()
                            audio_task = None
                            
                        try:
                            await websocket.send_text(json.dumps({"type": "session_ended"}))
                        except Exception:
                            pass
                        logger.info(f"Voice session ended: {session_id}")
                        break
                        
                    elif msg_type == "interrupt":
                        # Manual interrupt trigger
                        if pipeline:
                            await pipeline.interrupt()
                            
                    elif msg_type == "finalize":
                        # Manual end of speech (push-to-talk mode)
                        if pipeline:
                            await pipeline.finalize_speech()
                            logger.debug("User finished speaking (push-to-talk)")
                            
                except json.JSONDecodeError:
                    await send_json({
                        "type": "error",
                        "message": "Invalid JSON message"
                    })
                    
    except WebSocketDisconnect:
        logger.info(f"Client disconnected: {session_id}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        await send_json({"type": "error", "message": str(e)})
    finally:
        # Cleanup
        if pipeline:
            try:
                await pipeline.stop()
            except Exception:
                pass
        if audio_task:
            audio_task.cancel()
        logger.info(f"Voice session cleanup complete: {session_id}")


@router.get("/sessions/{session_id}", response_model=VoiceSessionInfo)
async def get_session_info(session_id: str):
    """Get information about a voice session."""
    session = session_store.get(session_id)
    if not session:
        return VoiceSessionInfo(session_id=session_id, status="not_found")
    return VoiceSessionInfo(session_id=session_id, status="active")


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a voice session."""
    session_store.delete(session_id)
    return {"status": "success", "message": f"Session {session_id} deleted"}
