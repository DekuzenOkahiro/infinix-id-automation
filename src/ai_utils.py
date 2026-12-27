import base64
import logging
import os
import re

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

logger = logging.getLogger("ai_utils")

_CLIENT = None
_KEY = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
if _KEY:
    try:
        _CLIENT = genai.Client(api_key=_KEY)
    except Exception as exc:
        logger.warning("Gagal inisialisasi Gemini client: %s", exc)

# Model ID diperbarui: gemini-2.5-flash sudah tidak tersedia untuk user baru.
_MODEL_CANDIDATES = [
    os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
    "gemini-3.5-flash-lite",
    "gemini-3.6-flash",
]

_PROMPT = (
    "This image is a slider puzzle CAPTCHA. "
    "On the left side there is a small puzzle piece (an irregular cut-out shape). "
    "Somewhere to the right there is a dark gap/hole of the same shape "
    "where the piece is supposed to fit. "
    "Estimate the horizontal distance in pixels from the LEFT edge of "
    "the puzzle piece to the LEFT edge of the gap. "
    "The movement is horizontal only. Return ONLY a single integer. "
    "No units, no explanation, no extra text. "
    "If unsure, give your best estimate."
)


def _encode(image_path: str) -> str:
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def ask_slider_distance_gemini(image_path: str, model: str | None = None) -> int | None:
    """Kembalikan jarak drag dalam piksel (koordinat screenshot), atau None."""
    if _CLIENT is None:
        logger.warning("Gemini client tidak tersedia (API key kosong/invalid).")
        return None

    b64 = _encode(image_path)
    image_bytes = base64.b64decode(b64)

    models = [model] if model else _MODEL_CANDIDATES

    for m in models:
        if not m:
            continue
        try:
            resp = _CLIENT.models.generate_content(
                model=m,
                contents=[
                    types.Part.from_bytes(
                        data=image_bytes,
                        mime_type="image/png",
                    ),
                    types.Part.from_text(text=_PROMPT),
                ],
                config=types.GenerateContentConfig(
                    temperature=0,
                    max_output_tokens=200,  # dinaikkan agar tidak terpotong token thinking
                    # JANGAN set thinking_budget=0 untuk Gemini 3.x (400 INVALID_ARGUMENT)
                ),
            )
            text = (resp.text or "").strip()
            match = re.search(r"-?\d+", text)
            if match:
                return int(match.group(0))
            logger.warning("Model %s mengembalikan teks non-angka: %r", m, text)
        except Exception as exc:
            logger.warning("Gemini model %s gagal: %s", m, exc)
            continue
    return None
