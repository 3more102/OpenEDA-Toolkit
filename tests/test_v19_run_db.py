import json
import pytest
from openeda.run_db import record_run, list_runs, get_run, compare_runs, evaluate_regression


def report(slack, *, area=100.0, power=0.1, success=True):
    return {"project":"chip","success":success,"qor":{"timing":{"worst_setup_slack":slack},"physical":{"area":area,"power_w":power}}}


def test_run_database_record_list_show_compare(tmp_path):
    db=tmp_path/'runs.sqlite'
    a=record_run(db,report(0.1,area=100,power=0.10),label='base')
    b=record_run(db,report(0.05,area=108,power=0.12),label='candidate')
    assert a['id'] == 1 and b['id'] == 2
    rows=list_runs(db)
    assert rows['count'] == 2 and rows['runs'][0]['label'] == 'candidate'
    assert get_run(db,1)['qor']['timing']['worst_setup_slack'] == pytest.approx(0.1)
    cmp=compare_runs(db,1,2)
    assert cmp['comparison']['metrics']['timing.worst_setup_slack']['status'] == 'regressed'
    assert cmp['comparison']['metrics']['physical.area']['delta_percent'] == pytest.approx(8.0)


def test_regression_thresholds_detect_area_power_and_wns(tmp_path):
    db=tmp_path/'runs.sqlite'
    record_run(db,report(0.10,area=100,power=0.10))
    record_run(db,report(0.02,area=107,power=0.106))
    cmp=compare_runs(db,1,2)
    gates=evaluate_regression(cmp,{"area_percent":5,"power_percent":5,"wns_ns":0.05})
    assert not gates['passed']
    names={x['threshold'] for x in gates['violations']}
    assert {'area_percent','power_percent','wns_ns'} <= names


def test_run_database_missing_id_and_bad_limit(tmp_path):
    db=tmp_path/'runs.sqlite'
    with pytest.raises(ValueError): get_run(db,99)
    with pytest.raises(ValueError): list_runs(db,limit=0)
