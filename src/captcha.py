import asyncio
import logging
import random

import cv2
import ddddocr
import numpy as np
from playwright.async_api import Page
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from .config import CAPTCHA_TIMEOUT, SLIDER_MAX_ATTEMPTS

logger = logging.getLogger("captcha")


class SliderCaptchaSolver:
    """Slider puzzle CAPTCHA solver dengan ddddocr + human-like trajectory."""

    def __init__(self, page: Page):
        self.page = page
        self._ocr = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)

    async def solve(self) -> bool:
        for attempt in range(1, SLIDER_MAX_ATTEMPTS + 1):
            logger.info(
                "Menyelesaikan slider CAPTCHA (percobaan %d/%d)...",
                attempt,
                SLIDER_MAX_ATTEMPTS,
            )

            modal = self.page.locator(
                'text="Please drag the slider to complete the image"'
            ).first

            try:
                await modal.wait_for(state="visible", timeout=CAPTCHA_TIMEOUT)
            except PlaywrightTimeoutError:
                logger.info("Modal CAPTCHA tidak muncul, dianggap sudah lolos.")
                return True

            image_container = self.page.locator(
                '.captcha-image, canvas, [class*="puzzle"], [class*="captcha-img"]'
            ).first
            slider_handle = self.page.locator(
                '.slider-btn, [class*="slider"] button, [class*="slider-handle"], '
                '[class*="slide-verify"] [class*="block"]'
            ).first

            if await image_container.count() == 0 or await slider_handle.count() == 0:
                logger.error("Elemen CAPTCHA/slider tidak terdeteksi otomatis.")
                return False

            piece_el = self.page.locator(
                '.captcha-piece, .puzzle-piece, [class*="slice"], [class*="piece"]'
            ).first

            bg_bytes = await image_container.screenshot()

            if await piece_el.count() > 0:
                piece_bytes = await piece_el.screenshot()
                offset_x = self._detect_gap_ddddocr(piece_bytes, bg_bytes)
            else:
                offset_x = self._detect_gap_from_full_image(bg_bytes)

            if offset_x is None:
                logger.warning("Gagal mendeteksi posisi celah, mencoba ulang...")
                await asyncio.sleep(1)
                continue

            bg_box = await image_container.bounding_box()
            slider_box = await slider_handle.bounding_box()
            if not bg_box or not slider_box:
                return False

            img_width = bg_box["width"]
            drag_dist = (offset_x / img_width) * (
                bg_box["width"] - slider_box["width"]
            )
            logger.info(
                "Offset=%.1fpx, drag_dist=%.1fpx (img_w=%.1f)",
                offset_x,
                drag_dist,
                img_width,
            )

            await self._drag_human_like(slider_box, drag_dist)
            await asyncio.sleep(2)

            if not await modal.is_visible():
                logger.info("CAPTCHA berhasil diselesaikan.")
                return True

            logger.warning("CAPTCHA belum berhasil, mencoba ulang...")
            await asyncio.sleep(1)

        logger.error(
            "Gagal menyelesaikan CAPTCHA setelah %d percobaan.",
            SLIDER_MAX_ATTEMPTS,
        )
        return False

    # ==================== Deteksi celah ====================

    def _detect_gap_ddddocr(
        self, piece_bytes: bytes, bg_bytes: bytes
    ) -> int | None:
        """Deteksi posisi puzzle piece di dalam background menggunakan ddddocr."""
        try:
            res = self._ocr.slide_match(
                piece_bytes, bg_bytes, simple_target=False
            )
            target = res.get("target")
            if target:
                return int(target[0])
        except Exception as exc:
            logger.debug("slide_match simple_target=False gagal: %s", exc)

        try:
            res = self._ocr.slide_match(
                piece_bytes, bg_bytes, simple_target=True
            )
            target = res.get("target")
            if target:
                return int(target[0])
        except Exception as exc:
            logger.debug("slide_match simple_target=True gagal: %s", exc)

        return None

    def _detect_gap_from_full_image(self, img_bytes: bytes) -> int | None:
        """
        Fallback jika puzzle piece menyatu di dalam satu canvas/gambar.
        Gunakan edge + contour untuk menemukan celah puzzle.
        """
        img = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return None

        h, w = img.shape[:2]
        edges = cv2.Canny(img, 80, 180)
        contours, _ = cv2.findContours(
            edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        candidates = []
        for c in contours:
            x, y, cw, ch = cv2.boundingRect(c)
            area = cw * ch
            aspect = cw / max(ch, 1)
            if (
                h * w * 0.005 < area < h * w * 0.08
                and 0.6 < aspect < 1.6
                and w * 0.15 < x < w * 0.9
                and h * 0.1 < y < h * 0.85
            ):
                candidates.append((area, x))

        if not candidates:
            return None

        candidates.sort(key=lambda t: t[0], reverse=True)
        return candidates[0][1]

    # ==================== Trajektori human-like ====================

    async def _drag_human_like(self, slider_box, distance: float) -> None:
        """
        Simulasi drag dengan kurva Bézier kuadratik, ease-in-out timing,
        overshoot kecil + koreksi, dan micro-jitter vertikal.
        """
        start_x = slider_box["x"] + slider_box["width"] / 2
        start_y = slider_box["y"] + slider_box["height"] / 2
        distance = max(10, distance)

        overshoot_px = random.uniform(2, 6) if distance > 80 else 0
        total_dist = distance + overshoot_px
        final_dist = distance

        ctrl_x = start_x + total_dist * random.uniform(0.35, 0.65)
        ctrl_y = start_y + random.uniform(-12, 12)

        points = []
        steps = max(25, int(total_dist / 6))

        for i in range(steps + 1):
            t = i / steps
            eased = t * t * (3 - 2 * t)
            x = (
                (1 - eased) ** 2 * start_x
                + 2 * (1 - eased) * eased * ctrl_x
                + eased**2 * (start_x + total_dist)
            )
            y = (
                (1 - eased) ** 2 * start_y
                + 2 * (1 - eased) * eased * ctrl_y
                + eased**2 * start_y
            )
            y += random.uniform(-0.8, 0.8)
            points.append((x, y))

        await self.page.mouse.move(start_x, start_y)
        await self.page.mouse.down()
        await asyncio.sleep(random.uniform(0.08, 0.18))

        for x, y in points:
            await self.page.mouse.move(x, y, steps=1)
            await asyncio.sleep(random.uniform(0.008, 0.025))

        if overshoot_px > 0:
            await asyncio.sleep(random.uniform(0.1, 0.2))
            correction_x = start_x + final_dist
            await self.page.mouse.move(correction_x, start_y, steps=4)
            await asyncio.sleep(random.uniform(0.05, 0.1))

        await self.page.mouse.up()
