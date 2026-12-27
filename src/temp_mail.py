import asyncio
import logging
import random
import re
import string
import time

import httpx

from .config import EMAIL_POLL_INTERVAL, EMAIL_POLL_TIMEOUT

logger = logging.getLogger("temp-mail")

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")

# ===== tempmail.plus API =====
API_BASE = "https://tempmail.plus/api"
DOMAINS = [
    "mailto.plus",
    "fexpost.com",
    "fexbox.org",
    "rover.info",
    "merepost.com",
    "mailbox.in.ua",
    "fextemp.com",
    "any.pink",
]


class TempMailHelper:
    def __init__(self, page=None):
        # page tidak dipakai lagi, tapi dipertahankan agar bot.py tidak perlu diubah
        self.page = page
        self._current_email: str | None = None
        self._client = httpx.AsyncClient(timeout=15.0)

    async def close(self):
        await self._client.aclose()

    def _generate_email(self) -> str:
        """Generate random email address."""
        username = "".join(
            random.choices(string.ascii_lowercase + string.digits, k=10)
        )
        domain = random.choice(DOMAINS)
        return f"{username}@{domain}"

    async def open_and_get_email(self) -> str:
        """
        Generate email address directly via API, no need to open webpage.
        """
        email = self._generate_email()
        self._current_email = email
        logger.info("Email sementara: %s", email)
        return email

    async def _fetch_inbox(self, email: str, limit: int = 20) -> list:
        """Fetch email list from tempmail.plus API."""
        url = f"{API_BASE}/mails"
        params = {"email": email, "limit": limit}
        try:
            resp = await self._client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            if not data.get("result"):
                return []
            return data.get("mail_list", [])
        except Exception as exc:
            logger.debug("Fetch inbox error: %s", exc)
            return []

    async def _fetch_mail(self, email: str, mail_id: str) -> dict | None:
        """Fetch email detail by mail_id."""
        url = f"{API_BASE}/mails/{mail_id}"
        params = {"email": email}
        try:
            resp = await self._client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            if not data.get("result"):
                return None
            return data
        except Exception as exc:
            logger.debug("Fetch mail error: %s", exc)
            return None

    async def wait_for_otp(self, timeout: int = EMAIL_POLL_TIMEOUT) -> str:
        """
        Poll tempmail.plus API until Infinix verification email arrives.
        """
        if not self._current_email:
            raise RuntimeError("Email belum di-generate. Panggil open_and_get_email() dulu.")

        logger.info("Menunggu email verifikasi Infinix cloud...")
        start = time.time()
        email = self._current_email

        while time.time() - start < timeout:
            mails = await self._fetch_inbox(email, limit=20)

            if mails:
                # Cari email dari Infinix (biasanya subject mengandung verification)
                for mail in mails:
                    subject = (mail.get("subject") or "").lower()
                    from_mail = (mail.get("from_mail") or "").lower()

                    # Cocokkan email dari Infinix atau subject verifikasi
                    if "infinix" in from_mail or "verif" in subject or "code" in subject:
                        mail_id = mail.get("mail_id")
                        if not mail_id:
                            continue

                        detail = await self._fetch_mail(email, str(mail_id))
                        if not detail:
                            continue

                        # Baca body: prioritaskan text, fallback html
                        body_text = detail.get("text") or ""
                        if not body_text:
                            html = detail.get("html") or ""
                            # Strip HTML tags sederhana
                            body_text = re.sub(r"<[^>]+>", " ", html)

                        # Cari OTP 4 digit
                        m = re.search(r"code is:\s*(\d{4})", body_text, re.IGNORECASE)
                        if not m:
                            m = re.search(r"\b(\d{4})\b", body_text)

                        if m:
                            otp = m.group(1)
                            logger.info("OTP ditemukan: %s", otp)
                            return otp

            logger.info(
                "Email belum masuk, cek ulang dalam %ss...",
                EMAIL_POLL_INTERVAL,
            )
            await asyncio.sleep(EMAIL_POLL_INTERVAL)

        raise TimeoutError("Timeout menunggu OTP dari tempmail.plus")