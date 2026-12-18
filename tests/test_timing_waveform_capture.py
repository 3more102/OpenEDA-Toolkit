"""Reconstructed timing checks retain same-edge hold semantics."""
import unittest

from openeda.timing_waveform import build_timing_waveform


class TimingWaveformCapture(unittest.TestCase):
    def test_inferred_and_explicit_edges(self):
        for kind, launch, override, arrival, capture, required, slack in (
            ("hold", 0, None, 0.3, 0, 0.2, 0.1),
            ("hold", 2, None, 2.3, 2, 2.2, 0.1),
            ("hold", 0, 1, 1.3, 1, 1.2, 0.1),
            ("setup", 0, None, 9.3, 10, 9.8, 0.5),
        ):
            with self.subTest(kind=kind, launch=launch, override=override):
                report = {"top_paths": [{"kind": kind, "arrival": arrival, "endpoint": "d"}]}
                row = build_timing_waveform(
                    report, clock_period_ns=10, launch_edge_ns=launch,
                    capture_edge_ns=override, hold_ns=0.15, setup_ns=0.15,
                    uncertainty_ns=0.05)
                self.assertEqual(row["capture_edge_ns"], capture)
                self.assertAlmostEqual(row["required_ns"], required)
                self.assertAlmostEqual(row["slack_ns"], slack)
                self.assertTrue(row["passed"])
