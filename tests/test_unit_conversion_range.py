import math
import sys

import pytest

from openeda.units import UnitError, convert, parse_quantity


def test_representable_conversions_survive_extreme_scaling():
    large = sys.float_info.max / 2
    tiny = math.ulp(0.0)
    assert convert(large, "kohm", "kohm") == large
    assert convert(tiny, "fF", "fF") == tiny
    assert convert(tiny, "fF", "pF") == 0.0
    assert convert(tiny, "fF", "fF") == parse_quantity(f"{tiny} fF")[0]
    assert convert(1e-320, "fF", "pF") > 0.0


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_reject_nonfinite_numeric_conversion(value):
    with pytest.raises(UnitError, match="finite"):
        convert(value, "W", "mW")


@pytest.mark.parametrize("target", [None, "W"])
def test_reject_nonfinite_parsed_quantity(target):
    with pytest.raises(UnitError, match="finite"):
        parse_quantity("1e999 W", to_unit=target)


def test_reject_overflowing_conversion_result():
    with pytest.raises(UnitError, match="finite"):
        convert(sys.float_info.max, "W", "mW")
