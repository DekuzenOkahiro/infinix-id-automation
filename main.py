import argparse
import asyncio
import sys

from src.bot import InfinixBot
from src.utils import setup_logger


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Otomatisasi registrasi akun Infinix ID + set password"
    )
    parser.add_argument(
        "-n",
        "--count",
        type=int,
        default=1,
        help="Jumlah akun yang akan diregistrasi (default: 1)",
    )
    return parser.parse_args()


def main() -> None:
    setup_logger()
    args = parse_args()
    try:
        asyncio.run(InfinixBot().run(account_count=args.count))
    except KeyboardInterrupt:
        print("\nDihentikan oleh pengguna.")
        sys.exit(130)


if __name__ == "__main__":
    main()
