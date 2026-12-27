import base64
import logging
import os
import re
from statistics import median

import cv2
import numpy as np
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

# Model besar (lebih akurat, lebih lambat) → prioritas pertama
# flash-lite → fallback jika model besar gagal
_MODEL_CANDIDATES = [
    os.getenv("GEMINI_MODEL", "gemini-3.6-flash"),
    "gemini-3.6-flash",
    "gemini-3.5-flash-lite",
]

DARK_MEAN_THRESHOLD = 130
LOW_STD_THRESHOLD = 40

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


def _enhance_image(image_path: str) -> bytes | None:
    img = cv2.imread(image_path, cv2.IMREAD_COLOR)
    if img is None:
        return None

    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l)
    enhanced = cv2.cvtColor(cv2.merge([l_enhanced, a, b]), cv2.COLOR_LAB2BGR)

    gamma = 0.65
    inv_gamma = 1.0 / gamma
    table = np.array(
        [((i / 255.0) ** inv_gamma) * 255 for i in np.arange(256)]
    ).astype("uint8")
    enhanced = cv2.LUT(enhanced, table)

    blur = cv2.GaussianBlur(enhanced, (0, 0), 1.5)
    enhanced = cv2.addWeighted(enhanced, 1.6, blur, -0.6, 0)

    ok, buf = cv2.imencode(".png", enhanced)
    if not ok:
        return None
    return buf.tobytes()


def _needs_enhancement(image_path: str) -> bool:
    gray = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)
    if gray is None:
        return False
    mean = gray.mean()
    std = gray.std()
    need = (mean < DARK_MEAN_THRESHOLD) or (std < LOW_STD_THRESHOLD)
    logger.info(
        "Image stats: mean=%.1f std=%.1f → enhance=%s", mean, std, need
    )
    return need


def _one_call(model: str, image_bytes: bytes) -> int | None:
    try:
        resp = _CLIENT.models.generate_content(
            model=model,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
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
                return None
            return val
        logger.warning("Model %s mengembalikan teks non-angka: %r", model, text)
        return None
    except Exception as exc:
        logger.warning("Gemini model %s gagal: %s", model, exc)
        return None


def ask_slider_distance_gemini(
    image_path: str,
    model: str | None = None,
    samples: int = 2,
    always_enhance: bool = False,
) -> int | None:
    if _CLIENT is None:
        logger.warning("Gemini client tidak tersedia (API key kosong/invalid).")
        return None

    needs_enhance = always_enhance or _needs_enhancement(image_path)
    if needs_enhance:
        enhanced_bytes = _enhance_image(image_path)
        if enhanced_bytes is not None:
            image_bytes = enhanced_bytes
            logger.info("Mengirim versi ENHANCED ke AI (%d bytes)", len(image_bytes))
        else:
            image_bytes = base64.b64decode(_encode(image_path))
            logger.warning("Enhancement gagal, kirim original ke AI")
    else:
        image_bytes = base64.b64decode(_encode(image_path))
        logger.info("Mengirim versi ORIGINAL ke AI (sudah cukup terang)")

    models = [model] if model else _MODEL_CANDIDATES
    results: list[int] = []

    for attempt_idx in range(samples):
        # Selalu pakai model prioritas (biasanya gemini-3.6-flash)
        # Fallback ke model berikutnya hanya jika model utama gagal.
        m = models[0] if results == [] or attempt_idx == 0 else models[0]
        if not m:
            continue
        val = _one_call(m, image_bytes)
        if val is None and len(models) > 1:
            # Coba model fallback jika model utama gagal
            logger.warning("Model %s gagal, coba fallback %s", m, models[1])
            val = _one_call(models[1], image_bytes)
            if val is not None:
                logger.info(
                    "AI sample %d/%d (fallback=%s): %d px",
                    attempt_idx + 1, samples, models[1], val,
                )
                results.append(val)
                continue
        if val is not None:
            logger.info(
                "AI sample %d/%d (model=%s): %d px",
                attempt_idx + 1, samples, m, val,
            )
            results.append(val)

    if not results:
        logger.warning("Semua sampel AI gagal.")
        return None

    if len(results) == 1:
        return results[0]

    med = int(median(results))
    spread = max(results) - min(results)
    logger.info(
        "AI multi-sample: results=%s → median=%d (spread=%d)",
        results, med, spread,
    )

    if spread > 30:
        logger.warning(
            "AI tidak yakin (spread=%d > 30 px), abaikan hasil.", spread
        )
        return None

    return med
