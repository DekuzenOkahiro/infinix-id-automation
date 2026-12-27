import asyncio
import logging
import os

from playwright.async_api import Page, async_playwright

from .captcha import SliderCaptchaSolver
from .config import (
    DEFAULT_PASSWORD,
    ELEMENT_TIMEOUT,
    HEADLESS as _HEADLESS,
    INFINIX_HOME_URL,
    INFINIX_LOGIN_URL,
    NAV_TIMEOUT,
    OUTPUT_FILE,
)
from .temp_mail import TempMailHelper
from .utils import save_account

logger = logging.getLogger("infinix-bot")


class InfinixBot:
    async def run(self, account_count: int = 1) -> None:
        # Auto-detect: jika tidak ada DISPLAY (server tanpa xvfb), paksa headless
        headless = _HEADLESS
        if os.name == "posix" and not os.getenv("DISPLAY"):
            logger.warning("DISPLAY tidak tersedia → paksa headless.")
            headless = True

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=headless,
                args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                ],
            )
            context = await browser.new_context(
                viewport={"width": 1366, "height": 768},
                locale="en-US",
            )
            context.set_default_timeout(NAV_TIMEOUT)

            try:
                for idx in range(1, account_count + 1):
                    logger.info("=== Memulai registrasi akun #%d ===", idx)
                    try:
                        await self._register_single(context)
                    except Exception as exc:
                        logger.error(
                            "Registrasi akun #%d gagal: %s", idx, exc
                        )
                        continue
            finally:
                await browser.close()

    async def _register_single(self, context) -> None:
        temp_page = await context.new_page()
        register_page = None

        try:
            temp_mail = TempMailHelper(temp_page)
            email = await temp_mail.open_and_get_email()

            register_page = await context.new_page()
            await self._open_register_page(register_page)
            await self._fill_email_and_get_code(register_page, email)

            solver = SliderCaptchaSolver(register_page)
            captcha_ok = await solver.solve()
            if not captcha_ok:
                save_account(
                    email,
                    DEFAULT_PASSWORD,
                    "FAILED_CAPTCHA",
                    OUTPUT_FILE,
                )
                raise RuntimeError("CAPTCHA gagal diselesaikan")

            otp = await temp_mail.wait_for_otp()
            await self._submit_otp_and_confirm(register_page, otp)
            await self._set_default_password(register_page)

            save_account(email, DEFAULT_PASSWORD, "SUCCESS", OUTPUT_FILE)
            logger.info(
                "Akun %s berhasil diregistrasi dan password diset.", email
            )
        finally:
            await temp_page.close()
            if register_page is not None:
                await register_page.close()

    async def _open_register_page(self, page: Page) -> None:
        logger.info("Membuka halaman login Infinix ID...")
        await page.goto(INFINIX_LOGIN_URL, wait_until="networkidle")

        register_btn = page.get_by_text("Register", exact=False).first
        await register_btn.wait_for(
            state="visible", timeout=ELEMENT_TIMEOUT
        )
        await register_btn.click()
        logger.info("Menu Register dibuka.")

    async def _fill_email_and_get_code(
        self, page: Page, email: str
    ) -> None:
        email_input = page.locator(
            'input[type="email"], '
            'input[placeholder*="Email" i], '
            'input[name*="email" i]'
        ).first
        await email_input.wait_for(
            state="visible", timeout=ELEMENT_TIMEOUT
        )
        await email_input.fill(email)
        logger.info("Email %s dimasukkan ke form registrasi.", email)

        get_code_btn = page.get_by_role("button", name="Get Code").first
        await get_code_btn.wait_for(
            state="visible", timeout=ELEMENT_TIMEOUT
        )
        await get_code_btn.click()
        logger.info("Tombol Get Code diklik.")

    async def _submit_otp_and_confirm(
        self, page: Page, otp: str
    ) -> None:
        logger.info("Mengisi OTP: %s", otp)
        otp_input = page.locator(
            'input[placeholder*="code" i], '
            'input[name*="code" i], '
            'input[placeholder*="verification" i]'
        ).first
        await otp_input.wait_for(
            state="visible", timeout=ELEMENT_TIMEOUT
        )
        await otp_input.fill(otp)

        submit_btn = page.get_by_role("button", name="Register").first
        await submit_btn.wait_for(
            state="visible", timeout=ELEMENT_TIMEOUT
        )
        await submit_btn.click()
        logger.info("Form registrasi dengan OTP dikirim.")

        try:
            confirm_btn = page.get_by_role("button", name="CONFIRM").first
            await confirm_btn.wait_for(state="visible", timeout=10_000)
            await confirm_btn.click()
            logger.info("User Agreement & Privacy Policy dikonfirmasi.")
        except Exception:
            logger.info("Pop-up agreement tidak muncul, lanjut ke dashboard.")

        await page.wait_for_url("**/home**", timeout=20_000)
        logger.info("Berhasil masuk ke dashboard Infinix Cloud.")

    async def _set_default_password(self, page: Page) -> None:
        logger.info("Membuka menu Account security...")
        await page.goto(INFINIX_HOME_URL, wait_until="networkidle")

        security_menu = page.get_by_text(
            "Account security", exact=False
        ).first
        await security_menu.wait_for(
            state="visible", timeout=ELEMENT_TIMEOUT
        )
        await security_menu.click()

        await page.wait_for_selector(
            "text=Password management", timeout=ELEMENT_TIMEOUT
        )

        set_pwd_btn = page.get_by_role(
            "button", name="Set password"
        ).first
        await set_pwd_btn.wait_for(
            state="visible", timeout=ELEMENT_TIMEOUT
        )
        await set_pwd_btn.click()
        logger.info("Tombol Set password diklik.")

        await page.wait_for_selector(
            'text="Set password"', timeout=ELEMENT_TIMEOUT
        )

        pwd_inputs = page.locator('input[type="password"]')
        await pwd_inputs.first.wait_for(
            state="visible", timeout=ELEMENT_TIMEOUT
        )

        count = await pwd_inputs.count()
        if count < 2:
            raise RuntimeError(
                "Kolom input password pada modal kurang dari 2"
            )

        await pwd_inputs.nth(0).fill(DEFAULT_PASSWORD)
        await pwd_inputs.nth(1).fill(DEFAULT_PASSWORD)
        logger.info("Password default diisi pada kedua kolom.")

        finish_btn = page.get_by_role("button", name="Finish").first
        await finish_btn.wait_for(
            state="visible", timeout=ELEMENT_TIMEOUT
        )
        await finish_btn.click()
        await page.wait_for_timeout(2500)
        logger.info("Password berhasil diset dengan tombol Finish.")
