import unittest
from openeda.def_parser import DEFDatabase, DEFPin
from openeda.physical_analytics import analyze_floorplan


class EdgePinDistance(unittest.TestCase):
    def test_pin_distance_to_finite_edges_and_corners(self):
        for (x, y), expected in [
            ((1000, 0), 0), ((-1000, 100), 0), ((-4, -4), 0),
            ((-3, -4), 1), ((2, 55), 1), ((50, 50), 0), ((0, 100), 1),
        ]:
            with self.subTest(x=x, y=y):
                db = DEFDatabase("sample", units_per_micron=1, diearea=(0, 0, 100, 100))
                db.pins = {"one": DEFPin("one", x=x, y=y)}
                self.assertEqual(analyze_floorplan(db)["pins"]["edge_pins"], expected)
