import unittest
from openeda.reports import summarize_qor


class QoRTests(unittest.TestCase):
    def test_summary_collects_flow_timing_atpg(self):
        report = {
            "success": True,
            "stages": {
                "frontend": {"success": True},
                "internal_sta": {"success": True, "worst_slack": 0.12, "worst_setup_slack": 0.2, "worst_hold_slack": 0.12},
                "atpg": {"success": True, "coverage_percent": 98.5, "detected_faults": 197, "total_faults": 200, "patterns": [1, 2]},
                "optional": {"success": True, "skipped": True},
            },
        }
        q = summarize_qor(report)
        self.assertEqual(q["stages"]["passed"], 3)
        self.assertEqual(q["stages"]["skipped"], 1)
        self.assertEqual(q["timing"]["worst_slack"], 0.12)
        self.assertEqual(q["atpg"]["coverage_percent"], 98.5)

    def test_html_contains_qor_cards(self):
        import tempfile
        from pathlib import Path
        from openeda.reports import write_html_report
        report = {"project":"demo","success":True,"stages":{"atpg":{"success":True,"coverage_percent":99.0,"detected_faults":99,"total_faults":100}}}
        with tempfile.TemporaryDirectory() as td:
            path = write_html_report(report, Path(td)/"qor.html")
            text = path.read_text(encoding="utf-8")
            self.assertIn("ATPG coverage", text)
            self.assertIn("99.00%", text)


if __name__ == "__main__":
    unittest.main()
