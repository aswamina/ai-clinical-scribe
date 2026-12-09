import json
import os
from pathlib import Path

import jiter  # type: ignore  # installed with openai
from fastapi import FastAPI, Depends, File, HTTPException, UploadFile  # type: ignore
from fastapi.responses import StreamingResponse, FileResponse  # type: ignore
from fastapi.staticfiles import StaticFiles  # type: ignore
from fastapi.middleware.cors import CORSMiddleware  # type: ignore
from pydantic import BaseModel, Field  # type: ignore
from fastapi_clerk_auth import ClerkConfig, ClerkHTTPBearer, HTTPAuthorizationCredentials  # type: ignore
from openai import OpenAI  # type: ignore

app = FastAPI()

# Add CORS middleware (allows frontend to call backend)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Clerk authentication setup
clerk_config = ClerkConfig(jwks_url=os.getenv("CLERK_JWKS_URL"))
clerk_guard = ClerkHTTPBearer(clerk_config)


# ---------------------------------------------------------------------------
# Consultation summary
# ---------------------------------------------------------------------------

class Visit(BaseModel):
    patient_name: str
    date_of_visit: str
    notes: str


class ConsultationOutput(BaseModel):
    """The structured response the model must return.

    Each field's `title` is the heading shown to the doctor and its `description`
    tells the model what to write, so this class is the single source of truth
    for the output format.
    """

    summary: str = Field(
        title="Summary of visit for the doctor's records",
        description="A concise clinical summary of the visit for the medical record.",
    )
    next_steps: list[str] = Field(
        title="Next steps for the doctor",
        description="Concrete follow-up actions for the doctor, one per item.",
    )
    patient_email: str = Field(
        title="Draft of email to patient in patient-friendly language",
        description="An email to the patient in plain, friendly language, free of medical jargon.",
    )


system_prompt = """
You are provided with notes written by a doctor from a patient's visit.
Summarize the visit for the doctor, list the next steps, and draft an email to the patient.
Fill in every field of the response schema.
"""


def user_prompt_for(visit: Visit) -> str:
    return f"""Create the summary, next steps and draft email for:
Patient Name: {visit.patient_name}
Date of Visit: {visit.date_of_visit}
Notes:
{visit.notes}"""


def to_markdown(output: dict) -> str:
    """Render a (possibly partial) ConsultationOutput as markdown, in field order."""
    parts = []
    for name, field in ConsultationOutput.model_fields.items():
        if name not in output:
            break
        value = output[name]
        if isinstance(value, list):
            body = "\n".join(f"- {item}" for item in value if item)
        else:
            body = value or ""
        parts.append(f"### {field.title}\n\n{body}")
    return "\n\n".join(parts)


def sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


@app.post("/api/consultation")
def consultation_summary(
    visit: Visit,
    creds: HTTPAuthorizationCredentials = Depends(clerk_guard),
):
    user_id = creds.decoded["sub"]  # Available for tracking/auditing
    client = OpenAI()

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt_for(visit)},
    ]

    def event_stream():
        # Structured outputs: the response is validated against ConsultationOutput.
        # While it streams, we parse the partial JSON received so far (including
        # half-finished strings, so text appears word by word), render it to
        # markdown and send the browser whatever is new as {append} / {replace}.
        sent = ""
        with client.chat.completions.stream(
            model="gpt-5-nano",
            messages=messages,
            response_format=ConsultationOutput,
        ) as stream:
            for event in stream:
                if event.type != "content.delta":
                    continue
                try:
                    partial = jiter.from_json(event.snapshot.encode(), partial_mode="trailing-strings")
                except ValueError:
                    continue
                if not isinstance(partial, dict):
                    continue
                markdown = to_markdown(partial)
                if markdown == sent:
                    continue
                if markdown.startswith(sent):
                    yield sse({"append": markdown[len(sent):]})
                else:
                    yield sse({"replace": markdown})
                sent = markdown

            final = stream.get_final_completion().choices[0].message.parsed
            if final is not None:
                markdown = to_markdown(final.model_dump())
                if markdown != sent:
                    yield sse({"replace": markdown})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# Voice transcription
# ---------------------------------------------------------------------------

# Keep uploads under ~4.4 MB (Vercel's limit was 4.5 MB; Lambda's is about 6 MB).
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


# ---------------------------------------------------------------------------
# Health check and static frontend
# ---------------------------------------------------------------------------

@app.get("/health")
def health_check():
    """Health check endpoint (used for local Docker; Lambda does not invoke it)"""
    return {"status": "healthy"}


# Serve static files (our Next.js export) - MUST BE LAST!
static_path = Path("static")
if static_path.exists():
    @app.get("/")
    async def serve_root():
        return FileResponse(static_path / "index.html")

    app.mount("/", StaticFiles(directory="static", html=True), name="static")
