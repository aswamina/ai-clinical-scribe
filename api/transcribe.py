import os
from fastapi import FastAPI, Depends, File, HTTPException, UploadFile  # type: ignore
from fastapi_clerk_auth import ClerkConfig, ClerkHTTPBearer, HTTPAuthorizationCredentials  # type: ignore
from openai import OpenAI  # type: ignore

# Served by Vercel at /api/transcribe (one function per file in /api).
app = FastAPI()
clerk_config = ClerkConfig(jwks_url=os.getenv("CLERK_JWKS_URL"))
clerk_guard = ClerkHTTPBearer(clerk_config)

# Vercel rejects request bodies over 4.5 MB, so keep a little headroom.
MAX_AUDIO_BYTES = 4_400_000

TRANSCRIPTION_PROMPT = (
    "A physician dictating clinical notes after a patient visit. "
    "Expect medical terminology, drug names, dosages and abbreviations."
)


@app.post("/api/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    creds: HTTPAuthorizationCredentials = Depends(clerk_guard),
):
    data = await audio.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty audio upload")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Recording too long, please record in shorter segments")

    client = OpenAI()
    result = client.audio.transcriptions.create(
        model="gpt-4o-mini-transcribe",
        # OpenAI infers the audio format from the file name's extension.
        file=(audio.filename or "recording.webm", data, audio.content_type or "audio/webm"),
        prompt=TRANSCRIPTION_PROMPT,
    )
    return {"text": result.text}
