# Rental Agent

A voice assistant for finding rental units and arranging viewings. The main design question was how to let callers refer back to a listing while keeping scheduling decisions in Python.

Ali Hashir worked on the Python backend and voice integrations at eSoul, using the employer’s GitHub account `Yasir-developer`. The team tested the application internally and delivered it to the client. This repository documents the source versions. Client deployment settings and usage are unconfirmed.

## Choose a version

| | [V1 · push to talk](apps/api/README.md) | [V2 · streaming voice and chat](rental-agent-v2/README.md) |
| --- | --- | --- |
| Request | A recorded clip over HTTP | WebSocket audio or HTTP text |
| Speech | faster-whisper and gTTS by default | Deepgram and ElevenLabs |
| Language model | [Groq](apps/api/app/services/llm.py) · [`llama-3.1-8b-instant`](apps/api/app/core/config.py) | [AsyncGroq with tool calls](rental-agent-v2/api/app/services/agent/llm.py) · [`llama-3.3-70b-versatile`](rental-agent-v2/api/app/core/config.py) |
| Data | In-memory sessions and a sample catalog | In-memory sessions and PostgreSQL for property and booking data |

Both model names are configurable defaults. Both versions serve their browser page from FastAPI. Each has its own dependencies and should run in a separate Python environment. Earlier design notes describe a proposed Gemini integration. The linked Python modules show the Groq implementations in this checkout.

## Follow a booking request

Start with [V2 setup and offline checks](rental-agent-v2/README.md). The [agent](rental-agent-v2/api/app/services/agent/llm.py) sends recent conversation history and tool definitions to Groq. The [Python tools](rental-agent-v2/api/app/services/agent/tools.py) handle database reads and writes.

For example, if a caller asks for a viewing at 14:00, the assistant can suggest that time based on the unit’s status and a timetable. When asked to book it, the tool checks for an existing appointment. The [synthetic conflict test](rental-agent-v2/api/tests/test_smoke.py) shows how it offers another time without writing a booking.
