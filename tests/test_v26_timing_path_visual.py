from pathlib import Path
import pytest
from openeda.timing_path_visual import render_timing_path_svg, write_timing_path_svg

REPORT={
 'worst_slack':-0.1,
 'top_paths':[{'kind':'setup','endpoint':'u2/D','slack':-0.1,'path':['in','u1/A','u1/Y','u2/D']}],
 'arrivals':{'in':0.0,'u1/A':0.1,'u1/Y':0.8,'u2/D':1.1},
 'required':{'in':1.0,'u1/A':1.0,'u1/Y':1.0,'u2/D':1.0},
 'slack':{'in':1.0,'u1/A':0.9,'u1/Y':0.2,'u2/D':-0.1},
}

def test_svg_contains_nodes_and_metadata(tmp_path: Path):
    text=render_timing_path_svg(REPORT,title='Critical')
    assert '<svg' in text and 'u2/D' in text and 'slack=-0.1' in text
    out=write_timing_path_svg(REPORT,tmp_path/'p.svg')
    assert out.exists() and out.read_text().startswith('<svg')

def test_svg_rejects_missing_path():
    with pytest.raises(ValueError,match='no top_paths'):
        render_timing_path_svg({})
