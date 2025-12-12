## Plan: MVP Rental Voice Agent — Implementation Blueprint

Build a real-time voice rental agent with barge-in support, streaming ASR/TTS, and property booking capabilities. Fresh codebase, single Render deployment.

### Steps

1. **Create project skeleton** — Initialize `rental-agent-v2/` with FastAPI app structure, `requirements.txt` with all dependencies (fastapi, uvicorn, sqlalchemy[asyncio], asyncpg, alembic, deepgram-sdk, elevenlabs, google-generativeai, websockets, pydantic-settings, redis), and `render.yaml` for deployment

2. **Set up database layer** — Create SQLAlchemy 2.0 async models in `app/models/`: `Property` (id, name, address, city, policies), `Unit` (id, property_id, title, beds, baths, sqft, rent, deposit, amenities, images, available_from, status), `Lead` (id, name, phone, email, created_at), `Booking` (id, unit_id, lead_id, scheduled_at, status, created_at), `CallLog` (id, session_id, lead_id, transcript, started_at, ended_at); configure Alembic with async driver

3. **Build seed data script** — Create `app/db/seed.py` with 8-10 realistic Karachi rental properties across Clifton, DHA, Gulshan, Bahria Town; varying beds (studio to 4BR), rents (40k-250k PKR), amenities; multiple available viewing slots per unit

4. **Implement Deepgram streaming ASR service** — Create `app/services/voice/asr.py` with WebSocket client to Deepgram; handle interim + final transcripts; implement VAD (endpointing) for turn detection; emit events: `transcript_interim`, `transcript_final`, `speech_started`, `speech_ended`

5. **Implement ElevenLabs streaming TTS service** — Create `app/services/voice/tts.py` with streaming API; chunk audio into ~100ms segments for low latency; support cancellation mid-stream for barge-in; use voice "Rachel" or configurable voice ID

6. **Create LLM agent with Gemini** — Create `app/services/agent/llm.py` with function calling; system prompt defining rental assistant persona; tools: `search_units`, `get_unit_details`, `check_availability`, `create_booking`, `cancel_booking`, `list_bookings`; implement tool execution loop

7. **Build voice pipeline orchestrator** — Create `app/services/voice/pipeline.py` that coordinates: receive audio → ASR → detect turn end → call LLM → stream TTS → handle barge-in (cancel TTS when `speech_started` fires); manage conversation state

8. **Create WebSocket voice endpoint** — Create `app/api/routes/voice.py` with `WS /api/v1/voice`; protocol: client sends binary audio frames, server sends JSON events (`transcript`, `agent_response`, `tool_result`) + binary audio chunks; handle connection lifecycle

9. **Build REST API endpoints** — Create routes for: `GET /api/v1/properties` (list with filters), `GET /api/v1/units/{id}`, `GET /api/v1/bookings` (by phone), `POST /api/v1/seed` (trigger seeding), `GET /api/v1/health`

10. **Create React voice interface** — Build `web/` with Vite + React + TypeScript; components: `CallInterface` (main container), `MicButton` (hold-to-talk or toggle), `AudioVisualizer` (waveform), `TranscriptPanel` (scrolling conversation), `PropertyCard` (when agent recommends); use `useVoiceSession` hook for WebSocket management

11. **Integrate frontend audio handling** — Implement `useAudioStream` hook: capture mic via MediaRecorder (PCM 16kHz mono), stream to WebSocket, receive + queue audio chunks, play via AudioContext with proper scheduling; handle barge-in by stopping playback on mic activation

12. **Add session management** — Create `app/services/session.py` with in-memory store (Redis-compatible interface for later); track: session_id, conversation_messages, current_context, active_booking_flow, lead_info; 15-minute TTL

13. **Configure Render deployment** — Create `render.yaml` with web service config, environment variables, build command (`pip install -r requirements.txt && alembic upgrade head`), start command (`uvicorn app.main:app`); static site for frontend or serve from FastAPI

### File-by-File Implementation Order

