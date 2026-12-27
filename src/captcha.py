import asyncio
import hashlib
import logging
import os
import random
import tempfile

import cv2
import ddddocr
import numpy as np
from playwright.async_api import Page
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from .config import CAPTCHA_TIMEOUT, SLIDER_MAX_ATTEMPTS

try:
    from .ai_utils import ask_slider_distance_gemini
    AI_AVAILABLE = True
except Exception as _exc:  # noqa
    AI_AVAILABLE = False
    logging.getLogger("captcha").warning("ai_utils tidak tersedia: %s", _exc)

logger = logging.getLogger("captcha")

DEBUG_DIR = "/tmp/captcha_debug"
AI_MIN_DIST = 15
AI_MAX_DIST = 280

# ===== Konstanta drag (dari automation_patterns.py) =====
DRAG_STEPS = 15
DRAG_DELAY_MIN = 0.02
DRAG_DELAY_MAX = 0.06
DRAG_JITTER_Y = 2.0
DRAG_FINAL_DELAY = 0.1

# ===== Threshold kepercayaan lokal =====
LOCAL_TRUST_THRESHOLD = 0.80


class SliderCaptchaSolver:
    """Slider puzzle CAPTCHA solver untuk widget slide-verify Infinix."""

    LOCAL_CONF_THRESHOLD = 0.50
    OFFSET_CANDIDATES = [0, 0, 0, -5, 5, -10, 10, -15]
    CORROBORATION_TOL = 6
    LOCAL_AI_AGREE_TOL = 10

    def __init__(self, page: Page):
        self.page = page
        self._ocr = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)
        self._last_img_hash = None

    async def solve(self) -> bool:
        os.makedirs(DEBUG_DIR, exist_ok=True)

        for attempt in range(1, SLIDER_MAX_ATTEMPTS + 1):
            logger.info("=== CAPTCHA attempt %d/%d ===", attempt, SLIDER_MAX_ATTEMPTS)

            modal = self.page.locator(
                'text="Please drag the slider to complete the image"'
            ).first

            try:
                await modal.wait_for(state="visible", timeout=CAPTCHA_TIMEOUT)
            except PlaywrightTimeoutError:
                logger.info("Modal CAPTCHA tidak muncul, sudah lolos.")
                return True

            await self.page.wait_for_timeout(800)

            canvas = await self._find_canvas()
            if canvas is None:
                logger.error("Canvas CAPTCHA tidak ditemukan.")
                return False

            await self._wait_canvas_ready(canvas)

            bg_box = await canvas.bounding_box()
            if not bg_box:
                logger.error("Bounding box canvas tidak tersedia.")
                return False

            knob_box = await self._find_knob()
            if knob_box is None:
                logger.error("Knob slider tidak ditemukan.")
                return False

            bg_bytes = await canvas.screenshot()

            img_hash = hashlib.md5(bg_bytes).hexdigest()[:12]
            duplicate = (img_hash == self._last_img_hash)
            self._last_img_hash = img_hash

            gray = cv2.imdecode(
                np.frombuffer(bg_bytes, np.uint8), cv2.IMREAD_GRAYSCALE
            )
            if gray is None:
                logger.error("Gagal decode gambar CAPTCHA.")
                return False

            debug_path = f"{DEBUG_DIR}/attempt{attempt}.png"
            try:
                with open(debug_path, "wb") as f:
                    f.write(bg_bytes)
                logger.info(
                    "Debug: %s (hash=%s dup=%s mean=%.1f std=%.1f)",
                    debug_path, img_hash, duplicate, gray.mean(), gray.std(),
                )
            except Exception as exc:
                logger.debug("Gagal simpan debug screenshot: %s", exc)

            if duplicate:
                logger.warning(
                    "Puzzle SAMA dengan attempt sebelumnya (hash=%s) — "
                    "refresh ikon kemungkinan tidak berfungsi. "
                    "Refresh biasa, tanpa reload halaman.",
                    img_hash,
                )
                await self._refresh_captcha()
                continue

            original_width = gray.shape[1]
            display_scale = bg_box["width"] / original_width

            hole_x, piece_x, confidence = self._detect_hole_and_piece(gray)

            # Kumpulkan kandidat lokal (jika ada)
            local_dist = None
            if (
                hole_x is not None
                and piece_x is not None
                and confidence >= self.LOCAL_CONF_THRESHOLD
            ):
                local_dist = hole_x - piece_x
                logger.info(
                    "Lokal kandidat: hole=%s piece=%s conf=%.2f → %d px",
                    hole_x, piece_x, confidence, local_dist,
                )

            # ===== PRIORITAS LOKAL =====
            ai_dist = None
            if local_dist is None or confidence < LOCAL_TRUST_THRESHOLD:
                logger.info(
                    "Konsultasi AI (lokal=%s conf=%.2f)...",
                    local_dist, confidence,
                )
                ai_dist = await self._ai_detect_drag_distance(bg_bytes)
            else:
                logger.info(
                    "Lokal conf=%.2f >= %.2f — SKIP AI, pakai lokal.",
                    confidence, LOCAL_TRUST_THRESHOLD,
                )

            source = None
            drag_px = None

            if local_dist is not None and confidence >= LOCAL_TRUST_THRESHOLD:
                drag_px = local_dist
                source = "local-high"
                if ai_dist is not None:
                    logger.info(
                        "Lokal (%d, conf=%.2f) vs AI (%d) — selisih %d px, "
                        "PAKAI LOKAL (conf tinggi)",
                        local_dist, confidence, ai_dist,
                        abs(local_dist - ai_dist),
                    )
            elif ai_dist is not None:
                drag_px = ai_dist
                source = "ai"
                if local_dist is not None:
                    logger.info(
                        "AI (%d) vs Lokal (%d, conf=%.2f) — selisih %d px, pakai AI",
                        ai_dist, local_dist, confidence,
                        abs(local_dist - ai_dist),
                    )
            elif local_dist is not None:
                drag_px = local_dist
                source = "local-fallback"
                logger.warning(
                    "AI gagal, pakai lokal %d px (conf=%.2f)",
                    local_dist, confidence,
                )
            else:
                logger.warning("Lokal & AI gagal, refresh CAPTCHA.")
                await self._refresh_captcha()
                continue

            offset = self.OFFSET_CANDIDATES[
                (attempt - 1) % len(self.OFFSET_CANDIDATES)
            ]
            drag_px = max(15, int(round(drag_px + offset)))
            drag_dist = drag_px * display_scale

            logger.info(
                "source=%s offset=%d drag_px=%d drag_dist=%.1f",
                source, offset, drag_px, drag_dist,
            )

            await self._drag_slider_human_like(knob_box, drag_dist)
            await asyncio.sleep(2.5)

            if not await modal.is_visible():
                logger.info("✅ CAPTCHA berhasil diselesaikan.")
                return True

            logger.warning("CAPTCHA belum berhasil, refresh untuk coba lagi...")
            await self._refresh_captcha()

        logger.error(
            "❌ Gagal menyelesaikan CAPTCHA setelah %d percobaan.",
            SLIDER_MAX_ATTEMPTS,
        )
        return False

    # ==================== AI fallback ====================

    async def _ai_detect_drag_distance(self, canvas_bytes: bytes):
        if not AI_AVAILABLE:
            logger.warning("ai_utils tidak tersedia, AI fallback dilewati.")
            return None

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp.write(canvas_bytes)
            tmp_path = tmp.name

        try:
            dist = ask_slider_distance_gemini(tmp_path, samples=1)
            if dist is None:
                return None
            dist = int(dist)

            if dist < AI_MIN_DIST or dist > AI_MAX_DIST:
                logger.warning(
                    "AI jarak di luar batas wajar: %d px (range %d-%d). Abaikan.",
                    dist, AI_MIN_DIST, AI_MAX_DIST,
                )
                return None

            logger.info("Jarak dari AI: %d px", dist)
            return dist
        except Exception as e:
            logger.error("Exception AI: %s", e)
            return None
        finally:
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

    # ==================== Pencarian elemen ====================

    async def _find_canvas(self):
        selectors = [
            "canvas.slide-verify-block",
            '[class*="slide-verify"] canvas',
            "canvas",
        ]
        for sel in selectors:
            loc = self.page.locator(sel).first
            if await loc.count() == 0:
                continue
            try:
                if not await loc.is_visible():
                    continue
                box = await loc.bounding_box()
                if box and box["width"] > 100 and box["height"] > 50:
                    cls = await loc.get_attribute("class") or ""
                    logger.info(
                        "Canvas dipilih: selector=%r class=%r box=%s",
                        sel, cls[:60], box,
                    )
                    return loc
            except Exception:
                continue
        return None

    async def _wait_canvas_ready(self, canvas, timeout_ms: int = 8000) -> None:
        """
        PATCH 1:
        - Threshold std 25 → 15.
        - Sampling JS i += 400 → i += 100.
        """
        loop = asyncio.get_event_loop()
        deadline = loop.time() + timeout_ms / 1000
        last_stats = None

        while loop.time() < deadline:
            try:
                stats = await canvas.evaluate(
                    """c => {
                        try {
                            const ctx = c.getContext('2d');
                            const d = ctx.getImageData(0, 0, c.width, c.height).data;
                            let sum = 0, sumSq = 0, n = 0;
                            let dark = 0, bright = 0;
                            for (let i = 0; i < d.length; i += 100) {
                                const r = d[i], g = d[i+1], b = d[i+2];
                                const lum = 0.299*r + 0.587*g + 0.114*b;
                                sum += lum;
                                sumSq += lum * lum;
                                if (lum < 80) dark++;
                                if (lum > 150) bright++;
                                n++;
                            }
                            const mean = sum / n;
                            const variance = (sumSq / n) - (mean * mean);
                            const std = Math.sqrt(Math.max(0, variance));
                            return {
                                mean: mean,
                                std: std,
                                darkRatio: dark / n,
                                brightRatio: bright / n,
                            };
                        } catch (e) { return {std: -1}; }
                    }"""
                )
            except Exception:
                await self.page.wait_for_timeout(1500)
                return

            last_stats = stats
            if stats.get("std", -1) == -1:
                await self.page.wait_for_timeout(1500)
                return

            std = stats.get("std", 0)
            dark = stats.get("darkRatio", 0)
            bright = stats.get("brightRatio", 0)

            if std > 15 and (dark > 0.01 or bright > 0.01):
                logger.info(
                    "Canvas ready: mean=%.1f std=%.1f dark=%.2f bright=%.2f",
                    stats["mean"], std, dark, bright,
                )
                return

            await self.page.wait_for_timeout(200)

        logger.warning(
            "Canvas belum siap setelah %d ms, stats terakhir: %s",
            timeout_ms, last_stats,
        )

    async def _find_knob(self):
        knob = self.page.locator(".slide-verify-slider-mask-item").first
        if await knob.count() == 0:
            return None
        try:
            if not await knob.is_visible():
                return None
            box = await knob.bounding_box()
            if box and box["width"] > 0 and box["height"] > 0:
                return box
        except Exception:
            return None
        return None

    async def _refresh_captcha(self) -> None:
        try:
            refresh = self.page.locator(".slide-verify-refresh-icon").first
            if await refresh.count() > 0 and await refresh.is_visible():
                await refresh.click()
                logger.info("CAPTCHA di-refresh via ikon.")
                await asyncio.sleep(2.0)
                return
        except Exception as e:
            logger.debug("Refresh ikon gagal: %s", e)

        logger.info("Menunggu auto-refresh CAPTCHA...")
        await asyncio.sleep(2.5)

    # ==================== Deteksi ====================

    def _detect_hole_and_piece(self, gray):
        piece = self._find_piece(gray)
        if piece is None:
            return None, None, 0.0

        piece_x, piece_box = piece
        pw = piece_box[2]
        logger.info("Piece: x=%d box=%s", piece_x, piece_box)

        template = self._extract_piece_template(gray, piece_box)
        if template is None:
            return None, piece_x, 0.0

        cv2_x, cv2_conf = self._find_hole_via_template(gray, template, piece_x)
        raw_dddd = self._find_hole_via_ddddocr(gray, template, piece_x)

        # PATCH 3: dddd_x = raw_dddd (tidak di-adjust)
        dddd_x = raw_dddd
        if raw_dddd is not None:
            logger.info(
                "dddd raw=%s -> adjusted=%s (tidak di-adjust)", raw_dddd, dddd_x
            )

        if cv2_x is not None and cv2_conf >= 0.80:
            return cv2_x, piece_x, cv2_conf

        if (
            cv2_x is not None
            and dddd_x is not None
            and abs(cv2_x - dddd_x) <= self.CORROBORATION_TOL
        ):
            conf = max(cv2_conf, 0.88)
            logger.info(
                "cv2 & dddd cocok (selisih %d px) → conf=%.2f",
                abs(cv2_x - dddd_x), conf,
            )
            return cv2_x, piece_x, conf

        if dddd_x is not None:
            return dddd_x, piece_x, 0.60

        if cv2_x is not None:
            return cv2_x, piece_x, cv2_conf

        return None, piece_x, 0.0

    def _find_piece(self, gray):
        """
        Cari piece di sisi kiri canvas.

        PATCH A:
        - Filter dilonggarkan: x <= 60 (dari 25), ukuran 20-80 (dari 25-70),
          aspect 0.4-2.5 (dari 0.55-1.8), y 0.02-0.98 (dari 0.05-0.95).
        - Debug log: top-5 kandidat contour per Canny threshold.
        - Invert jika background terang (mean > 120).
        """
        h, w = gray.shape[:2]

        work = gray
        if gray.mean() > 120:
            logger.info(
                "Background terang (mean=%.1f) → invert untuk Canny",
                gray.mean(),
            )
            work = 255 - gray

        for low, high in [(50, 150), (80, 180), (30, 100), (100, 200)]:
            edges = cv2.Canny(work, low, high)
            kernel = np.ones((3, 3), np.uint8)
            edges = cv2.dilate(edges, kernel, iterations=1)

            contours, _ = cv2.findContours(
                edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )

            # Kumpulkan semua kandidat (area >= 400)
            candidates = []
            for c in contours:
                x, y, cw, ch = cv2.boundingRect(c)
                area = cw * ch
                if area < 400:
                    continue
                candidates.append((area, x, y, cw, ch))

            candidates.sort(reverse=True)
            if candidates:
                logger.debug(
                    "Canny %d/%d: %d kandidat, top5=%s",
                    low, high, len(candidates), candidates[:5],
                )

            best = None
            for area, x, y, cw, ch in candidates:
                # FILTER DILONGGARKAN
                if x > 60:
                    continue
                if not (20 <= cw <= 80 and 20 <= ch <= 80):
                    continue
                aspect = cw / max(ch, 1)
                if not (0.4 <= aspect <= 2.5):
                    continue
                if not (h * 0.02 < y < h * 0.98):
                    continue

                if best is None or area > best[0]:
                    best = (area, x, y, cw, ch)

            if best is not None:
                _, x, y, cw, ch = best
                logger.info(
                    "Piece ditemukan (Canny %d/%d): x=%d y=%d w=%d h=%d",
                    low, high, x, y, cw, ch,
                )
                return x, (x, y, cw, ch)

        logger.warning("Piece tidak ditemukan di semua Canny threshold.")
        return None

    def _extract_piece_template(self, gray, piece_box):
        x, y, cw, ch = piece_box
        h, w = gray.shape[:2]
        x2 = min(w, x + cw)
        y2 = min(h, y + ch)
        if x2 - x < 10 or y2 - y < 10:
            return None
        return gray[y:y2, x:x2]

    def _find_hole_via_template(self, gray, piece_template, piece_x):
        h, w = gray.shape[:2]
        ph, pw = piece_template.shape[:2]

        search_start = piece_x + pw + 2
        if search_start >= w - pw:
            return None, 0.0

        search_region = gray[:, search_start:]

        try:
            res = cv2.matchTemplate(
                search_region, piece_template, cv2.TM_CCOEFF_NORMED
            )
            _, max_val, _, max_loc = cv2.minMaxLoc(res)
            candidate_x = max_loc[0] + search_start

            logger.info(
                "cv2.matchTemplate: x=%d conf=%.3f", candidate_x, max_val
            )
            return candidate_x, float(max_val)
        except Exception as e:
            logger.debug("Template match error: %s", e)
            return None, 0.0

    def _find_hole_via_ddddocr(self, gray, piece_template, piece_x):
        h, w = gray.shape[:2]
        ph, pw = piece_template.shape[:2]

        search_start = piece_x + pw + 2
        if search_start >= w - pw:
            return None

        search_region = gray[:, search_start:]

        try:
            ok1, piece_png = cv2.imencode(".png", piece_template)
            ok2, search_png = cv2.imencode(".png", search_region)
            if not (ok1 and ok2):
                return None

            for simple in (True, False):
                try:
                    res = self._ocr.slide_match(
                        piece_png.tobytes(),
                        search_png.tobytes(),
                        simple_target=simple,
                    )
                    target = res.get("target")
                    logger.info("ddddocr simple=%s: target=%s", simple, target)
                    if target:
                        # PATCH 3: target[0] sudah absolut
                        return int(target[0])
                except Exception as e:
                    logger.debug("ddddocr simple=%s: %s", simple, e)
        except Exception as e:
            logger.debug("ddddocr encode: %s", e)

        return None

    # ==================== Drag ====================

    async def _drag_slider_human_like(self, knob_box, target_offset_x: float) -> None:
        """
        Drag human-like dari automation_patterns.py (async wrapper).
        """
        start_x = knob_box["x"] + knob_box["width"] / 2
        start_y = knob_box["y"] + knob_box["height"] / 2
        target_offset_x = max(10.0, float(target_offset_x))

        await self.page.mouse.move(start_x, start_y)
        await self.page.mouse.down()

        steps = DRAG_STEPS
        for i in range(1, steps + 1):
            progress = i / steps
            eased = 1 - (1 - progress) ** 2
            next_x = start_x + (target_offset_x * eased)
            jitter_y = start_y + random.uniform(-DRAG_JITTER_Y, DRAG_JITTER_Y)

            await self.page.mouse.move(next_x, jitter_y)
            await asyncio.sleep(random.uniform(DRAG_DELAY_MIN, DRAG_DELAY_MAX))

        await self.page.mouse.move(start_x + target_offset_x, start_y)
        await asyncio.sleep(DRAG_FINAL_DELAY)
        await self.page.mouse.up()
        logger.info("Drag slider selesai (target=%.1f px).", target_offset_x)