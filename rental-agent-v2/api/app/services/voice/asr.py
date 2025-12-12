"""Deepgram streaming ASR service with VAD support."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from enum import Enum
from typing import AsyncGenerator, Callable, Optional

import websockets
from websockets.client import WebSocketClientProtocol

from app.core.config import settings

logger = logging.getLogger(__name__)

DEEPGRAM_WS_URL = "wss://api.deepgram.com/v1/listen"


class ASREventType(str, Enum):
    """Types of ASR events."""
    TRANSCRIPT_INTERIM = "transcript_interim"
    TRANSCRIPT_FINAL = "transcript_final"
    SPEECH_STARTED = "speech_started"
    SPEECH_ENDED = "speech_ended"
    ERROR = "error"
    CLOSED = "closed"


@dataclass
class ASREvent:
    """Event from the ASR service."""
    type: ASREventType
    text: str = ""
    is_final: bool = False
    confidence: float = 0.0
    error: Optional[str] = None


class DeepgramASR:
    """Streaming ASR client using Deepgram's WebSocket API."""
    
    def __init__(
        self,
        on_event: Optional[Callable[[ASREvent], None]] = None,
        language: str = "en-US",
        sample_rate: int = 16000,
    ):
        self.on_event = on_event
        self.language = language
        self.sample_rate = sample_rate
        self._ws: Optional[WebSocketClientProtocol] = None
        self._running = False
        self._receive_task: Optional[asyncio.Task] = None
        
    @property
    def is_connected(self) -> bool:
        return self._ws is not None and self._running
        
    async def connect(self) -> None:
        """Establish WebSocket connection to Deepgram."""
        if self._ws is not None:
            return
            
        params = {
            "model": "nova-2",
            "language": self.language,
            "encoding": "linear16",
            "sample_rate": str(self.sample_rate),
            "channels": "1",
            "punctuate": "true",
            "interim_results": "true",
            "endpointing": "1200",  # 1.2 seconds of silence before considering speech ended
            "vad_events": "true",  # Enable VAD events for barge-in
            "smart_format": "true",
            "utterance_end_ms": "1500",  # 1.5 second buffer before finalizing utterance
        }
        
        query_string = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{DEEPGRAM_WS_URL}?{query_string}"
        
        headers = [
            ("Authorization", f"Token {settings.deepgram_api_key}"),
        ]
        
        try:
            self._ws = await websockets.connect(
                url,
                additional_headers=headers,
                ping_interval=20,
                ping_timeout=10,
            )
            self._running = True
            self._receive_task = asyncio.create_task(self._receive_loop())
            logger.info("Connected to Deepgram ASR")
        except Exception as e:
            logger.error(f"Failed to connect to Deepgram: {e}")
            raise
            
    async def disconnect(self) -> None:
        """Close the WebSocket connection."""
        self._running = False
        
        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except (asyncio.CancelledError, Exception):
                pass
            self._receive_task = None
            
        if self._ws:
            try:
                # Send close message to Deepgram
                if not self._ws.closed:
                    await self._ws.send(json.dumps({"type": "CloseStream"}))
                    await self._ws.close()
            except Exception as e:
                logger.debug(f"Error closing Deepgram connection: {e}")
            finally:
                self._ws = None
                
        logger.info("Disconnected from Deepgram ASR")
        
    async def send_audio(self, audio_bytes: bytes) -> None:
        """Send audio data to Deepgram for transcription."""
        if not self._ws or not self._running:
            return  # Silently ignore if not connected
            
        try:
            await self._ws.send(audio_bytes)
        except Exception as e:
            logger.error(f"Error sending audio to Deepgram: {e}")
            
    async def finalize_speech(self) -> None:
        """Signal end of speech manually (for push-to-talk mode)."""
        if not self._ws or not self._running:
            return
            
        try:
            # Send finalize message to get final transcript
            await self._ws.send(json.dumps({"type": "Finalize"}))
            logger.debug("Sent Finalize signal to Deepgram")
        except Exception as e:
            logger.error(f"Error sending finalize to Deepgram: {e}")
            
    async def _receive_loop(self) -> None:
        """Receive and process messages from Deepgram."""
        if not self._ws:
            return
            
        try:
            async for message in self._ws:
                if not self._running:
                    break
                    
                try:
                    data = json.loads(message)
                    await self._handle_message(data)
                except json.JSONDecodeError as e:
                    logger.warning(f"Invalid JSON from Deepgram: {e}")
                    
        except websockets.ConnectionClosed as e:
            logger.info(f"Deepgram connection closed: {e}")
        except Exception as e:
            logger.error(f"Error in Deepgram receive loop: {e}")
        finally:
            await self._emit_event(ASREvent(type=ASREventType.CLOSED))
            
    async def _handle_message(self, data: dict) -> None:
        """Handle a message from Deepgram."""
        msg_type = data.get("type", "")
        
        if msg_type == "Results":
            await self._handle_results(data)
        elif msg_type == "SpeechStarted":
            await self._emit_event(ASREvent(type=ASREventType.SPEECH_STARTED))
        elif msg_type == "UtteranceEnd":
            await self._emit_event(ASREvent(type=ASREventType.SPEECH_ENDED))
        elif msg_type == "Metadata":
            logger.debug(f"Deepgram metadata: {data}")
        elif msg_type == "Error":
            error_msg = data.get("description", "Unknown error")
            logger.error(f"Deepgram error: {error_msg}")
            await self._emit_event(ASREvent(
                type=ASREventType.ERROR,
                error=error_msg,
            ))
            
    async def _handle_results(self, data: dict) -> None:
        """Handle transcription results from Deepgram."""
        channel = data.get("channel", {})
        alternatives = channel.get("alternatives", [])
        
        if not alternatives:
            return
            
        best = alternatives[0]
        transcript = best.get("transcript", "").strip()
        confidence = best.get("confidence", 0.0)
        is_final = data.get("is_final", False)
        
        if not transcript:
            return
            
        event_type = ASREventType.TRANSCRIPT_FINAL if is_final else ASREventType.TRANSCRIPT_INTERIM
        
        await self._emit_event(ASREvent(
            type=event_type,
            text=transcript,
            is_final=is_final,
            confidence=confidence,
        ))
        
    async def _emit_event(self, event: ASREvent) -> None:
        """Emit an event to the callback."""
        if self.on_event:
            try:
                if asyncio.iscoroutinefunction(self.on_event):
                    await self.on_event(event)
                else:
                    self.on_event(event)
            except Exception as e:
                logger.error(f"Error in ASR event handler: {e}")


async def create_asr_stream(
    on_event: Callable[[ASREvent], None],
    language: str = "en-US",
    sample_rate: int = 16000,
) -> DeepgramASR:
    """Create and connect a new ASR stream."""
    asr = DeepgramASR(
        on_event=on_event,
        language=language,
        sample_rate=sample_rate,
    )
    await asr.connect()
    return asr
