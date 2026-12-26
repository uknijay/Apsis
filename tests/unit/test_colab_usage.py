import subprocess
import unittest
from unittest.mock import Mock, patch

from providers.colab.usage import UsageCache, parse_usage

SAMPLE = "Current balance: 123.45 compute units\nUsage rate: 0.00/hr\nActive assignments: 0\n"
VALUE = {"remaining": 123.45, "rate": 0.0}


class UsageTests(unittest.IsolatedAsyncioTestCase):
    def test_contract(self):
        self.assertEqual(parse_usage(SAMPLE), VALUE)
        for bad in ("", SAMPLE * 2, SAMPLE.replace("123.45", "-1.00"),
                    SAMPLE.replace("0.00", "NaN"), SAMPLE.replace("/hr", "/min")):
            self.assertIsNone(parse_usage(bad))

    async def test_health_checks_coalesce_and_failure_drops_prior_reading(self):
        run = Mock(side_effect=[SAMPLE, subprocess.TimeoutExpired("usage", 10), SAMPLE])
        cache = UsageCache(run)
        with patch("providers.colab.usage.time") as clock:
            clock.monotonic.return_value = 100
            self.assertIsNone(cache.read())
            self.assertIsNone(cache.read())
            await cache._pending
            self.assertEqual(cache.read(), VALUE)
            run.assert_called_once_with("usage", timeout=10)

            clock.monotonic.return_value = 146
            self.assertEqual(cache.read(), VALUE)
            await cache._pending
            self.assertIsNone(cache.read())
            self.assertEqual(run.call_count, 2)

            clock.monotonic.return_value = 200
            self.assertIsNone(cache.read())
            await cache._pending
            self.assertEqual(cache.read(), VALUE)
            clock.monotonic.return_value = 261
            self.assertIsNone(cache.read())
            cache._pending.cancel()
