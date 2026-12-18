import unittest
from openeda.distributed_si import CouplingCap, DistributedRCNet, simulate_crosstalk_transient


class FinalStep(unittest.TestCase):
    def test_matches_single_node_rc_for_full_and_short_final_steps(self):
        net = DistributedRCNet("v", {}, [], [CouplingCap("v", "a", 1e-12)])
        for duration, expected_times in ((.25, [.1, .2, .25]),
                                         (.17, [.1, .17]), (.20, [.1, .2])):
            with self.subTest(duration=duration):
                result = simulate_crosstalk_transient(net, driver_node="v", receiver_node="v",
                    driver_resistance_ohm=1e3, aggressor_rise_ns=1., duration_ns=duration,
                    timestep_ns=.1)
                samples = result["samples"]
                self.assertEqual([s["time_ns"] for s in samples], expected_times)
                prev = value = 0.
                for sample, time in zip(samples, expected_times):
                    dt = time - prev
                    # Coupling C = 1 pF, resistance = 1 kΩ, input slope = 1 V/ns.
                    value = (value + dt) / (1 + dt)
                    self.assertAlmostEqual(sample["receiver_voltage_v"], value, places=13)
                    prev = time
