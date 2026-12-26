"""Read account-wide paid compute units via the official Colab CLI."""

import asyncio
import re
import subprocess
import time
from collections.abc import Callable


def parse_usage(output: str) -> dict[str, float] | None:
    """Reject ambiguous CLI output. A missing reading is distinct from zero."""
    balances = re.findall(r"^Current balance: ([0-9]{1,15}\.\d{2}) compute units$", output, re.M)
    rates = re.findall(r"^Usage rate: ([0-9]{1,15}\.\d{2})/hr$", output, re.M)
    if len(balances) != 1 or len(rates) != 1:
        return None
    return {"remaining": float(balances[0]), "rate": float(rates[0])}


class UsageCache:
    """Single event-loop cache. Health checks never wait for the account API."""

    def __init__(self, run: Callable[..., str]):
        self._run = run
        self._value = None
        self._refresh_at = self._expires_at = 0.0
        self._pending = None

    def read(self) -> dict[str, float] | None:
        now = time.monotonic()
        if now >= self._refresh_at and self._pending is None:
            self._pending = asyncio.create_task(self._refresh())
        return self._value if now < self._expires_at else None

    async def _refresh(self):
        try:
            output = await asyncio.to_thread(self._run, "usage", timeout=10)
            self._value = parse_usage(output)
        except (OSError, RuntimeError, subprocess.SubprocessError, UnicodeError):
            self._value = None
        finally:
            # Prefetch before the reading expires, and back off after failures.
            now = time.monotonic()
            self._refresh_at = now + 45
            self._expires_at = now + 60
            self._pending = None
