from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from openeda.def_parser import parse_def


class DEFNetConnectionsTest(unittest.TestCase):
    def parse(self, text):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "routed.def"
            path.write_text(text, encoding="utf-8")
            return parse_def(path)

    def test_special_nets_are_not_regular_nets(self):
        db = self.parse("""VERSION 5.8 ;
DESIGN routing ;
SPECIALNETS 1 ;
- VDD ( PIN VDD ) + USE POWER ;
END SPECIALNETS
NETS 1 ;
- clk ( PIN CLK ) ( U1 CK ) ;
END NETS
END DESIGN
""")
        self.assertEqual(db.summary()["specialnets"], 1)
        self.assertEqual(db.summary()["nets"], 1)
        self.assertEqual(db.nets["clk"].connections, [("PIN", "CLK"), ("U1", "CK")])

    def test_routes_and_virtual_pin_coordinates_are_not_endpoints(self):
        db = self.parse("""VERSION 5.8 ;
DESIGN routing ;
NETS 2 ;
- scan
  ( U1 SO + SYNTHESIZED ) ( U2 SI + SYNTHESIZED )
  + VPIN v1 LAYER metal1 ( -2 -2 ) ( 2 2 ) PLACED ( 100 200 ) N
  + SUBNET s1 ( U3 Q ) ( VPIN v1 ) ROUTED metal1 ( 10 20 ) ( * 30 )
  + ROUTED metal1 ( 100 200 ) ( * 250 ) ;
- unrouted ( PIN RESET ) ( U1 RST ) ;
END NETS
END DESIGN
""")
        self.assertEqual(db.nets["scan"].connections,
                         [("U1", "SO"), ("U2", "SI"), ("U3", "Q"), ("VPIN", "v1")])
        self.assertEqual(db.nets["unrouted"].connections, [("PIN", "RESET"), ("U1", "RST")])
