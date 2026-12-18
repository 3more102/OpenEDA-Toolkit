from pathlib import Path
import tempfile
import unittest

from openeda.def_parser import parse_def
from openeda.physical_analytics import analyze_floorplan, estimate_congestion


class RectangularDieAreaTests(unittest.TestCase):
    def test_nonpositive_rectangles_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'box.def'
            for x1, y1, x2, y2 in [(0,0,0,1000), (1000,0,0,1000),
                                  (0,0,1000,0), (0,1000,1000,0)]:
                path.write_text(f'UNITS DISTANCE MICRONS 1000 ;\nDIEAREA ( {x1} {y1} ) ( {x2} {y2} ) ;\n')
                db = parse_def(path)
                for analytic in (analyze_floorplan, estimate_congestion):
                    with self.subTest(die=db.diearea, analytic=analytic.__name__):
                        with self.assertRaisesRegex(ValueError, 'positive width and height'):
                            analytic(db)

    def test_negative_origin_with_positive_extents_is_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'box.def'
            path.write_text('UNITS DISTANCE MICRONS 1000 ;\nDIEAREA ( -1000 -500 ) ( 1000 1500 ) ;\n')
            db = parse_def(path)
            self.assertEqual(analyze_floorplan(db)['die']['area_um2'], 4)
            self.assertEqual(estimate_congestion(db)['max_demand'], 0)
