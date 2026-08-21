import unittest
from pathlib import Path

from openeda.lint import lint_file
from openeda.verilog import analyze_file


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "counter.sv"


class RTLTests(unittest.TestCase):
    def test_stats_counter(self):
        s = analyze_file(EXAMPLE)
        self.assertEqual(s.modules, 1)
        self.assertEqual(s.inputs, 3)
        self.assertEqual(s.outputs, 1)
        self.assertEqual(s.always_blocks, 1)
        self.assertEqual(s.instances, 0)

    def test_lint_counter_has_no_errors(self):
        issues = lint_file(EXAMPLE)
        self.assertEqual(issues, [])


if __name__ == "__main__":
    unittest.main()
