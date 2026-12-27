import csv
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger("infinix-bot")


def setup_logger() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )


def save_account(
    email: str,
    password: str,
    status: str,
    output_file: Path,
) -> None:
    """Simpan kredensial ke CSV dan TXT."""
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    file_exists = output_file.exists()
    with output_file.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["timestamp", "email", "password", "status"])
        writer.writerow([
            datetime.now().isoformat(timespec="seconds"),
            email,
            password,
            status,
        ])

    txt_file = output_file.with_suffix(".txt")
    with txt_file.open("a", encoding="utf-8") as f:
        f.write(f"{email}|{password}|{status}\n")

    logger.info("Akun disimpan ke %s dan %s", output_file.name, txt_file.name)
