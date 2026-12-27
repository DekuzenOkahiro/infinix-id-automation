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
                "=== CAPTCHA attempt %d/%d ===",
                attempt,
                SLIDER_MAX_ATTEMPTS,
            )

            modal = self.page.locator(
                'text="Please drag the slider to complete the image"'
            ).first

            try:
                await modal.wait_for(state="visible", timeout=CAPTCHA_TIMEOUT)
                logger.info("Modal CAPTCHA terdeteksi.")
            except PlaywrightTimeoutError:
                logger.info("Modal CAPTCHA tidak muncul, dianggap sudah lolos.")
                return True

            # Tunggu render stabil
            await self.page.wait_for_timeout(1000)

            # === 1. Temukan gambar background CAPTCHA ===
            image_container = await self._find_captcha_image()
            if image_container is None:
                logger.error("Gambar CAPTCHA tidak ditemukan sama sekali.")
                return False

            bg_box = await image_container.bounding_box()
            if not bg_box:
                logger.error("Bounding box gambar CAPTCHA tidak tersedia.")
                return False

            logger.info(
                "Background CAPTCHA box: x=%.1f y=%.1f w=%.1f h=%.1f",
                bg_box["x"],
                bg_box["y"],
                bg_box["width"],
                bg_box["height"],
            )

            # === 2. Temukan knob slider (dan log semua kandidat) ===
            slider_box = await self._find_slider_handle_diagnostic(bg_box)
            if slider_box is None:
                logger.error("Tidak ada knob slider yang valid ditemukan.")
                # Dump semua elemen yang mungkin relevan untuk debugging
                await self._dump_slider_candidates()
                return False

            # === 3. Ambil screenshot background & deteksi celah ===
            bg_bytes = await image_container.screenshot()
            img = cv2.imdecode(
                np.frombuffer(bg_bytes, np.uint8), cv2.IMREAD_GRAYSCALE
            )
            if img is None:
                logger.error("Gagal decode gambar CAPTCHA.")
                return False

            original_width = img.shape[1]
            logger.info("Ukuran bitmap background: %d x %d", img.shape[1], img.shape[0])

            offset_x = await self._detect_gap(bg_bytes)
            if offset_x is None:
                logger.warning("Gagal mendeteksi celah puzzle.")
                await asyncio.sleep(1)
                continue

            # === 4. Hitung jarak drag (METODE BARU: tidak bergantung lebar slider) ===
            # Konversi offset dari piksel bitmap ke CSS pixel relatif terhadap lebar background
            display_scale = bg_box["width"] / original_width
            gap_css = offset_x * display_scale

            # Jarak drag adalah posisi celah dalam CSS pixel
            # (dikurangi posisi awal puzzle piece jika ada elemen piece terpisah)
            piece_start_css = await self._get_piece_start_css(bg_box)
            drag_dist = gap_css - piece_start_css
            drag_dist = max(15.0, drag_dist)  # minimal 15px agar pasti bergeser

            logger.info(
                "offset_px=%.1f | original_w=%d | display_w=%.1f | "
                "scale=%.4f | gap_css=%.1f | piece_start_css=%.1f | "
                "drag_dist=%.1f",
                offset_x,
                original_width,
                bg_box["width"],
                display_scale,
                gap_css,
                piece_start_css,
                drag_dist,
            )

            # === 5. Lakukan drag ===
            await self._drag_human_like(slider_box, drag_dist)
            await asyncio.sleep(2.5)

            if not await modal.is_visible():
                logger.info("✅ CAPTCHA berhasil diselesaikan.")
                return True

            logger.warning("CAPTCHA belum berhasil, mencoba ulang...")
            await asyncio.sleep(1)

        logger.error(
            "❌ Gagal menyelesaikan CAPTCHA setelah %d percobaan.",
            SLIDER_MAX_ATTEMPTS,
        )
        return False

    # ==================== Pencarian elemen ====================

    async def _find_captcha_image(self):
        """Cari elemen gambar background CAPTCHA yang benar."""
        selectors = [
            'canvas',
            'img[src*="captcha"]',
            'img[class*="captcha"]',
            '[class*="captcha-img"]',
            '[class*="captcha-image"]',
            '[class*="puzzle"]',
        ]
        for sel in selectors:
            loc = self.page.locator(sel).first
            if await loc.count() == 0:
                continue
            if not await loc.is_visible():
                continue
            box = await loc.bounding_box()
            if box and box["width"] > 100 and box["height"] > 50:
                logger.info("Background image ditemukan via selector: %s", sel)
                return loc
        return None

    async def _find_slider_handle_diagnostic(self, bg_box):
        """
        Cari knob slider dengan diagnostik lengkap.
        Mencatat semua kandidat dan menolak yang terlalu lebar (track).
        """
        candidates_selectors = [
            ".slider-btn",
            ".slider-handle",
            ".captcha-slider-btn",
            ".slide-verify-block",
            '[class*="slider"] [class*="btn"]',
            '[class*="slider"] [class*="handle"]',
            '[class*="slider"] [class*="block"]',
            '[class*="slide"] [class*="block"]',
            '[class*="slide"] [class*="btn"]',
        ]

        logger.info("Mencari kandidat slider handle...")
        best = None

        for sel in candidates_selectors:
            loc = self.page.locator(sel).first
            if await loc.count() == 0:
                continue
            try:
                if not await loc.is_visible():
                    continue
                box = await loc.bounding_box()
            except Exception as exc:
                logger.debug("Error saat inspect '%s': %s", sel, exc)
                continue

            if not box:
                continue

            logger.info(
                "  Kandidat '%s' -> x=%.1f y=%.1f w=%.1f h=%.1f",
                sel,
                box["x"],
                box["y"],
                box["width"],
                box["height"],
            )

            # Tolak jika lebar >= 35% lebar background (kemungkinan track)
            if box["width"] >= bg_box["width"] * 0.35:
                logger.info(
                    "    ⚠️ Ditolak: lebar %.1f >= %.1f (35%% dari background)",
                    box["width"],
                    bg_box["width"] * 0.35,
                )
                continue

            # Pilih yang paling kecil (knob)
            if best is None or box["width"] < best["width"]:
                best = box

        if best:
            logger.info(
                "✅ Knob slider terpilih: x=%.1f y=%.1f w=%.1f h=%.1f",
                best["x"],
                best["y"],
                best["width"],
                best["height"],
            )
        else:
            logger.warning("❌ Tidak ada kandidat slider yang valid.")

        return best

    async def _dump_slider_candidates(self):
        """Dump semua elemen yang mungkin relevan untuk debugging manual."""
        logger.info("=== DUMP KANDIDAT ELEMEN SLIDER ===")
        selectors = [
            '[class*="slider"]',
            '[class*="slide"]',
            '[class*="btn"]',
            '[class*="handle"]',
            '[class*="block"]',
        ]
        seen = set()
        for sel in selectors:
            loc = self.page.locator(sel)
            count = await loc.count()
            logger.info("Selector '%s' -> %d elemen", sel, count)
            for i in range(min(count, 10)):
                el = loc.nth(i)
                try:
                    box = await el.bounding_box()
                    tag = await el.evaluate("el => el.tagName")
                    cls = await el.evaluate("el => el.className")
                    key = f"{tag}.{cls}"
                    if key in seen:
                        continue
                    seen.add(key)
                    if box:
                        logger.info(
                            "  [%s] class='%s' box=(x=%.1f y=%.1f w=%.1f h=%.1f)",
                            tag,
                            cls,
                            box["x"],
                            box["y"],
                            box["width"],
                            box["height"],
                        )
                except Exception:
                    continue

    async def _get_piece_start_css(self, bg_box) -> float:
        """Dapatkan posisi awal puzzle piece (jika ada elemen terpisah)."""
        piece_selectors = [
            '.captcha-piece',
            '.puzzle-piece',
            '[class*="slice"]',
            '[class*="piece"]',
        ]
        for sel in piece_selectors:
            loc = self.page.locator(sel).first
            if await loc.count() == 0:
                continue
            try:
                if not await loc.is_visible():
                    continue
                box = await loc.bounding_box()
                if box:
                    start = max(0.0, box["x"] - bg_box["x"])
                    logger.info(
                        "Puzzle piece terdeteksi: x=%.1f, start_css=%.1f",
                        box["x"],
                        start,
                    )
                    return start
            except Exception:
                continue
        return 0.0

    # ==================== Deteksi celah ====================

    async def _detect_gap(self, bg_bytes: bytes) -> int | None:
        """Coba deteksi celah dengan ddddocr, lalu fallback contour."""
        # Coba cari elemen piece terpisah
        piece_selectors = [
            '.captcha-piece',
            '.puzzle-piece',
            '[class*="slice"]',
            '[class*="piece"]',
        ]
        for sel in piece_selectors:
            loc = self.page.locator(sel).first
            if await loc.count() == 0:
                continue
            try:
                if not await loc.is_visible():
                    continue
                piece_bytes = await loc.screenshot(omit_background=True)
                result = self._try_ddddocr(piece_bytes, bg_bytes)
                if result is not None:
                    return result
            except Exception as exc:
                logger.debug("Gagal dengan piece selector '%s': %s", sel, exc)

        # Fallback: contour pada gambar penuh
        return self._detect_gap_from_full_image(bg_bytes)

    def _try_ddddocr(self, piece_bytes: bytes, bg_bytes: bytes) -> int | None:
        """Coba ddddocr dengan kedua mode simple_target."""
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
                    # target = [x1, y1, x2, y2]; x1 adalah tepi kiri celah
                    return int(target[0])
            except Exception as exc:
                logger.debug(
                    "slide_match simple_target=%s gagal: %s",
                    simple_target,
                    exc,
                )
        return None

    def _detect_gap_from_full_image(self, img_bytes: bytes) -> int | None:
        """Fallback: deteksi celah dari gambar penuh menggunakan contour."""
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
        logger.info(
            "Fallback contour: celah ditemukan di x=%d (dari %d kandidat)",
            candidates[0][1],
            len(candidates),
        )
        return candidates[0][1]

    # ==================== Trajektori human-like ====================

    async def _drag_human_like(self, slider_box, distance: float) -> None:
        """
        Trajektori: cepat di awal (sprint), lalu pelan di akhir (fine-tune).
        """
        start_x = slider_box["x"] + slider_box["width"] / 2
        start_y = slider_box["y"] + slider_box["height"] / 2
        distance = max(10.0, float(distance))

        logger.info(
            "Memulai drag: start=(%.1f, %.1f), distance=%.1f",
            start_x,
            start_y,
            distance,
        )

        await self.page.mouse.move(start_x, start_y)
        await self.page.mouse.down()
        await asyncio.sleep(random.uniform(0.08, 0.16))

        # Fase 1: sprint cepat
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

        # Fase 2: fine-tune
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
        logger.info("Drag selesai.")
