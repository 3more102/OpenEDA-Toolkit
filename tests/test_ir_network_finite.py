"""Nonfinite numeric inputs do not pass IR-drop screening."""
from dataclasses import replace
import unittest
from openeda.ir_network import IRNetworkSpec, IRNode, IRResistor, analyze_ir_network


class FiniteIrNetwork(unittest.TestCase):
    def setUp(self):
        self.source = IRNode("source", fixed_voltage_v=1)
        self.sink = IRNode("sink", current_a=0.01)
        self.spec = IRNetworkSpec(1, (self.source, self.sink),
                                  (IRResistor("source", "sink", 2),))

    def test_invalid_fields_do_not_report_pass(self):
        nan = float("nan")
        for spec, limit, field in (
            (replace(self.spec, nominal_voltage_v=nan), 3, "nominal voltage"),
            (self.spec, nan, "max drop percent"),
            (replace(self.spec, nodes=(self.source, replace(self.sink, current_a=nan))), 3, "current draw"),
            (replace(self.spec, nodes=(replace(self.source, fixed_voltage_v=float("inf")), self.sink)),
             3, "fixed voltage"),
            (replace(self.spec, resistors=(IRResistor("source", "sink", nan),)), 3, "resistance"),
        ):
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, field):
                    analyze_ir_network(spec, max_drop_percent=limit)

    def test_finite_two_node_circuit(self):
        report = analyze_ir_network(self.spec, max_drop_percent=3)
        self.assertTrue(report["passed"])
        self.assertAlmostEqual(report["worst_node"]["voltage_v"], 0.98)
        self.assertAlmostEqual(report["max_drop_percent"], 2.0)
        self.assertAlmostEqual(report["total_resistive_loss_w"], 0.0002)