```
Phase 1: Foundation (Backend Core)
├── api/requirements.txt
├── api/app/__init__.py
├── api/app/main.py
├── api/app/core/config.py
├── api/app/db/session.py
├── api/app/models/*.py (all models)
├── api/alembic.ini + api/alembic/
└── api/app/db/seed.py

Phase 2: Voice Services
├── api/app/services/voice/asr.py
├── api/app/services/voice/tts.py
├── api/app/services/agent/prompts.py
├── api/app/services/agent/tools.py
├── api/app/services/agent/llm.py
└── api/app/services/voice/pipeline.py

Phase 3: API Layer
├── api/app/api/deps.py
├── api/app/api/routes/health.py
├── api/app/api/routes/voice.py
├── api/app/api/routes/properties.py
├── api/app/api/routes/bookings.py
├── api/app/services/session.py
└── api/app/api/routes/__init__.py

Phase 4: Frontend
├── web/package.json
├── web/vite.config.ts
├── web/src/App.tsx
├── web/src/hooks/useVoiceSession.ts
├── web/src/hooks/useAudioStream.ts
├── web/src/components/CallInterface.tsx
├── web/src/components/TranscriptPanel.tsx
├── web/src/components/AudioVisualizer.tsx
└── web/src/components/PropertyCard.tsx

Phase 5: Deployment
├── api/render.yaml
├── api/Dockerfile (optional)
└── README.md
```

### Environment Variables Required

```env
# Database
DATABASE_URL=postgresql+asyncpg://neondb_owner:npg_f8UWM9QROEva@ep-fancy-smoke-adpe71ou-pooler.c-2.us-east-1.aws.neon.tech/neondb?sslmode=require

# AI Services
DEEPGRAM_API_KEY=149f30990cbaff1bb137c28ae153205461483c1f
ELEVENLABS_API_KEY=c92d3c42b92e6dd9dfefbd06e46ef06d4afd45500b702b091c2fb36b89ddd28a
GEMINI_API_KEY=AIzaSyC83nBoVL09b10k02tJqMvA-GKFN7b85Rc

# Optional
ELEVENLABS_VOICE_ID=21m00Tcm4TlvDq8ikWAM  # Rachel (default)
APP_ENV=development
CORS_ORIGINS=["http://localhost:5173"]
```

### Key Technical Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Audio format (browser→server) | PCM 16-bit, 16kHz, mono | Deepgram native format, no conversion needed |
| Audio format (server→browser) | MP3 chunks (ElevenLabs default) | Smaller than PCM, browser-native playback |
| WebSocket protocol | Binary frames for audio, JSON for events | Clean separation, efficient for audio |
| Barge-in detection | Deepgram VAD `speech_started` event | Built-in, no custom VAD needed |
| LLM context | Last 10 messages + tool results | Keeps context focused, manages token usage |
| Database | Neon Postgres (existing) | Already configured, serverless, free tier |

### Agent System Prompt (Core Logic)

```
You are Layla, a friendly and professional AI leasing assistant for premium rental properties in Karachi. 

Your responsibilities:
1. Help callers find apartments matching their needs (beds, budget, area)
2. Provide detailed property information when asked
3. Check availability and schedule viewings
4. Manage existing bookings (confirm, reschedule, cancel)

Guidelines:
- Be warm but concise — this is a phone call, not a chat
- Always confirm details before booking (name, phone, date/time)
- If unsure, ask clarifying questions rather than guessing
- Mention 1-2 key amenities when describing properties
- Prices are in PKR (Pakistani Rupees)
- Available areas: Clifton, DHA, Gulshan-e-Iqbal, Bahria Town

When searching, prioritize:
1. Exact bedroom match
2. Budget within range (±10% flexibility)
3. Preferred area

Never invent properties — only recommend from search results.
```

### Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        Browser (React)                          │
│  ┌─────────────┐  ┌──────────────┐  ┌────────────────────────┐ │
│  │ Mic Input   │  │ Transcript   │  │ Property Cards         │ │
│  │ (MediaRec.) │  │ Panel        │  │ + Booking UI           │ │
│  └──────┬──────┘  └──────────────┘  └────────────────────────┘ │
│         │ PCM audio                         ▲ JSON updates      │
│         ▼                                   │                   │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │              WebSocket Connection                           ││
│  │   Audio ↓↑  |  Transcripts ↓  |  Agent Events ↓            ││
│  └─────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    FastAPI Backend (Render)                     │
│                                                                 │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐      │
│  │ Voice Router │───▶│ ASR Service  │───▶│ Agent Service│      │
│  │ (WebSocket)  │    │ (Deepgram)   │    │ (Gemini+Tools│      │
│  └──────────────┘    └──────────────┘    └──────┬───────┘      │
│         │                                        │              │
│         │◀──────────────────────────────────────┘              │
│         │ agent response text                                   │
│         ▼                                                       │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐      │
│  │ TTS Service  │    │ Session Store│    │ Database     │      │
│  │ (ElevenLabs) │    │ (In-Memory)  │    │ (Neon PG)    │      │
│  └──────────────┘    └──────────────┘    └──────────────┘      │
│         │                                        │              │
│         ▼ streaming audio                        │              │
│  ┌──────────────────────────────────────────────┴──────────────┐
│  │  Tool Functions: search_units, create_booking, etc.        │
│  └─────────────────────────────────────────────────────────────┘
└─────────────────────────────────────────────────────────────────┘
```

### Database Schema

```sql
-- Properties (apartment complexes)
CREATE TABLE properties (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    address TEXT NOT NULL,
    city VARCHAR(100) DEFAULT 'Karachi',
    policies JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Units (individual apartments)
CREATE TABLE units (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    property_id UUID REFERENCES properties(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    beds SMALLINT NOT NULL,
    baths SMALLINT NOT NULL,
    sqft INTEGER,
    rent INTEGER NOT NULL,
    deposit INTEGER,
    furnished BOOLEAN DEFAULT FALSE,
    amenities TEXT[],
    images TEXT[],
    available_from DATE,
    status VARCHAR(50) DEFAULT 'available',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Leads (prospects)
CREATE TABLE leads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255),
    phone VARCHAR(50) UNIQUE,
    email VARCHAR(255),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Bookings (scheduled viewings)
CREATE TABLE bookings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    unit_id UUID REFERENCES units(id) ON DELETE CASCADE,
    lead_id UUID REFERENCES leads(id) ON DELETE CASCADE,
    scheduled_at TIMESTAMPTZ NOT NULL,
    status VARCHAR(50) DEFAULT 'scheduled',
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Call logs
CREATE TABLE call_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id VARCHAR(64) NOT NULL,
    lead_id UUID REFERENCES leads(id),
    transcript JSONB DEFAULT '[]',
    started_at TIMESTAMPTZ DEFAULT NOW(),
    ended_at TIMESTAMPTZ
);

-- Indexes
CREATE INDEX idx_units_property ON units(property_id);
CREATE INDEX idx_units_beds_rent ON units(beds, rent);
CREATE INDEX idx_units_status ON units(status);
CREATE INDEX idx_leads_phone ON leads(phone);
CREATE INDEX idx_bookings_lead ON bookings(lead_id);
CREATE INDEX idx_bookings_scheduled ON bookings(scheduled_at);
CREATE INDEX idx_bookings_status ON bookings(status);
```

### Sample Conversation Flow

```
User: "Hi, I'm looking for a 2 bedroom apartment in Clifton"

Agent: "I found 3 two-bedroom apartments in Clifton. The best match is 
        Park Vista unit 201 at 120,000 PKR per month with sea view and 
        parking. Would you like to hear more or schedule a viewing?"

User: "Yes, tell me more about that one"

Agent: "Park Vista 201 is a 980 square foot apartment on the second floor. 
        It has 2 bedrooms, 2 bathrooms, and includes parking, generator 
        backup, and gym access. Available from October 12th. 
        Would you like to book a viewing?"

User: "Yes, can I see it this Saturday?"

Agent: "I have slots available Saturday at 11 AM and 3 PM. 
        Which works better for you?"

User: "11 AM please"

Agent: "Great! I just need your name and phone number to confirm 
        the booking."

User: "Ali, 0300-1234567"

Agent: "Perfect Ali! I've booked your viewing for Park Vista 201 
        this Saturday at 11 AM. You'll receive a confirmation shortly. 
        Is there anything else I can help with?"

User: "Actually, can you cancel that?"

Agent: "I've cancelled your viewing for Saturday. Would you like to 
        reschedule or look at other properties?"
```

### Success Criteria (MVP Complete When)

- [ ] User can click "Start Call" and speak into microphone
- [ ] Agent responds with natural voice within 1 second of user stopping
- [ ] User can interrupt agent mid-sentence (barge-in works)
- [ ] "Find me a 2BR in Clifton under 150k" returns matching properties
- [ ] User can book a viewing with name + phone
- [ ] User can cancel a booking by saying "cancel my booking"
- [ ] Conversation transcript displays in real-time
- [ ] Works when deployed on Render

### Estimated Timeline

| Phase | Duration | Deliverable |
|-------|----------|-------------|
| Phase 1: Foundation | 2-3 hours | Database models, migrations, seed data |
| Phase 2: Voice Services | 3-4 hours | Streaming ASR, TTS, LLM with tools |
| Phase 3: API Layer | 2-3 hours | WebSocket endpoint, REST routes |
| Phase 4: Frontend | 3-4 hours | React UI with voice handling |
| Phase 5: Integration | 2-3 hours | End-to-end testing, fixes |
| **Total** | **12-17 hours** | Working MVP |
