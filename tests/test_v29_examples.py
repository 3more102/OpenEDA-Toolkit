from pathlib import Path
import openeda
from openeda.netlist import Netlist
from openeda.power_intent import load_power_intent, analyze_power_intent
from openeda.upf_subset import parse_upf_subset

ROOT=Path(__file__).resolve().parents[1]
EX=ROOT/'examples'/'v29'


def test_v29_power_intent_example():
    report=analyze_power_intent(Netlist.from_json(EX/'low_power_netlist.json'),load_power_intent(EX/'power_intent.json'))
    assert report['ready'] is True
    assert report['summary']['crossings'] >= 1
    assert report['retention'][0]['status']=='PASS'


def test_v29_upf_inventory_example():
    report=parse_upf_subset(EX/'design.upf').to_dict()
    assert report['summary']['supported_commands']==10
    assert report['summary']['unsupported_commands']==1


def test_v29_public_api_available():
    assert callable(openeda.analyze_power_intent)
    assert callable(openeda.load_power_intent)
    assert callable(openeda.parse_upf_subset)
