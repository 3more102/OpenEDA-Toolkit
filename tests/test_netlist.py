import json
import tempfile
import unittest
from pathlib import Path

from openeda.netlist import Netlist, build_connectivity_graph, from_yosys_json


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "comb_netlist.json"


class NetlistTests(unittest.TestCase):
    def test_load_and_graph(self):
        nl = Netlist.from_json(EXAMPLE)
        self.assertEqual(nl.summary()["cells"], 3)
        self.assertEqual(nl.summary()["nets"], 6)
        graph = build_connectivity_graph(nl)
        order = graph.topological_order()
        self.assertIn("port:a", order)
        self.assertIn("port:y", order)
        self.assertLess(order.index("port:a"), order.index("port:y"))

    def test_multiple_driver_rejected(self):
        data = json.loads(EXAMPLE.read_text())
        data["ports"]["n1_driver"] = {"direction": "input", "net": "n1"}
        with self.assertRaisesRegex(ValueError, "multiple drivers"):
            Netlist.from_dict(data)

    def test_yosys_json_scalar_import(self):
        raw = {
            "modules": {
                "top": {
                    "ports": {
                        "a": {"direction": "input", "bits": [1]},
                        "y": {"direction": "output", "bits": [2]}
                    },
                    "netnames": {
                        "a": {"bits": [1]},
                        "y": {"bits": [2]}
                    },
                    "cells": {
                        "u0": {
                            "type": "$_NOT_",
                            "port_directions": {"A": "input", "Y": "output"},
                            "connections": {"A": [1], "Y": [2]}
                        }
                    }
                }
            }
        }
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "yosys.json"
            path.write_text(json.dumps(raw))
            nl = from_yosys_json(path, top="top")
        self.assertEqual(nl.cells["u0"].type, "$_NOT_")
        self.assertEqual(nl.cells["u0"].connections["A"], "a")
        self.assertEqual(nl.cells["u0"].connections["Y"], "y")


if __name__ == "__main__":
    unittest.main()
