import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_FILE = DATA_DIR / "students.json"


def load_data() -> list[dict[str, Any]]:
    """Load student records from JSON storage, returning [] if missing, empty, or invalid."""
    if not DATA_FILE.exists():
        return []

    try:
        if DATA_FILE.stat().st_size == 0:
            return []
        with DATA_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
            return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def save_data(data: list[dict[str, Any]]) -> None:
    """Persist student records as pretty-formatted JSON, ensuring parent directories exist."""
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with DATA_FILE.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)
