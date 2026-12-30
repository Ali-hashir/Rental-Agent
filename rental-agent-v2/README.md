# Rental Agent V2

A FastAPI application for searching rental listings and scheduling viewings by voice or text. See the [project background and version comparison](../README.md) for team credits and V1. FastAPI serves [the browser page](api/app/static/index.html) directly. There is no separate frontend build.

## How a request moves through the system

```mermaid
flowchart TD
    B[Browser] <-->|Audio over WebSocket| V[FastAPI voice pipeline]
    V -->|Audio| D[Deepgram]
    D -->|Transcript| V
    V <-->|Transcript and reply| A[Python agent]
    B <-->|HTTP| C[FastAPI text chat]
    C <-->|Message and reply| A
    A <-->|Recent history and tool calls| G[Groq]
    A <-->|Arguments and results| T[Python tools]
    T <-->|Async SQLAlchemy| P[(PostgreSQL)]
    V -->|Reply| E[ElevenLabs]
    E -->|Speech| V
```

The [voice pipeline](api/app/services/voice/pipeline.py) handles transcription and speech synthesis. [Text chat](api/app/api/routes/chat.py) skips both. The [agent](api/app/services/agent/llm.py) uses `AsyncGroq` with function calling. Its [source default](api/app/core/config.py) is `llama-3.3-70b-versatile`. A deployment can override the model with `GROQ_MODEL`.

### When a time is already taken

The [booking tools](api/app/services/agent/tools.py) separate a suggested time from a confirmed opening.

- `check_availability` reads the unit’s status and proposes times from a fixed timetable.
- `create_booking` checks the requested timestamp against scheduled and confirmed bookings across all units. If occupied, it checks nearby times and can return alternatives without creating a booking.

The conflict check covers an existing booking. The offline test below simulates a busy time slot. Concurrent requests need separate validation.

## Start locally without keys or a database

From the repository root, use a fresh Python 3.12 environment. These commands use a POSIX shell.

```sh
cd rental-agent-v2/api
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
test -e .env || cp .env.example .env
python -m pytest -q tests/test_smoke.py
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal, check the local server.

```sh
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Expect `{"status":"ok","service":"rental-agent-v2"}`. The [smoke tests](api/tests/test_smoke.py) fetch the HTML and health response and exercise a synthetic conflict through the real tool dispatcher with mocked database reads. They do not contact speech services, run a model or check PostgreSQL connectivity.

## Enable search, chat and voice

Stop the server first. Stay in `rental-agent-v2/api` with the environment active. Use only synthetic data and keep the app on localhost.

1. Create an empty, disposable local PostgreSQL database. Set `DATABASE_URL` in your private `.env` using the [asyncpg example](api/.env.example). Check that your shell does not override it with a different database.
2. Initialize the schema. The [additional script](api/add_updated_at.py) supplies the `bookings.updated_at` column omitted from the initial migration.

   ```sh
   python -m alembic upgrade head
   python add_updated_at.py
   ```

3. To load sample listings into the empty catalog, call the [conditional seed function](api/app/db/seed.py) directly. The module’s command-line entry point clears existing data even with an extra flag.

   ```sh
   python -c 'import asyncio; from app.db.seed import seed_if_empty; asyncio.run(seed_if_empty())'
   ```

4. For chat, set `GROQ_API_KEY`. For voice, also set `DEEPGRAM_API_KEY` and `ELEVENLABS_API_KEY`. You can override `ELEVENLABS_VOICE_ID` and `ELEVENLABS_MODEL_ID`. Keep secrets out of Git. Live requests can share audio or text with providers and incur charges.
5. Restart Uvicorn with the command above. Open [the browser interface](http://127.0.0.1:8000/) or inspect the [HTTP API](http://127.0.0.1:8000/docs). The browser uses `POST /api/v1/chat` and `WS /api/v1/voice`.

The deployment blueprint predates this layout. Use the local steps above on a disposable database and leave automated deployments disabled.
