import unittest
from unittest.mock import Mock

from services.controller.worker import _actual_state


class WorkerRecoveryTests(unittest.TestCase):
    def test_missing_runtime_confirms_stop_only_after_stopping_stage(self):
        provider = Mock()
        provider.inspect.return_value = "missing"
        self.assertEqual(_actual_state(provider, 7, "stop", "stopping"), "stopped")
        self.assertEqual(_actual_state(provider, 7, "stop", "saving"), "interrupted")

    def test_ready_runtime_is_not_reported_stopped_after_timeout(self):
        provider = Mock()
        provider.inspect.return_value = "ready"
        self.assertEqual(_actual_state(provider, 7, "stop", "stopping"), "ready")

    def test_unknown_provider_state_remains_unknown(self):
        provider = Mock()
        provider.inspect.side_effect = TimeoutError("broker timeout")
        with self.assertRaises(TimeoutError):
            _actual_state(provider, 7, "stop", "stopping")

    def test_paused_runtime_is_resumed_and_verified_for_non_stop(self):
        provider = Mock()
        provider.inspect.side_effect = ["paused", "ready"]
        self.assertEqual(_actual_state(provider, 7, "snapshot", "saving"), "ready")
        provider.resume.assert_called_once_with(7)


if __name__ == "__main__":
    unittest.main()
