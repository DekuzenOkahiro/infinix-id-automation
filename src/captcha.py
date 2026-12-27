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

            # Tunggu gambar CAPTCHA benar-benar selesai dirender
            await self.page.wait_for_timeout(800)

            image_container = self.page.locator(
                'canvas, .captcha-image img, img[class*="captcha"], '
                'img[src*="captcha"], [class*="captcha-img"]'
            ).first

            if await image_container.count() == 0:
                logger.error("Elemen gambar CAPTCHA tidak ditemukan.")
                return False

            await image_container.wait_for(state="visible", timeout=CAPTCHA_TIMEOUT)

            bg_box = await image_container.bounding_box()
            if not bg_box:
                logger.error("Bounding box gambar CAPTCHA tidak tersedia.")
                return False

            # Cari knob slider yang benar, bukan track/container
            slider_box = await self._get_slider_handle_box(bg_box)
            if slider_box is None:
                logger.error(
                    "Slider handle tidak ditemukan. "
                    "Kemungkinan selector menangkap track, bukan knob."
                )
                return False

            # Validasi: knob harus jauh lebih kecil daripada background
            if slider_box["width"] >= bg_box["width"] * 0.35:
                logger.error(
                    "Slider box terlalu lebar (%.1f >= %.1f). "
                    "Yang terambil kemungkinan track, bukan knob.",
                    slider_box["width"],
                    bg_box["width"],
                )
                return False

            bg_bytes = await image_container.screenshot()
            img = cv2.imdecode(
                np.frombuffer(bg_bytes, np.uint8), cv2.IMREAD_GRAYSCALE
            )
            if img is None:
                logger.error("Gagal decode gambar CAPTCHA.")
                return False

            original_width = img.shape[1]

            piece_el = self.page.locator(
                '.captcha-piece, .puzzle-piece, [class*="slice"], [class*="piece"]'
            ).first

            offset_x = None
            piece_start_css = 0.0

            if await piece_el.count() > 0:
                try:
                    if await piece_el.is_visible():
                        piece_box = await piece_el.bounding_box()
                        if piece_box:
                            piece_start_css = max(
                                0.0, piece_box["x"] - bg_box["x"]
                            )
                        piece_bytes = await self._screenshot_locator(piece_el)
                        offset_x = self._detect_gap_ddddocr(
                            piece_bytes, bg_bytes
                        )
                except Exception as exc:
                    logger.debug("Gagal mengambil puzzle piece: %s", exc)

            if offset_x is None:
                offset_x = self._detect_gap_from_full_image(bg_bytes)

            if offset_x is None:
                logger.warning(
                    "Gagal mendeteksi posisi celah, mencoba ulang..."
                )
                await asyncio.sleep(1)
                continue

            # Konversi offset dari piksel bitmap screenshot ke CSS pixel
            display_scale = bg_box["width"] / original_width
            gap_css_x = offset_x * display_scale

            drag_dist = gap_css_x - piece_start_css
            drag_dist = max(10.0, drag_dist)

            logger.info(
                "offset_px=%.1f, original_w=%.1f, display_w=%.1f, "
                "scale=%.3f, gap_css=%.1f, piece_start_css=%.1f, "
                "drag_dist=%.1f",
                offset_x,
                original_width,
                bg_box["width"],
                display_scale,
                gap_css_x,
                piece_start_css,
                drag_dist,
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

    # ==================== Helper slider ====================

    async def _get_slider_handle_box(self, bg_box):
        """
        Cari elemen knob slider yang benar.
        Menolak kandidat yang terlalu lebar (track/container).
        """
        candidates = [
            ".slider-btn",
            ".slider-handle",
            ".captcha-slider-btn",
            ".slide-verify-block",
            '[class*="slider"] [class*="btn"]',
            '[class*="slider"] [class*="handle"]',
            '[class*="slider"] [class*="block"]',
            '[class*="slide"] [class*="block"]',
        ]

        best_box = None

        for sel in candidates:
            loc = self.page.locator(sel).first
            if await loc.count() == 0:
                continue
            if not await loc.is_visible():
                continue

            box = await loc.bounding_box()
            if not box:
                continue
            if box["width"] <= 0 or box["height"] <= 0:
                continue

            # Tolak elemen yang terlalu lebar; itu biasanya track
            if box["width"] >= bg_box["width"] * 0.35:
                logger.debug(
                    "Kandidat '%s' ditolak: w=%.1f (track?)",
                    sel,
                    box["width"],
                )
                continue

            logger.info(
                "Kandidat slider '%s' -> x=%.1f y=%.1f w=%.1f h=%.1f",
                sel,
                box["x"],
                box["y"],
                box["width"],
                box["height"],
            )

            # Pilih knob paling kecil
            if best_box is None or box["width"] < best_box["width"]:
                best_box = box

        return best_box

    async def _screenshot_locator(self, locator) -> bytes:
        """Screenshot locator dengan transparansi bila didukung."""
        try:
            return await locator.screenshot(omit_background=True)
        except TypeError:
            return await locator.screenshot()

    # ==================== Deteksi celah ====================

    def _detect_gap_ddddocr(
        self, piece_bytes: bytes, bg_bytes: bytes
    ) -> int | None:
        """Deteksi posisi puzzle piece di dalam background menggunakan ddddocr."""
        for simple_target in (False, True):
            try:
                res = self._ocr.slide_match(
                    piece_bytes,
                    bg_bytes,
                    simple_target=simple_target,
                )
                logger.info(
                    "ddddocr simple_target=%s -> %s",
                    simple_target,
                    res,
                )
                target = res.get("target")
                if target:
                    return int(target[0])
            except Exception as exc:
                logger.debug(
                    "slide_match simple_target=%s gagal: %s",
                    simple_target,
                    exc,
                )

        return None

    def _detect_gap_from_full_image(self, img_bytes: bytes) -> int | None:
        """
        Fallback jika puzzle piece menyatu di dalam satu canvas/gambar.
        Gunakan edge + contour untuk menemukan celah puzzle.
        """
        img = cv2.imdecode(
            np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_GRAYSCALE
        )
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
        Trajektori: cepat di awal (sprint), lalu pelan di akhir (fine-tune).
        """
        start_x = slider_box["x"] + slider_box["width"] / 2
        start_y = slider_box["y"] + slider_box["height"] / 2
        distance = max(10.0, float(distance))

        await self.page.mouse.move(start_x, start_y)
        await self.page.mouse.down()
        await asyncio.sleep(random.uniform(0.08, 0.16))

        # Fase 1: sprint cepat, 65-78% jarak
        fast_dist = distance * random.uniform(0.65, 0.78)
        fast_steps = max(10, int(fast_dist / 8))

        for i in range(1, fast_steps + 1):
            t = i / fast_steps
            eased = 1 - (1 - t) ** 2
            x = start_x + fast_dist * eased
            y = start_y + random.uniform(-1.5, 1.5)
            await self.page.mouse.move(x, y, steps=1)
            await asyncio.sleep(random.uniform(0.008, 0.018))

        await asyncio.sleep(random.uniform(0.12, 0.25))

        # Fase 2: fine-tune sisa jarak dengan pelan
        remain = distance - fast_dist
        fine_steps = max(12, int(remain / 2.5))
        base_x = start_x + fast_dist

        for i in range(1, fine_steps + 1):
            t = i / fine_steps
            x = base_x + remain * (1 - (1 - t) ** 3)
            y = start_y + random.uniform(-0.8, 0.8)
            await self.page.mouse.move(x, y, steps=1)
            await asyncio.sleep(random.uniform(0.02, 0.045))

        await self.page.mouse.up()
