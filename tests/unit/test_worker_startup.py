import unittest
from unittest.mock import MagicMock, patch

from services.controller.worker import recover_running


class StartupRecoveryTests(unittest.TestCase):
    def test_abandoned_claims(self):
        for kind, stage, actual, expected in [
            ("stop", "saving", "missing", "interrupted"),
            ("stop", "stopping", "missing", "stopped"),
            ("discard", "stopping", "ready", "ready"),
            ("snapshot", "saving", "paused", "unknown"),
            ("start", "provisioning", "ready", "ready"),
            ("stop", "stopping", TimeoutError(), "unknown"),
        ]:
            with self.subTest(kind=kind, stage=stage, actual=actual):
                lock = MagicMock()
                job = dict(id="job", computer_id="pc", generation=7, kind=kind, stage=stage)
                lock.execute.return_value.fetchall.return_value = [job]
                lock.execute.return_value.fetchone.side_effect = [
                    dict(id="pc", provider="colab", snapshot="receipt"), job
                ]
                with patch("services.controller.worker.colab") as provider:
                    provider.inspect.side_effect = [actual]
                    recover_running(lock)
                    provider.inspect.assert_called_once_with(7)
                    self.assertEqual(len(provider.method_calls), 1)
                operation, workstation = lock.execute.call_args_list[-2:]
                succeeded = expected == "stopped" or kind == "start"
                self.assertEqual(operation.args[1][0], "succeeded" if succeeded else "failed")
                self.assertEqual(workstation.args[1][0], expected)
                self.assertNotIn("snapshot", workstation.args[0])
                lock.transaction.assert_called_once()

    def test_stale_claim_skips_provider_and_workstation_update(self):
        lock = MagicMock()
        lock.execute.return_value.fetchall.return_value = [
            dict(id="job", computer_id="pc", generation=7, kind="start", stage="provisioning")
        ]
        lock.execute.return_value.fetchone.return_value = None
        with patch("services.controller.worker._provider_for") as provider:
            recover_running(lock)
            provider.assert_not_called()
        self.assertEqual(lock.execute.call_count, 3)
        self.assertEqual(lock.execute.call_args.args[1][0], "failed")
