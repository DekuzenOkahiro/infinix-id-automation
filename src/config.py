import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

INFINIX_LOGIN_URL = os.getenv("INFINIX_LOGIN_URL", "https://infinix-cloud.palm.tech/login")
INFINIX_HOME_URL = os.getenv("INFINIX_HOME_URL", "https://infinix-cloud.palm.tech/home")
TEMP_MAIL_URL = os.getenv("TEMP_MAIL_URL", "https://temp-mail.io")
DEFAULT_PASSWORD = os.getenv("DEFAULT_PASSWORD", "Ndflasher@_")
OUTPUT_FILE = BASE_DIR / os.getenv("OUTPUT_FILE", "accounts.csv")

HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"

# Timeouts (ms)
NAV_TIMEOUT = 30_000
ELEMENT_TIMEOUT = 20_000
CAPTCHA_TIMEOUT = 15_000

# Polling OTP
EMAIL_POLL_INTERVAL = 3       # detik
EMAIL_POLL_TIMEOUT = 120      # detik
SLIDER_MAX_ATTEMPTS = 3
