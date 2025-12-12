# Rental Agent V2

Real-time voice AI rental assistant with property search, booking, and management capabilities.

## Features

- **Real-time Voice Conversations**: Natural speech interactions powered by Deepgram ASR and ElevenLabs TTS
- **Intelligent Agent**: Gemini 2.0 Flash with function calling for property search, booking, and cancellation
- **Barge-in Support**: Interrupt the agent mid-sentence for natural conversation flow
- **Property Management**: Search available units, check availability, create and manage bookings
- **Web Interface**: Modern React UI with live transcript display

## Architecture

```
┌─────────────────┐     WebSocket      ┌─────────────────┐
│   React Web     │◄──────────────────►│   FastAPI       │
│   Interface     │   Audio + Events   │   Backend       │
└─────────────────┘                    └────────┬────────┘
                                                │
                    ┌───────────────────────────┼───────────────────────────┐
                    │                           │                           │
                    ▼                           ▼                           ▼
            ┌───────────────┐          ┌───────────────┐          ┌───────────────┐
            │   Deepgram    │          │   Gemini      │          │   ElevenLabs  │
            │   (ASR)       │          │   (LLM)       │          │   (TTS)       │
            └───────────────┘          └───────────────┘          └───────────────┘
                                                │
                                                ▼
                                       ┌───────────────┐
                                       │   Neon        │
                                       │   PostgreSQL  │
                                       └───────────────┘
```

## Tech Stack

- **Backend**: FastAPI, SQLAlchemy 2.0 (async), Alembic
- **Voice**: Deepgram streaming ASR, ElevenLabs streaming TTS
- **AI**: Google Gemini 2.0 Flash with function calling
- **Database**: PostgreSQL (Neon serverless)
- **Frontend**: React, TypeScript, Vite, TailwindCSS
- **Deployment**: Render.com

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- PostgreSQL database (or Neon account)
- API keys for:
  - Deepgram
  - ElevenLabs
  - Google Gemini

### Backend Setup

```bash
cd api

# Create virtual environment
python -m venv venv
.\venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Run migrations
alembic upgrade head

# Seed database
python -m app.db.seed

# Start server
uvicorn app.main:app --reload
```

### Frontend Setup

```bash
cd web

# Install dependencies
npm install

# Start dev server
npm run dev
```

The app will be available at http://localhost:3000

## API Endpoints

### Voice
- `WS /api/v1/voice` - WebSocket endpoint for real-time voice conversations

### Properties
- `GET /api/v1/properties` - List all properties
- `GET /api/v1/properties/{id}` - Get property details
- `GET /api/v1/properties/{id}/units` - List property units
- `GET /api/v1/properties/units/search` - Search units with filters

### Bookings
- `GET /api/v1/bookings` - List all bookings
- `POST /api/v1/bookings` - Create a booking
- `GET /api/v1/bookings/{id}` - Get booking details
- `PATCH /api/v1/bookings/{id}/confirm` - Confirm a booking
- `DELETE /api/v1/bookings/{id}` - Cancel a booking

### Health
- `GET /api/v1/health` - Health check

## Voice Agent Capabilities

The agent (Layla) can:

1. **Search Properties**: Find available rental units by location, bedrooms, price range, etc.
2. **Get Unit Details**: Provide detailed information about specific units
3. **Check Availability**: Verify if a unit is available for rent
4. **Create Bookings**: Book a unit for a prospective tenant
5. **List Bookings**: Show bookings for a specific phone number
6. **Cancel Bookings**: Cancel existing bookings

### Example Conversations

**Searching for properties:**
> "I'm looking for a 2-bedroom apartment in DHA under 80,000 rupees"

**Booking a unit:**
> "I'd like to book the apartment at Ocean View, DHA. My name is Ali and my phone number is 0300-1234567"

**Checking bookings:**
> "Can you show me my bookings? My phone number is 0300-1234567"

## Deployment

### Render.com

1. Connect your GitHub repository to Render
2. Create a new Blueprint from `render.yaml`
3. Add environment variables in the Render dashboard:
   - `DEEPGRAM_API_KEY`
   - `ELEVENLABS_API_KEY`
   - `GEMINI_API_KEY`
4. Deploy!

## License

MIT
