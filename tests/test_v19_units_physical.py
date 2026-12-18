import json
import pytest

from openeda.units import convert, parse_quantity, UnitError
from openeda.lef import parse_lef
from openeda.def_parser import parse_def
from openeda.physical_analytics import analyze_floorplan, placement_qor, estimate_congestion, analyze_physical

LEF='''
VERSION 5.8 ;
UNITS
  DATABASE MICRONS 1000 ;
END UNITS
SITE CoreSite
  SIZE 1.0 BY 2.0 ;
END CoreSite
LAYER M1
  TYPE ROUTING ;
  DIRECTION HORIZONTAL ;
  PITCH 0.20 ;
  WIDTH 0.10 ;
END M1
MACRO INVX1
  CLASS CORE ;
  SITE CoreSite ;
  SIZE 1.0 BY 2.0 ;
  PIN A
    DIRECTION INPUT ;
  END A
  PIN Y
    DIRECTION OUTPUT ;
  END Y
  OBS
    RECT 0 0 0.1 0.1 ;
  END
END INVX1
'''

DEF='''
VERSION 5.8 ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 10000 10000 ) ;
ROW ROW_0 CoreSite 0 0 N DO 10 BY 1 STEP 1000 0 ;
COMPONENTS 2 ;
- U1 INVX1 + PLACED ( 1000 1000 ) N ;
- U2 INVX1 + PLACED ( 5000 5000 ) N ;
END COMPONENTS
PINS 2 ;
- IN + NET n1 + DIRECTION INPUT + PLACED ( 0 1000 ) N ;
- OUT + NET n2 + DIRECTION OUTPUT + PLACED ( 10000 5000 ) N ;
END PINS
NETS 2 ;
- n1 ( PIN IN ) ( U1 A ) ;
- n2 ( U1 Y ) ( U2 A ) ( PIN OUT ) ;
END NETS
SPECIALNETS 2 ;
END SPECIALNETS
VIAS 1 ;
END VIAS
END DESIGN
'''

def write_files(tmp_path):
    lp=tmp_path/'tech.lef'; dp=tmp_path/'chip.def'; lp.write_text(LEF); dp.write_text(DEF); return lp,dp

def test_units_safe_conversion_and_dimension_guard():
    assert convert(1000,'ps','ns') == pytest.approx(1.0)
    assert convert(1.2,'V','mV') == pytest.approx(1200)
    assert parse_quantity('45 fF',to_unit='pF') == pytest.approx(0.045)
    with pytest.raises(UnitError): convert(1,'ns','V')
    with pytest.raises(UnitError): parse_quantity('10 bananas')

def test_lef_subset_parser(tmp_path):
    lp,_=write_files(tmp_path); db=parse_lef(lp)
    assert db.database_microns == 1000
    assert db.layers['M1'].direction == 'HORIZONTAL'
    assert db.layers['M1'].pitch == pytest.approx(0.2)
    assert db.macros['INVX1'].area == pytest.approx(2.0)
    assert len(db.macros['INVX1'].pins) == 2
    assert db.macros['INVX1'].obstructions == 1

def test_def_subset_parser(tmp_path):
    _,dp=write_files(tmp_path); db=parse_def(dp)
    assert db.summary()['die']['area_um2'] == pytest.approx(100.0)
    assert len(db.components) == 2
    assert db.components['U2'].x == 5000
    assert len(db.nets['n2'].connections) == 3
    assert db.specialnets == 2
    assert db.vias == 1

def test_physical_analytics_hpwl_utilization_congestion(tmp_path):
    lp,dp=write_files(tmp_path); d=parse_def(dp); l=parse_lef(lp)
    f=analyze_floorplan(d,l)
    assert f['utilization'] == pytest.approx(0.04)
    assert f['pins']['edge_pins'] == 2
    q=placement_qor(d,l)
    assert q['hpwl_um'] > 0
    assert q['overlap_count'] == 0
    c=estimate_congestion(d,grid_x=4,grid_y=4)
    assert c['nets_analyzed'] == 2
    assert c['model'].startswith('bbox-demand')
    result=analyze_physical(dp,lp,grid_x=4,grid_y=4)
    assert result['floorplan']['instances']['placed'] == 2

def test_congestion_grid_rejects_bad_dimensions(tmp_path):
    _,dp=write_files(tmp_path); d=parse_def(dp)
    with pytest.raises(ValueError): estimate_congestion(d,grid_x=0,grid_y=4)


def test_lef_geometry_in_vias_and_viarules_does_not_redefine_routing_layers(tmp_path):
    source = tmp_path / "vias.lef"
    source.write_text("""
VERSION 5.8 ;
LAYER M1
  TYPE ROUTING ;
  DIRECTION HORIZONTAL ;
  PITCH 0.28 ;
  WIDTH 0.14 ;
END M1
LAYER V1
  TYPE CUT ;
END V1
LAYER M2
  TYPE ROUTING ;
  DIRECTION VERTICAL ;
  PITCH 0.32 ;
  WIDTH 0.16 ;
END M2
VIA Via12 DEFAULT
  LAYER M1 ;
    RECT -0.07 -0.07 0.07 0.07 ;
  LAYER V1 ;
    RECT -0.03 -0.03 0.03 0.03 ;
  LAYER M2 ;
    RECT -0.08 -0.08 0.08 0.08 ;
END Via12
VIARULE Rule12 GENERATE
  LAYER M1 ;
    ENCLOSURE 0.02 0.02 ;
  LAYER M2 ;
    ENCLOSURE 0.02 0.02 ;
  LAYER V1 ;
    RECT -0.03 -0.03 0.03 0.03 ;
    SPACING 0.1 BY 0.1 ;
END Rule12
END LIBRARY
""")
    db = parse_lef(source)
    assert set(db.layers) == {"M1", "V1", "M2"}
    assert db.summary()["routing_layers"] == 2
    assert db.layers["M1"].direction == "HORIZONTAL"
    assert db.layers["M1"].pitch == pytest.approx(0.28)
    assert db.layers["V1"].layer_type == "CUT"
    assert db.layers["M2"].width == pytest.approx(0.16)
