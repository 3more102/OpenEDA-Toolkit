from pathlib import Path

import pytest

from openeda.backends.opensta import OpenSTAConfig, build_opensta_script, run_opensta


def cfg(tmp_path: Path, **kw):
    base=dict(top="top",netlist="netlist.v",sdc="constraints.sdc",liberties=["slow.lib","fast.lib"],out_dir=str(tmp_path))
    base.update(kw)
    return OpenSTAConfig(**base)


def test_opensta_scalar_script(tmp_path):
    text=build_opensta_script(cfg(tmp_path,spef="final.spef",power_saif="activity.saif",power_report=True))
    assert 'read_liberty "slow.lib"' in text
    assert 'read_spef "final.spef"' in text
    assert 'read_saif "activity.saif"' in text
    assert 'report_power' in text
    assert 'sta_pocv_mode' not in text
    assert '-min_pulse_width' in text


def test_opensta_ssta_lvf_script(tmp_path):
    text=build_opensta_script(cfg(tmp_path,ssta_mode="skew_normal",ssta_quantile=3.25))
    assert 'set sta_pocv_mode skew_normal' in text
    assert 'set sta_pocv_quantile 3.25' in text
    assert 'variation' in text


def test_opensta_dry_run(tmp_path):
    result=run_opensta(cfg(tmp_path,ssta_mode="normal"),dry_run=True)
    assert result["success"] is True
    assert result["backend"] == "opensta"
    assert Path(result["script"]).exists()
    assert result["statistical_timing"]["delegated_to_opensta"] is True


def test_opensta_rejects_invalid_mode(tmp_path):
    with pytest.raises(ValueError):
        build_opensta_script(cfg(tmp_path,ssta_mode="invalid"))


def test_opensta_rejects_two_activity_formats(tmp_path):
    with pytest.raises(ValueError):
        build_opensta_script(cfg(tmp_path,power_vcd="a.vcd",power_saif="a.saif"))
