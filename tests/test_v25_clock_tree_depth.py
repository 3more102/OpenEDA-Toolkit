import unittest
from openeda.clock_tree import ClockTreeNode, ClockTreeSpec, analyze_clock_tree


class ClockTreeDepth(unittest.TestCase):
    def test_reverse_ordered_long_path_has_exact_latency(self):
        names = [f"n{i:04d}" for i in range(1601)]
        nodes = tuple(ClockTreeNode(n, names[i+1], .25, i==0)
                      for i, n in enumerate(names[:-1])) + (ClockTreeNode(names[-1]),)
        report = analyze_clock_tree(ClockTreeSpec("clk", names[-1], nodes))
        self.assertEqual(report["sinks"], [{"sink": names[0], "latency_ns": 400.,
                                            "depth": 1600, "path": names[::-1]}])

    def test_disconnected_cycle_is_not_ignored(self):
        nodes = (ClockTreeNode("root", sink=True), ClockTreeNode("a", "b"), ClockTreeNode("b", "a"))
        with self.assertRaisesRegex(ValueError, "clock-tree cycle"):
            analyze_clock_tree(ClockTreeSpec("clk", "root", nodes))
