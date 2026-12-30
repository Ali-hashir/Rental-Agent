# Rental Agent V1

This push-to-talk demo serves an embedded browser page from [FastAPI](app/main.py). For streaming audio, database-backed tools and chat, see [V2](../../rental-agent-v2/README.md).

## Run locally

From the repository root, use Python 3.12 in a fresh environment. The [V1 requirements](../../requirements.txt) live at the repository root. The commands below use a POSIX shell.

```sh
python3.12 -m venv .venv-v1
. .venv-v1/bin/activate
python -m pip install -r requirements.txt
cd apps/api
python -m pytest -q
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [the local page](http://127.0.0.1:8000/) or run `curl -fsS http://127.0.0.1:8000/api/health` from a second terminal. The expected response is `{"status":"ok"}`.

## Follow one turn

1. The page uploads a clip as multipart field `audio` to `POST /api/utterance`. Reuse the returned `X-Session-Id` as the `session_id` query parameter for the next turn.
2. [faster-whisper](app/services/asr.py) transcribes the clip locally. Its first use can download model weights.
3. [Python policy code](app/services/agent.py) prepares a reply. When configured, [Groq](app/services/llm.py) can rephrase it. The policy reply remains available when the key is missing or confidence falls below threshold.
4. [Speech synthesis](app/services/tts.py) uses gTTS by default. Set `TTS_PROVIDER=edge` to try Edge TTS first. If synthesis fails, the fallback is silent WAV audio.

For model-generated replies, set `GROQ_API_KEY` in a private `apps/api/.env` and restart. [Settings](app/core/config.py) default to `GROQ_MODEL=llama-3.1-8b-instant` and `CONFIDENCE_THRESHOLD=0.8`. Live model and speech services can receive text. Use synthetic examples only.
