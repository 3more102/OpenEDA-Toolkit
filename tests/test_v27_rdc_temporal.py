from pathlib import Path
import json
import pytest

from openeda.rdc_temporal import TemporalResetIntent, analyze_rdc_temporal, load_temporal_reset_intents


def _write_vcd(path: Path, *, sync_release=30, core_release=50):
    path.write_text(f'''$timescale 1ns $end
$scope module top $end
$var wire 1 ! clk $end
$var wire 1 " rst_n $end
$var wire 1 # rst_sync_n $end
$var wire 1 $ core_rst_n $end
$upscope $end
$enddefinitions $end
#0
0!
0"
0#
0$
#5
1!
#10
0!
#15
1!
#20
0!
1"
#25
1!
#30
0!
{('1#' if sync_release == 30 else '0#')}
{('1$' if core_release == 30 else '')}
#35
1!
{('1#' if sync_release == 35 else '')}
#40
0!
#45
1!
#50
0!
{('1$' if core_release == 50 else '0$')}
#55
1!
{('1$' if core_release == 55 else '')}
#60
0!
''',encoding='utf-8')


def test_temporal_reset_sync_cycles_and_sequence(tmp_path: Path):
    vcd=tmp_path/'r.vcd'; _write_vcd(vcd,sync_release=35,core_release=55)
    intents=[
      TemporalResetIntent('bus',('rst_n',),('clk',),0,('rst_sync_n',),min_assert_ns=10,min_sync_cycles=2,max_sync_cycles=3),
      TemporalResetIntent('core',('core_rst_n',),('clk',),0,(),min_assert_ns=10,deassert_edge_tolerance_ns=0.0,depends_on=('bus',)),
    ]
    r=analyze_rdc_temporal(vcd,intents)
    assert r['ready']
    assert r['resets'][0]['deassertions'][0]['sync_cycles'] == 2
    assert r['sequencing'][0]['status'] == 'PASS'
    assert r['formal_proof'] is False


def test_temporal_reset_detects_too_early_sync_release(tmp_path: Path):
    vcd=tmp_path/'r.vcd'; _write_vcd(vcd,sync_release=30,core_release=50)
    intent=TemporalResetIntent('bus',('rst_n',),('clk',),0,('rst_sync_n',),min_sync_cycles=2)
    r=analyze_rdc_temporal(vcd,[intent])
    assert not r['ready']
    assert any(x['code']=='too_few_sync_cycles' for x in r['resets'][0]['findings'])


def test_temporal_reset_min_assertion_and_edge_alignment(tmp_path: Path):
    vcd=tmp_path/'x.vcd'
    vcd.write_text('''$timescale 1ns $end
$scope module top $end
$var wire 1 ! clk $end
$var wire 1 " rst_n $end
$upscope $end
$enddefinitions $end
#0
0!
0"
#3
1"
#5
1!
#10
0!
''',encoding='utf-8')
    intent=TemporalResetIntent('r',('rst_n',),('clk',),0,(),min_assert_ns=5,deassert_edge_tolerance_ns=0.5)
    r=analyze_rdc_temporal(vcd,[intent])
    assert not r['ready']
    codes={x['code'] for x in r['resets'][0]['findings']}
    assert 'minimum_assertion_violated' in codes
    assert 'deassert_not_edge_aligned' in codes



def test_temporal_reset_detects_dependency_order_violation(tmp_path: Path):
    vcd=tmp_path/'r.vcd'; _write_vcd(vcd,sync_release=35,core_release=30)
    intents=[
      TemporalResetIntent('bus',('rst_n',),('clk',),0,('rst_sync_n',),min_sync_cycles=2),
      TemporalResetIntent('core',('core_rst_n',),('clk',),0,(),deassert_edge_tolerance_ns=5.0,depends_on=('bus',)),
    ]
    r=analyze_rdc_temporal(vcd,intents)
    assert not r['ready']
    assert any(x.get('status')=='ERROR' for x in r['sequencing'])
    assert any(x.get('code')=='reset_sequence_violation' for x in r['resets'][1]['findings'])

def test_load_temporal_reset_intents_validation(tmp_path: Path):
    p=tmp_path/'i.json'; p.write_text(json.dumps({'resets':[{'id':'a','reset':'r','clock':'c'},{'id':'b','reset':'rb','clock':'c','depends_on':['a']}]}))
    rows=load_temporal_reset_intents(p)
    assert rows[1].depends_on == ('a',)
    p.write_text(json.dumps({'resets':[{'id':'a','reset':'r','clock':'c','depends_on':['missing']}]}))
    with pytest.raises(ValueError,match='unknown reset ids'):
        load_temporal_reset_intents(p)
