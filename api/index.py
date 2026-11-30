import json
import os
import jiter  # type: ignore  # installed with openai
from fastapi import FastAPI, Depends  # type: ignore
from fastapi.responses import StreamingResponse  # type: ignore
from pydantic import BaseModel, Field  # type: ignore
from fastapi_clerk_auth import ClerkConfig, ClerkHTTPBearer, HTTPAuthorizationCredentials  # type: ignore
from openai import OpenAI  # type: ignore

app = FastAPI()
clerk_config = ClerkConfig(jwks_url=os.getenv("CLERK_JWKS_URL"))
clerk_guard = ClerkHTTPBearer(clerk_config)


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


@app.post("/api")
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
        # markdown and send the browser whatever is new.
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
