"""Voice pipeline orchestrating ASR → LLM → TTS with barge-in support."""

from __future__ import annotations

import asyncio
import logging
from enum import Enum
from typing import Any, AsyncGenerator, Optional
from uuid import uuid4

from app.db.session import AsyncSessionLocal
from app.services.agent.llm import ConversationContext, get_agent
from app.services.session import session_store
from app.services.voice.asr import ASREvent, ASREventType, DeepgramASR
from app.services.voice.tts import ElevenLabsTTS, TTSEvent, TTSEventType

logger = logging.getLogger(__name__)


class PipelineState(str, Enum):
    """States of the voice pipeline."""
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"


class VoicePipeline:
    """
    Orchestrates the voice conversation flow:
    1. Receive audio from client → send to ASR
    2. When ASR returns final transcript → send to LLM
    3. When LLM responds → stream TTS audio back
    4. Handle barge-in: if user speaks during TTS, cancel and listen
    """
    
    def __init__(self, session_id: Optional[str] = None):
        self.session_id = session_id or str(uuid4())
        
        self.state = PipelineState.IDLE
        self.context: Optional[ConversationContext] = None
        
        # Services
        self.asr: Optional[DeepgramASR] = None
        self.tts: Optional[ElevenLabsTTS] = None
        self.agent = get_agent()
        
        # Event queue for async generator pattern
        self._event_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        
        # State tracking
        self._current_transcript = ""
        self._is_speaking = False
        self._is_running = False
        self._allow_barge_in = False  # Disabled during greeting
        
    async def start(self) -> None:
        """Initialize the pipeline and services."""
        logger.info(f"Starting voice pipeline for session: {self.session_id}")
        
        self._is_running = True
        
        # Get or create conversation context
        self.context = session_store.get_or_create(self.session_id)
        
        # Initialize TTS
        self.tts = ElevenLabsTTS()
        
        # Initialize ASR with event handler
        self.asr = DeepgramASR(on_event=self._handle_asr_event)
        await self.asr.connect()
        
        self.state = PipelineState.LISTENING
        
        # Send initial greeting (in background so events() can start)
        asyncio.create_task(self._generate_and_speak_greeting())
        
    async def stop(self) -> None:
        """Clean up and stop the pipeline."""
        logger.info(f"Stopping voice pipeline for session: {self.session_id}")
        
        self._is_running = False
        self._is_speaking = False
        
        # Disconnect ASR
        if self.asr:
            await self.asr.disconnect()
            
        # Cancel TTS
        if self.tts:
            self.tts.cancel()
            
        self.state = PipelineState.IDLE
        
        # Signal end of events
        await self._emit_event("session_ended", {})
        
    async def events(self) -> AsyncGenerator[dict[str, Any], None]:
        """Async generator yielding events from the pipeline."""
        while self._is_running:
            try:
                event = await asyncio.wait_for(
                    self._event_queue.get(),
                    timeout=0.1
                )
                yield event
                
                # Check for terminal events
                if event.get("type") == "session_ended":
                    break
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error(f"Error in events generator: {e}")
                break
                
    async def interrupt(self) -> None:
        """Manually interrupt the agent (barge-in)."""
        if self._is_speaking:
            self._cancel_tts()
            await self._emit_event("interrupted", {})
        
    async def send_audio(self, audio_bytes: bytes) -> None:
        """Send audio data to the ASR service."""
        if not self.asr or not self.asr.is_connected:
            return  # Silently ignore if not connected
            
        await self.asr.send_audio(audio_bytes)
        
    async def finalize_speech(self) -> None:
        """Signal end of user speech (for push-to-talk mode)."""
        if self.asr and self.asr.is_connected:
            await self.asr.finalize_speech()
        
    async def _handle_asr_event(self, event: ASREvent) -> None:
        """Handle events from the ASR service."""
        logger.debug(f"ASR Event received: {event.type}, text: {getattr(event, 'text', 'N/A')}")
        
        if event.type == ASREventType.SPEECH_STARTED:
            await self._handle_speech_started()
            
        elif event.type == ASREventType.TRANSCRIPT_INTERIM:
            self._current_transcript = event.text
            await self._emit_event("transcript_interim", {
                "text": event.text,
                "confidence": event.confidence,
            })
            
        elif event.type == ASREventType.TRANSCRIPT_FINAL:
            # Store final transcript and process it
            final_text = event.text.strip()
            logger.info(f"FINAL TRANSCRIPT RECEIVED: '{final_text}'")
            if final_text:
                self._current_transcript = final_text
                await self._emit_event("transcript_final", {
                    "text": final_text,
                    "confidence": event.confidence,
                })
                # Longer delay to avoid cutting off the user if more speech is coming
                await asyncio.sleep(0.5)
                # Process the utterance
                logger.info(f"Calling _process_user_utterance with: '{final_text}'")
                await self._process_user_utterance(final_text)
            
        elif event.type == ASREventType.SPEECH_ENDED:
            # Just log - we process on TRANSCRIPT_FINAL now
            logger.debug("Speech ended detected")
            
        elif event.type == ASREventType.ERROR:
            logger.error(f"ASR error: {event.error}")
            await self._emit_event("error", {"source": "asr", "message": event.error})
            
        elif event.type == ASREventType.CLOSED:
            logger.info("ASR connection closed")
            
    async def _handle_speech_started(self) -> None:
        """Handle when user starts speaking."""
        logger.debug("Speech started detected")
        # Barge-in disabled - just track state
        self.state = PipelineState.LISTENING
        await self._emit_event("user_speaking", {})
        
    async def _process_user_utterance(self, transcript: str) -> None:
        """Process a complete user utterance."""
        logger.info(f"=== Processing utterance START: '{transcript}' ===")
        
        if not transcript:
            logger.debug("Empty transcript, ignoring")
            return
            
        # Don't process if already processing or speaking
        if self.state in (PipelineState.PROCESSING, PipelineState.SPEAKING):
            logger.warning(f"Skipping utterance - already in state {self.state}")
            return
        
        # Reset transcript for next utterance
        self._current_transcript = ""
        
        # Process the user's message
        self.state = PipelineState.PROCESSING
        await self._emit_event("processing", {"transcript": transcript})
        
        # Generate and speak response
        logger.info("Calling _process_and_respond...")
        await self._process_and_respond(transcript)
        logger.info("=== Processing utterance END ===")
        
    async def _generate_and_speak_greeting(self) -> None:
        """Generate and speak the initial greeting."""
        try:
            greeting = await self.agent.generate_greeting()
            await self._speak(greeting, is_greeting=True)
        except Exception as e:
            logger.error(f"Error generating greeting: {e}")
            await self._speak("Hello! How can I help you find a rental property today?", is_greeting=True)
        finally:
            # Enable barge-in after greeting completes
            self._allow_barge_in = True
            logger.debug("Barge-in now enabled")
            
    async def _process_and_respond(self, user_message: str) -> None:
        """Process user message through LLM and speak response."""
        logger.info(f"_process_and_respond called with: '{user_message}'")
        
        if not self.context:
            logger.error("Missing context")
            await self._speak("I'm sorry, something went wrong. Please try again.")
            return
            
        try:
            # Create database session for this request
            logger.info("Creating database session...")
            async with AsyncSessionLocal() as db:
                # Generate response from LLM
                logger.info("Calling agent.process_message...")
                response = await self.agent.process_message(
                    user_message,
                    self.context,
                    db,
                )
                logger.info(f"LLM response received: '{response[:100]}...' ({len(response)} chars)")
            
            await self._emit_event("agent_response", {"text": response})
            
            # Speak the response
            logger.info("Calling _speak...")
            await self._speak(response)
            logger.info("_speak completed")
            
        except Exception as e:
            logger.error(f"Error processing message: {e}", exc_info=True)
            error_response = await self.agent.generate_error_response()
            await self._speak(error_response)
            
    async def _speak(self, text: str, is_greeting: bool = False) -> None:
        """Synthesize TTS audio and send to the client."""
        if not self.tts:
            logger.error("TTS not initialized")
            return
            
        self.state = PipelineState.SPEAKING
        self._is_speaking = True
        
        await self._emit_event("agent_speaking", {"text": text})
        
        try:
            # Generate full audio first for smoother playback
            logger.info(f"Generating TTS for text: {text[:50]}...")
            audio_data = await self.tts.synthesize(text)
            logger.info(f"TTS generated {len(audio_data)} bytes")
            
            if not self._is_speaking:
                logger.info("Speaking cancelled before audio sent")
                return
                
            # Send as single chunk for smoother playback
            await self._emit_event("audio_chunk", {"audio": audio_data}, binary=True)
                
        except asyncio.CancelledError:
            logger.debug("TTS cancelled")
        except Exception as e:
            logger.error(f"TTS error: {e}")
        finally:
            self._is_speaking = False
            self.state = PipelineState.LISTENING
            await self._emit_event("agent_done_speaking", {})
            
    async def _handle_tts_event(self, event: TTSEvent) -> None:
        """Handle events from the TTS service."""
        if event.type == TTSEventType.ERROR:
            logger.error(f"TTS error: {event.error}")
            await self._emit_event("error", {"source": "tts", "message": event.error})
            
    def _cancel_tts(self) -> None:
        """Cancel ongoing TTS (for barge-in)."""
        self._is_speaking = False
        if self.tts:
            self.tts.cancel()
            
    async def _emit_event(
        self,
        event_type: str,
        data: dict[str, Any],
        binary: bool = False,
    ) -> None:
        """Emit an event via the queue for the events() generator."""
        if binary and "audio" in data:
            # For binary audio data
            event = {
                "type": "audio",
                "data": data["audio"],
            }
        else:
            # For JSON-style events
            event = {
                "type": event_type,
                **data,
            }
            
        try:
            await self._event_queue.put(event)
        except Exception as e:
            logger.error(f"Error emitting event: {e}")
