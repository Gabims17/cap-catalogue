"""Gemini vision call: identify a football club from a cap photo.

Uses the current unified SDK `google-genai` (imported as `from google import
genai`), NOT the deprecated `google-generativeai` / `GenerativeModel` pattern.

The model is asked for STRICT JSON via a response schema so the draft parses
reliably. Everything it returns is a *guess* the user will review and correct in
the UI — title counts and founding years especially are often wrong.
"""

from __future__ import annotations

import json
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

# Current fast multimodal model. Model names change frequently — verified against
# the Gemini API docs at build time.
MODEL = "gemini-2.5-flash"

# JSON schema handed to Gemini's structured-output mode. Keeps honours as a real
# array of objects so we get clean rows, not prose.
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "city": {"type": "string"},
        "region_state": {"type": "string"},
        "country": {"type": "string"},
        "continent": {"type": "string"},
        "founded_year": {"type": "integer"},
        "stadium_name": {"type": "string"},
        "stadium_city": {"type": "string"},
        "honours": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "competition": {"type": "string"},
                    "titles_count": {"type": "integer"},
                    "most_recent_year": {"type": "integer"},
                    "is_major": {"type": "boolean"},
                },
                "required": ["competition"],
            },
        },
        "fun_facts": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["name"],
}

PROMPT = (
    "You are a football (soccer) club expert. This image shows a supporter's cap "
    "(baseball cap) for a football club. Identify the club from the crest, colours "
    "and any text.\n\n"
    "Return a DRAFT profile of the club as JSON matching the provided schema:\n"
    "- name, city, region_state (province/state), country, continent\n"
    "- founded_year (the year the club was founded)\n"
    "- stadium_name and stadium_city (their main home stadium)\n"
    "- honours: a list of notable competitions the club has won. For each give "
    "competition name, titles_count (how many times won), most_recent_year, and "
    "is_major=true for the club's principal/most prestigious titles (top-flight "
    "league, primary domestic cup, major continental/world titles) and false for "
    "minor ones.\n"
    "- fun_facts: 1 to 2 short interesting facts.\n\n"
    "Fill every field you reasonably can. If you are unsure of the exact club, give "
    "your best guess. These values will be reviewed and corrected by a human, so "
    "prefer a plausible best guess over leaving fields blank."
)


class GeminiError(RuntimeError):
    """Raised when the vision call cannot be completed."""


def _client() -> genai.Client:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise GeminiError(
            "GEMINI_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return genai.Client(api_key=api_key)


def recognise_cap(image_bytes: bytes, mime_type: str = "image/jpeg") -> dict:
    """Send the cap image to Gemini and return a parsed draft club profile.

    The returned dict always has the expected keys (honours as a list, fun_facts
    as a single string joined for the text field). Raises GeminiError on failure
    so the UI can show a message instead of crashing.
    """
    client = _client()
    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=[
                PROMPT,
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=RESPONSE_SCHEMA,
            ),
        )
    except Exception as exc:  # network, auth, quota, etc.
        raise GeminiError(f"Gemini request failed: {exc}") from exc

    raw = (response.text or "").strip()
    if not raw:
        raise GeminiError("Gemini returned an empty response.")

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GeminiError(f"Could not parse Gemini JSON: {exc}\n\n{raw[:500]}") from exc

    return _normalise(data)


def _normalise(data: dict) -> dict:
    """Coerce Gemini's output into the shape the form expects."""
    honours = data.get("honours") or []
    clean_honours = []
    for h in honours:
        if not isinstance(h, dict):
            continue
        clean_honours.append(
            {
                "competition": h.get("competition", ""),
                "titles_count": h.get("titles_count"),
                "most_recent_year": h.get("most_recent_year"),
                "is_major": bool(h.get("is_major", False)),
            }
        )

    fun_facts = data.get("fun_facts")
    if isinstance(fun_facts, list):
        fun_facts = "\n".join(str(f) for f in fun_facts if f)
    elif fun_facts is None:
        fun_facts = ""

    return {
        "name": data.get("name", "") or "",
        "city": data.get("city", "") or "",
        "region_state": data.get("region_state", "") or "",
        "country": data.get("country", "") or "",
        "continent": data.get("continent", "") or "",
        "founded_year": data.get("founded_year"),
        "stadium_name": data.get("stadium_name", "") or "",
        "stadium_city": data.get("stadium_city", "") or "",
        "fun_facts": str(fun_facts),
        "honours": clean_honours,
    }
