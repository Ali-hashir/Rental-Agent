"""ElevenLabs streaming TTS service with barge-in support."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from enum import Enum
from typing import AsyncGenerator, Callable, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

ELEVENLABS_API_URL = "https://api.elevenlabs.io/v1"


class TTSEventType(str, Enum):
    """Types of TTS events."""
    AUDIO_CHUNK = "audio_chunk"
    GENERATION_STARTED = "generation_started"
    GENERATION_COMPLETE = "generation_complete"
    GENERATION_CANCELLED = "generation_cancelled"
    ERROR = "error"


@dataclass
class TTSEvent:
    """Event from the TTS service."""
    type: TTSEventType
    audio: Optional[bytes] = None
    error: Optional[str] = None


class ElevenLabsTTS:
    """Streaming TTS client using ElevenLabs API."""
    
    def __init__(
        self,
        voice_id: Optional[str] = None,
        model_id: Optional[str] = None,
    ):
        self.voice_id = voice_id or settings.elevenlabs_voice_id
        self.model_id = model_id or settings.elevenlabs_model_id
        self._cancelled = False
        self._current_task: Optional[asyncio.Task] = None
        
    async def synthesize_stream(
        self,
        text: str,
        on_event: Optional[Callable[[TTSEvent], None]] = None,
    ) -> AsyncGenerator[bytes, None]:
        """
        Stream synthesized audio for the given text.
        
        Yields audio chunks as they are received from ElevenLabs.
        Can be cancelled mid-stream for barge-in support.
        """
        self._cancelled = False
        
        url = f"{ELEVENLABS_API_URL}/text-to-speech/{self.voice_id}/stream"
        
        headers = {
            "xi-api-key": settings.elevenlabs_api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        }
        
        payload = {
            "text": text,
            "model_id": self.model_id,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
                "style": 0.0,
                "use_speaker_boost": True,
            },
            "output_format": "mp3_44100_128",
        }
        
        if on_event:
            await self._emit_event(on_event, TTSEvent(type=TTSEventType.GENERATION_STARTED))
        
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                async with client.stream(
                    "POST",
                    url,
                    headers=headers,
                    json=payload,
                ) as response:
                    if response.status_code != 200:
                        error_text = await response.aread()
                        error_msg = f"ElevenLabs API error: {response.status_code} - {error_text.decode()}"
                        logger.error(error_msg)
                        if on_event:
                            await self._emit_event(on_event, TTSEvent(
                                type=TTSEventType.ERROR,
                                error=error_msg,
                            ))
                        return
                    
                    # Buffer chunks and yield larger segments for better playback
                    buffer = bytearray()
                    CHUNK_SIZE = 32768  # 32KB chunks for smoother playback
                    
                    async for chunk in response.aiter_bytes(chunk_size=8192):
                        if self._cancelled:
                            logger.info("TTS generation cancelled (barge-in)")
                            if on_event:
                                await self._emit_event(on_event, TTSEvent(
                                    type=TTSEventType.GENERATION_CANCELLED,
                                ))
                            return
                            
                        if chunk:
                            buffer.extend(chunk)
                            
                            # Yield when buffer is large enough
                            if len(buffer) >= CHUNK_SIZE:
                                audio_chunk = bytes(buffer)
                                buffer.clear()
                                if on_event:
                                    await self._emit_event(on_event, TTSEvent(
                                        type=TTSEventType.AUDIO_CHUNK,
                                        audio=audio_chunk,
                                    ))
                                yield audio_chunk
                    
                    # Yield remaining buffer
                    if buffer:
                        audio_chunk = bytes(buffer)
                        if on_event:
                            await self._emit_event(on_event, TTSEvent(
                                type=TTSEventType.AUDIO_CHUNK,
                                audio=audio_chunk,
                            ))
                        yield audio_chunk
                            
            if on_event and not self._cancelled:
                await self._emit_event(on_event, TTSEvent(
                    type=TTSEventType.GENERATION_COMPLETE,
                ))
                
        except asyncio.CancelledError:
            logger.info("TTS task cancelled")
            if on_event:
                await self._emit_event(on_event, TTSEvent(
                    type=TTSEventType.GENERATION_CANCELLED,
                ))
            raise
        except Exception as e:
            error_msg = f"TTS error: {e}"
            logger.error(error_msg)
            if on_event:
                await self._emit_event(on_event, TTSEvent(
                    type=TTSEventType.ERROR,
                    error=error_msg,
                ))
                
    async def synthesize(self, text: str) -> bytes:
        """
        Synthesize audio for the given text (non-streaming).
        
        Returns the complete audio data.
        """
        chunks = []
        async for chunk in self.synthesize_stream(text):
            chunks.append(chunk)
        return b"".join(chunks)
        
    def cancel(self) -> None:
        """Cancel the current TTS generation (for barge-in)."""
        self._cancelled = True
        if self._current_task and not self._current_task.done():
            self._current_task.cancel()
            
    async def _emit_event(
        self,
        callback: Callable[[TTSEvent], None],
        event: TTSEvent,
    ) -> None:
        """Emit an event to the callback."""
        try:
            if asyncio.iscoroutinefunction(callback):
                await callback(event)
            else:
                callback(event)
        except Exception as e:
            logger.error(f"Error in TTS event handler: {e}")


# Singleton instance for convenience
_tts_client: Optional[ElevenLabsTTS] = None


def get_tts_client() -> ElevenLabsTTS:
    """Get the singleton TTS client."""
    global _tts_client
    if _tts_client is None:
        _tts_client = ElevenLabsTTS()
    return _tts_client


async def synthesize_speech(text: str) -> bytes:
    """Convenience function to synthesize speech."""
    client = get_tts_client()
    return await client.synthesize(text)


async def synthesize_speech_stream(
    text: str,
    on_event: Optional[Callable[[TTSEvent], None]] = None,
) -> AsyncGenerator[bytes, None]:
    """Convenience function to stream synthesized speech."""
    client = get_tts_client()
    async for chunk in client.synthesize_stream(text, on_event):
        yield chunk
