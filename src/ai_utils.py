import base64
import logging
import os
import re

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

logger = logging.getLogger("ai_utils")

_CLIENT = None
_KEY = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
if _KEY:
    try:
        # Timeout panjang: model 3.8-flash bisa butuh 10-30 detik.
        # Default httpx read timeout = 5s → akan putus sebelum respons datang.
        transport = httpx.HTTPTransport(
            timeout=httpx.Timeout(connect=15.0, read=60.0, write=15.0, pool=15.0)
        )
        _CLIENT = genai.Client(
            api_key=_KEY,
            http_options=types.HttpOptions(
                httpx_client=httpx.Client(transport=transport)
            ),
        )
    except Exception as exc:
        logger.warning("Gagal inisialisasi Gemini client: %s", exc)

# Model utama: 3.8-flash (lebih akurat, lebih lambat)
# Fallback: 3.5-flash-lite (cepat, kurang akurat)
_MODEL_CANDIDATES = [
    os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]

_PROMPT = (
    "This image is a slider puzzle CAPTCHA. "
    "The image is small — usually 260 to 340 pixels wide. "
    "On the left side there is a small puzzle piece (an irregular cut-out shape). "
    "Somewhere to the right there is a dark gap/hole of the same shape "
    "where the piece is supposed to fit. "
    "Estimate the horizontal distance in pixels from the LEFT edge of "
    "the puzzle piece to the LEFT edge of the gap. "
    "The answer MUST be a number between 15 and 280. "
    "If you cannot see both the piece and the gap clearly, return -1. "
    "Return ONLY a single integer, no units, no explanation."
)


def _encode(image_path: str) -> str:
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def ask_slider_distance_gemini(
    image_path: str,
    model: str | None = None,
    samples: int = 1,
) -> int | None:
    if _CLIENT is None:
        logger.warning("Gemini client tidak tersedia (API key kosong/invalid).")
        return None

    image_bytes = base64.b64decode(_encode(image_path))
    logger.info("Mengirim gambar ke AI (%d bytes)", len(image_bytes))

    models = [model] if model else _MODEL_CANDIDATES
    results: list[int] = []

    for attempt_idx in range(samples):
        m = models[attempt_idx % len(models)]
        if not m:
            continue
        try:
            resp = _CLIENT.models.generate_content(
                model=m,
                contents=[
                    types.Part.from_bytes(
                        data=image_bytes, mime_type="image/png"
                    ),
                    types.Part.from_text(text=_PROMPT),
                ],
                config=types.GenerateContentConfig(
                    temperature=0,
                    max_output_tokens=200,
                ),
            )
            text = (resp.text or "").strip()
            match = re.search(r"-?\d+", text)
            if match:
                val = int(match.group(0))
                if val < 0:
                    logger.warning("Model %s: gambar tidak valid (return %d)", m, val)
                    continue
                logger.info("AI sample %d/%d (model=%s): %d px",
                            attempt_idx + 1, samples, m, val)
                results.append(val)
            else:
                logger.warning("Model %s: teks non-angka: %r", m, text)
        except Exception as exc:
            logger.warning("Gemini model %s gagal: %s", m, exc)
            continue

    if not results:
        logger.warning("Semua sampel AI gagal.")
        return None

    if len(results) == 1:
        return results[0]

    from statistics import median
    med = int(median(results))
    logger.info("AI median: %d (dari %s)", med, results)
    return med
