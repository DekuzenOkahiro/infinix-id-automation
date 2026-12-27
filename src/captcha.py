import asyncio
import logging

import cv2
import numpy as np
from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError

from .config import CAPTCHA_TIMEOUT, SLIDER_MAX_ATTEMPTS

logger = logging.getLogger("captcha")


class SliderCaptchaSolver:
    def __init__(self, page: Page):
        self.page = page

    async def solve(self, allow_manual_fallback: bool = True) -> bool:
        for attempt in range(1, SLIDER_MAX_ATTEMPTS + 1):
            logger.info("Menyelesaikan slider CAPTCHA (percobaan %d/%d)...",
                        attempt, SLIDER_MAX_ATTEMPTS)

            modal = self.page.locator(
                'text="Please drag the slider to complete the image"'
            ).first

            try:
                await modal.wait_for(state="visible", timeout=CAPTCHA_TIMEOUT)
            except PlaywrightTimeoutError:
                logger.info("Modal CAPTCHA tidak muncul, dianggap sudah lolos.")
                return True

            # Cari container gambar captcha dan elemen slider
            # Selector umum untuk widget puzzle; sesuaikan jika DOM berubah
            image_container = self.page.locator(
                '.captcha-image, canvas, [class*="puzzle"], [class*="captcha-img"]'
            ).first
            slider_handle = self.page.locator(
                '.slider-btn, [class*="slider"] button, [class*="slider-handle"], '
                '[class*="slide-verify"] [class*="block"]'
            ).first

            if await image_container.count() == 0 or await slider_handle.count() == 0:
                logger.warning("Elemen CAPTCHA/slider tidak terdeteksi otomatis.")
                if allow_manual_fallback:
                    return await self._manual_fallback(modal)
                return False

            # Screenshot area captcha untuk analisis offset
            img_bytes = await image_container.screenshot()
            img = cv2.imdecode(np.frombuffer(img_bytes, np.uint8), cv2.IMREAD_GRAYSCALE)
            if img is None:
                logger.error("Gagal decode gambar CAPTCHA.")
                return False

            # Deteksi posisi potongan puzzle (template kecil di dalam gambar besar)
            # Pendekatan: cari area dengan kontras tinggi / tepi vertikal sebagai celah
            # Untuk gambar dengan 1 puzzle piece, estimasi via edge detection di bagian tengah
            offset_x = self._estimate_offset_from_edges(img)

            bg_box = await image_container.bounding_box()
            slider_box = await slider_handle.bounding_box()
            if not bg_box or not slider_box:
                return False

            # Skala offset ke lebar track slider
            bg_box = await image_container.bounding_box()
slider_box = await slider_handle.bounding_box()
if not bg_box or not slider_box:
    return False
# Skala offset ke lebar track slider
drag_dist = (offset_x / img.shape[1]) * (bg_box["width"] - slider_box["width"])
            # Jarak geser biasanya proporsional terhadap lebar gambar
            drag_dist = (offset_x / img.shape[1]) * (bg_box["width"] - slider_box["width"])

            await self._drag_slider(slider_handle, slider_box, drag_dist)
            await asyncio.sleep(2)

            if not await modal.is_visible():
                logger.info("CAPTCHA berhasil diselesaikan.")
                return True

            logger.warning("CAPTCHA belum berhasil, mencoba ulang...")

        logger.error("Gagal menyelesaikan CAPTCHA setelah %d percobaan.", SLIDER_MAX_ATTEMPTS)
        return await self._manual_fallback(None) if allow_manual_fallback else False

    def _estimate_offset_from_edges(self, img: np.ndarray) -> int:
        """Estimasi posisi puzzle piece menggunakan Canny + contour."""
        edges = cv2.Canny(img, 100, 200)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        h, w = img.shape[:2]

        candidates = []
        for c in contours:
            x, y, cw, ch = cv2.boundingRect(c)
            area = cw * ch
            # Filter contour kecil di area tengah sebagai potongan puzzle
            if 20 < area < (h * w * 0.15) and 0 < x < w * 0.9:
                candidates.append((area, x, y, cw, ch))

        if not candidates:
            # Fallback: tengah gambar
            return w // 2

        # Ambil contour dengan area paling relevan
        candidates.sort(key=lambda t: t[0], reverse=True)
        return candidates[0][1]

    async def _drag_slider(self, handle, slider_box, distance: float) -> None:
        start_x = slider_box["x"] + slider_box["width"] / 2
        start_y = slider_box["y"] + slider_box["height"] / 2
        distance = max(10, distance)

        await self.page.mouse.move(start_x, start_y)
        await self.page.mouse.down()

        steps = 25
        for i in range(1, steps + 1):
            await self.page.mouse.move(
                start_x + distance * (i / steps),
                start_y + (0.5 if i % 2 == 0 else -0.5),  # slight human jitter
                steps=1,
            )
            await asyncio.sleep(0.015)

        await self.page.mouse.up()

    async def _manual_fallback(self, modal) -> bool:
        logger.warning(
            "Fallback manual aktif: silakan selesaikan slider di browser dalam 15 detik..."
        )
        try:
            if modal is not None:
                await modal.wait_for(state="hidden", timeout=15_000)
            else:
                await self.page.wait_for_timeout(15_000)
            return True
        except PlaywrightTimeoutError:
            return False
