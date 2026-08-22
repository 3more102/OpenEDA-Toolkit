import json
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from openeda.closure_export import closure_to_sarif, export_closure_report


def report():
    return {
        "schema": "openeda-closure-triage-v1",
        "ready": False,
        "issues": [
            {
                "issue_id": "OE-ERR",
                "source": "openeda-design-check-v1",
                "source_file": "reports/design.json",
                "category": "DESIGN",
                "severity": "ERROR",
                "code": "LEF_MACRO_MISSING",
                "message": "macro missing",
                "object": "SRAM",
                "waived": False,
                "owner": "physical-team",
                "priority": "P1",
                "change": "NEW",
                "evidence": {"line": 12},
            },
            {
                "issue_id": "OE-WAIVED",
                "source": "openeda-cdc-protocol-v1",
                "category": "CDC",
                "severity": "WARNING",
                "code": "CDC_REVIEW",
                "message": "review crossing",
                "object": "u_sync",
                "waived": True,
                "waiver_id": "CDC-001",
                "priority": "P3",
                "change": "PERSISTENT",
            },
        ],
    }


def test_sarif_uses_stable_fingerprint_baseline_and_suppression():
    sarif = closure_to_sarif(report())
    assert sarif["version"] == "2.1.0"
    results = sarif["runs"][0]["results"]
    err = next(x for x in results if x["partialFingerprints"]["openedaIssueId"] == "OE-ERR")
    waived = next(x for x in results if x["partialFingerprints"]["openedaIssueId"] == "OE-WAIVED")
    assert err["level"] == "error"
    assert err["baselineState"] == "new"
    assert err["locations"][0]["physicalLocation"]["region"]["startLine"] == 12
    assert waived["baselineState"] == "unchanged"
    assert waived["suppressions"][0]["status"] == "accepted"


def test_export_writes_sarif_junit_and_markdown(tmp_path: Path):
    result = export_closure_report(
        report(),
        sarif_path=tmp_path / "closure.sarif",
        junit_path=tmp_path / "closure.xml",
        markdown_path=tmp_path / "closure.md",
        failure_threshold="ERROR",
    )
    assert result["summary"]["outputs"] == 3
    sarif = json.loads((tmp_path / "closure.sarif").read_text())
    assert len(sarif["runs"][0]["results"]) == 2
    root = ET.parse(tmp_path / "closure.xml").getroot()
    assert root.attrib["tests"] == "2"
    assert root.attrib["failures"] == "1"
    assert root.attrib["skipped"] == "1"
    md = (tmp_path / "closure.md").read_text()
    assert "Open errors: **1**" in md
    assert "physical-team" in md
    assert "OE-WAIVED" not in md  # open-issue table excludes waived rows


def test_junit_warning_threshold_can_fail_warning(tmp_path: Path):
    data = report()
    data["issues"][0]["severity"] = "WARNING"
    data["issues"][1]["waived"] = False
    export_closure_report(data, junit_path=tmp_path / "w.xml", failure_threshold="WARNING")
    root = ET.parse(tmp_path / "w.xml").getroot()
    assert root.attrib["failures"] == "2"


def test_export_requires_output():
    with pytest.raises(ValueError, match="at least one"):
        export_closure_report(report())
