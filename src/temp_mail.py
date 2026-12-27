import asyncio
import logging
import re
import time

from playwright.async_api import Error, Page

from .config import (
    ELEMENT_TIMEOUT,
    EMAIL_POLL_INTERVAL,
    EMAIL_POLL_TIMEOUT,
    TEMP_MAIL_URL,
)

logger = logging.getLogger("temp-mail")

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")


class TempMailHelper:
    def __init__(self, page: Page):
        self.page = page

    async def open_and_get_email(self) -> str:
        logger.info("Membuka %s ...", TEMP_MAIL_URL)
        await self.page.goto(TEMP_MAIL_URL, wait_until="networkidle")
        await self.page.wait_for_timeout(2000)

        # Coba beberapa selector umum temp-mail.io
        selectors = [
            "#email",
            'input[readonly]',
            '[data-qa="email"]',
            'input[type="text"]',
        ]

        email = ""
        for sel in selectors:
            loc = self.page.locator(sel).first
            try:
                await loc.wait_for(state="visible", timeout=ELEMENT_TIMEOUT)
                val = await loc.input_value()
                if EMAIL_REGEX.fullmatch(val.strip()):
                    email = val.strip()
                    break
            except Error:
                try:
                    text = await loc.inner_text()
                    m = EMAIL_REGEX.search(text)
                    if m:
                        email = m.group(0)
                        break
                except Error as exc:
                    logger.debug("Gagal membaca teks dari selector %s: %s", sel, exc)

        if not email:
            body = await self.page.locator("body").inner_text()
            m = EMAIL_REGEX.search(body)
            if m:
                email = m.group(0)

        if not email:
            raise RuntimeError("Gagal mengambil alamat email dari temp-mail.io")

        logger.info("Email sementara: %s", email)
        return email

    async def wait_for_otp(self, timeout: int = EMAIL_POLL_TIMEOUT) -> str:
        logger.info("Menunggu email verifikasi Infinix cloud...")
        start = time.time()

        while time.time() - start < timeout:
            await self.page.reload(wait_until="networkidle")
            await asyncio.sleep(1)

            # Cari subjek email
            subject = self.page.locator(
                'text="Registration Verification Code"'
            ).first

            if await subject.count() > 0:
                await subject.click()
                await self.page.wait_for_load_state("networkidle")
                await asyncio.sleep(1)

                body = await self.page.locator("body").inner_text()

                # Ekstrak 4 digit OTP (contoh: 6194)
                # Hindari tahun seperti 2026 dengan prioritas teks setelah "code is:"
                m = re.search(r"code is:\s*(\d{4})", body, re.IGNORECASE)
                if not m:
                    m = re.search(r"\b(\d{4})\b", body)

                if m:
                    otp = m.group(1)
                    logger.info("OTP ditemukan: %s", otp)
                    return otp

            logger.info("Email belum masuk, cek ulang dalam %ss...", EMAIL_POLL_INTERVAL)
            await asyncio.sleep(EMAIL_POLL_INTERVAL)

        raise TimeoutError("Timeout menunggu OTP dari temp-mail")
