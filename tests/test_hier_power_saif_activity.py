"""Distinguish observed zero activity from absent toggle evidence."""
from pathlib import Path
import tempfile
import unittest

from openeda.power import estimate_hierarchical_power, parse_saif_activity


class HierarchicalSaifActivity(unittest.TestCase):
    def test_quiet_active_and_missing_scopes_are_distinct(self):
        contents = """(SAIFILE (TIMESCALE 1 ns) (DURATION 100)
            (INSTANCE top
              (INSTANCE quiet (NET (a (TC 0))))
              (INSTANCE active (NET (b (TC 8))))
              (INSTANCE no_counter (NET (c (T0 100))))))"""
        with tempfile.TemporaryDirectory() as tmp:
            filename = Path(tmp) / "activity.saif"
            filename.write_text(contents)
            activity = parse_saif_activity(filename)
        names = ("top/quiet", "top/active", "top/no_counter", "top/absent")
        report = estimate_hierarchical_power(
            activity, voltage=1, frequency_hz=1e8,
            capacitance_by_scope_f=dict.fromkeys(names, 1e-12),
            static_power_by_scope_w={"top/quiet": 1e-6}, default_activity_factor=0.25)
        for scope, microwatts in zip(names, (0, 80, 25, 25)):
            with self.subTest(scope=scope):
                self.assertAlmostEqual(report["scopes"][scope]["dynamic_power_w"], microwatts * 1e-6)
        self.assertEqual(report["scopes"]["top/quiet"]["static_power_w"], 1e-6)
