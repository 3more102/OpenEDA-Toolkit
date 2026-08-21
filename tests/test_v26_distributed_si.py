from pathlib import Path
import pytest

from openeda.distributed_si import parse_distributed_spef_net, simulate_crosstalk_transient

SPEF = r'''*SPEF "IEEE 1481-1998"
*C_UNIT 1 PF
*R_UNIT 1 OHM
*D_NET victim 0.050
*CONN
*P victim I
*CAP
1 victim 0.010
2 victim:1 0.020
3 victim:2 0.020
4 victim:1 aggressor:1 0.010
*RES
1 victim victim:1 100
2 victim:1 victim:2 200
*END
*D_NET aggressor 0.010
*CONN
*CAP
1 aggressor:1 0.010
*RES
*END
'''

def test_parse_and_transient(tmp_path: Path):
    p=tmp_path/'x.spef'; p.write_text(SPEF)
    model=parse_distributed_spef_net(p,'victim')
    assert len(model.resistors)==2
    assert len(model.coupling_caps)==1
    r=simulate_crosstalk_transient(model,driver_node='victim',receiver_node='victim:2',driver_resistance_ohm=25,aggressor_rise_ns=0.05,duration_ns=0.5,timestep_ns=0.005)
    assert r['signoff'] is False
    assert r['peak_noise_magnitude_v'] > 0
    assert r['peak_receiver_voltage_v'] > 0
    assert len(r['samples']) == 100
    # The quiet victim should relax after the aggressor edge.
    assert abs(r['samples'][-1]['receiver_voltage_v']) < r['peak_noise_magnitude_v']

def test_transient_rejects_bad_nodes(tmp_path: Path):
    p=tmp_path/'x.spef'; p.write_text(SPEF)
    model=parse_distributed_spef_net(p,'victim')
    with pytest.raises(ValueError,match='unknown receiver'):
        simulate_crosstalk_transient(model,driver_node='victim',receiver_node='missing')
