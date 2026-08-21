import tempfile
import unittest
from pathlib import Path

from openeda.reports import compare_qor, append_qor_history, read_qor_history


class QoRHistoryTests(unittest.TestCase):
    def test_compare_classifies_slack_and_power(self):
        base = {"qor": {"timing": {"worst_slack": 0.10}, "physical": {"total_power_w": 0.020}}}
        cur = {"qor": {"timing": {"worst_slack": 0.15}, "physical": {"total_power_w": 0.018}}}
        result = compare_qor(cur, base)
        self.assertEqual(result["metrics"]["timing.worst_slack"]["status"], "improved")
        self.assertEqual(result["metrics"]["physical.total_power_w"]["status"], "improved")
        self.assertEqual(result["regressed"], 0)

    def test_history_appends_and_compares_previous(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "history.jsonl"
            append_qor_history(path, {"qor": {"timing": {"worst_slack": 0.1}}}, label="r1")
            result = append_qor_history(path, {"qor": {"timing": {"worst_slack": 0.2}}}, label="r2")
            self.assertEqual(result["entries"], 2)
            self.assertEqual(result["comparison_to_previous"]["metrics"]["timing.worst_slack"]["status"], "improved")
            loaded = read_qor_history(path)
            self.assertEqual(loaded["count"], 2)
            self.assertEqual(loaded["entries"][1]["label"], "r2")


if __name__ == "__main__":
    unittest.main()
