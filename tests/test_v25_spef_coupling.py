from pathlib import Path
import pytest
from openeda.spef import SPEFParasitics

ROOT=Path(__file__).resolve().parents[1]


def test_directional_coupling_ranking_and_activity():
    spef=SPEFParasitics.from_file(ROOT/'examples/coupled.spef')
    r=spef.coupling_risk_summary(activity={'n1':0.2,'n2':0.8})
    assert r['signoff'] is False
    assert r['directional_rows_total'] == 2
    assert r['ranking'][0]['aggressor'] == 'n2'
    assert r['ranking'][0]['aggressor_activity'] == pytest.approx(0.8)
    assert r['ranking'][0]['worst_case_incremental_delay_ns'] > 0


def test_coupling_ranking_top_and_validation():
    spef=SPEFParasitics.from_file(ROOT/'examples/coupled.spef')
    assert spef.coupling_risk_summary(top=1)['rows_returned'] == 1
    with pytest.raises(ValueError): spef.coupling_risk_summary(top=0)
    with pytest.raises(ValueError): spef.coupling_risk_summary(activity={'n1':1.2})
