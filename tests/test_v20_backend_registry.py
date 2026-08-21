import pytest

from openeda.backends.registry import BackendAdapter, BackendDescriptor, BackendRegistry, builtin_backend_registry


def test_builtin_registry_exposes_major_backends():
    reg = builtin_backend_registry()
    assert reg.names() == ["openroad", "opensta", "yosys"]
    desc = {x["name"]: x for x in reg.describe()}
    assert desc["yosys"]["category"] == "synthesis"
    assert "synthesis" in desc["yosys"]["stages"]
    assert "routing" in desc["openroad"]["stages"]
    assert "sta" in desc["opensta"]["stages"]


def test_registry_duplicate_protection_and_category():
    reg = BackendRegistry()
    b = BackendAdapter(BackendDescriptor("fake", "sta", ("sta",)), lambda cfg, dry_run=False: {"success": True})
    reg.register(b)
    assert reg.get("fake") is b
    assert reg.by_category("sta") == [b]
    with pytest.raises(ValueError):
        reg.register(b)
    with pytest.raises(KeyError):
        reg.get("missing")
