"""Read the user-selected STM32F411 serial without guessing a USB port."""
from pathlib import Path
import re


def board_serial():
    path = Path(__file__).resolve().parent.parent / "board-serial.txt"
    try:
        value = path.read_text(encoding="utf-8-sig").strip().upper()
    except (OSError, UnicodeError):
        return ""
    return value if re.fullmatch(r"[0-9A-F]{12}", value) else ""


SERIAL = board_serial()
