"""Regenerate the checked-in HTTP contract without starting services."""
import json
from pathlib import Path

from services.control.main import app


if __name__ == "__main__":
    Path(__file__).with_name("openapi.json").write_text(
        json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
