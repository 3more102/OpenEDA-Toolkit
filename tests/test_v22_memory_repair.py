import pytest

from openeda.memory_repair import MemoryFailure, MemoryRepairSpec, plan_memory_repair, plan_memory_repairs


def test_exact_row_column_repair_cover():
    spec = MemoryRepairSpec(
        "sram0", 16, 8, spare_rows=1, spare_columns=1,
        failures=(MemoryFailure(1, 1), MemoryFailure(1, 2), MemoryFailure(3, 2)),
    )
    plan = plan_memory_repair(spec)
    assert plan.repairable
    assert plan.assignment.repaired_rows == (1,)
    assert plan.assignment.repaired_columns == (2,)
    assert plan.coverage_percent == 100.0
    assert len(plan.signature) == 64
    assert plan.row_fuses[0]["bad_row"] == 1
    assert plan.column_fuses[0]["bad_column"] == 2


def test_partial_plan_maximizes_coverage_when_unrepairable():
    spec = MemoryRepairSpec(
        "sram1", 16, 8, spare_rows=1, spare_columns=0,
        failures=(MemoryFailure(0, 0), MemoryFailure(1, 1), MemoryFailure(1, 2), MemoryFailure(1, 3)),
    )
    plan = plan_memory_repair(spec)
    assert not plan.repairable
    assert plan.assignment.repaired_rows == (1,)
    assert plan.repaired_failure_count == 3
    assert plan.assignment.unrepaired_failures == (MemoryFailure(0, 0),)
    assert plan.coverage_percent == 75.0


def test_memory_repair_batch_and_validation():
    a = MemoryRepairSpec("a", 4, 4, spare_rows=1, failures=(MemoryFailure(0, 0),))
    b = MemoryRepairSpec("b", 4, 4, spare_columns=1, failures=(MemoryFailure(2, 3),))
    result = plan_memory_repairs([a, b]).to_dict()
    assert result["repairable"] is True
    assert result["summary"]["repaired_failures"] == 2
    with pytest.raises(ValueError, match="outside"):
        MemoryRepairSpec("bad", 2, 2, failures=(MemoryFailure(2, 0),)).validate()
