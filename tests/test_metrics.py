import json
import tempfile
import unittest
from pathlib import Path

from openeda.metrics import (
    parse_antenna_report,
    parse_ir_drop_voltage_csv,
    parse_klayout_lyrdb,
    parse_netgen_lvs_report,
    parse_openroad_drc,
)
from openeda.quality import evaluate_quality_gates


class MetricsTests(unittest.TestCase):
    def test_signoff_report_parsers(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            (d/'drc.rpt').write_text('Total violations: 3\n')
            (d/'antenna.rpt').write_text('Antenna violations: 2\n')
            (d/'lvs.out').write_text('Circuits match uniquely.\n')
            (d/'drc.lyrdb').write_text('<?xml version="1.0"?><report-database><items><item/><item/></items></report-database>')
            (d/'ir.csv').write_text('instance,voltage\nu1,0.97\nu2,0.95\n')
            self.assertEqual(parse_openroad_drc(d/'drc.rpt')['violations'],3)
            self.assertEqual(parse_antenna_report(d/'antenna.rpt')['violations'],2)
            self.assertTrue(parse_netgen_lvs_report(d/'lvs.out')['matched'])
            self.assertEqual(parse_klayout_lyrdb(d/'drc.lyrdb')['violations'],2)
            ir=parse_ir_drop_voltage_csv(d/'ir.csv',supply_voltage=1.0)
            self.assertAlmostEqual(ir['min_voltage'],0.95)
            self.assertAlmostEqual(ir['worst_drop_percent'],5.0)

    def test_quality_gates(self):
        report={
            'sta':{'worst_setup_slack':0.12,'worst_hold_slack':0.04},
            'stages':{
                'physical_design':{'metrics':{'route_drc':{'violations':0},'antenna':{'violations':1},'ir_drop':{'worst_drop_percent':4.0}}},
                'drc':{'violations':0}, 'lvs':{'matched':True},
            },
        }
        q=evaluate_quality_gates(report,{'min_setup_slack':0.1,'min_hold_slack':0.0,'max_route_drc':0,'max_antenna_violations':1,'max_ir_drop_percent':5,'max_signoff_drc':0,'require_lvs_match':True})
        self.assertTrue(q['success'])
        q2=evaluate_quality_gates(report,{'max_antenna_violations':0})
        self.assertFalse(q2['success'])

if __name__=='__main__': unittest.main()

class PowerMetricTests(unittest.TestCase):
    def test_openroad_power_and_gate(self):
        from openeda.metrics import parse_openroad_power
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'power.rpt'
            p.write_text('''Group Internal Switching Leakage Total\nTotal 1.51e-04 7.83e-05 1.32e-09 2.30e-04 100.0%\n''')
            r=parse_openroad_power(p)
            self.assertAlmostEqual(r['total_w'],2.30e-4)
            report={'stages':{'physical_design':{'metrics':{'power':r}}}}
            self.assertTrue(evaluate_quality_gates(report,{'max_total_power_w':3e-4})['success'])
            self.assertFalse(evaluate_quality_gates(report,{'max_total_power_w':2e-4})['success'])

class TimingClosureMetricTests(unittest.TestCase):
    def test_scalar_timing_reports_and_quality(self):
        from openeda.metrics import parse_opensta_scalar
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            (d/'wns.rpt').write_text('worst slack -0.0123\n')
            (d/'tns.rpt').write_text('tns -0.055\n')
            (d/'skew.rpt').write_text('clock skew 0.080\n')
            self.assertAlmostEqual(parse_opensta_scalar(d/'wns.rpt',labels=(r'worst\\s+slack',))['value'],-0.0123)
            report={'stages':{'physical_design':{'metrics':{'setup_wns':{'value':0.02},'tns':{'value':-0.05},'clock_skew':{'value':0.08}}}}}
            self.assertTrue(evaluate_quality_gates(report,{'min_setup_slack':0.0,'min_tns':-0.1,'max_clock_skew':0.1})['success'])
            self.assertFalse(evaluate_quality_gates(report,{'max_clock_skew':0.05})['success'])
