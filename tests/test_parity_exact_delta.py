"""Gate: TOOL_RISK_MAP vs schema delta must be EXACTLY {artemis_run_task}.

Historically CI and stage 00 only checked the subset direction
(``schema_names - risk_names`` empty), so any extra risk-map entry passed
silently. This pins the other direction: the only tolerated extra entry is
``artemis_run_task`` (the external Artemis bridge, not a schema tool), and it
also asserts that ci.yml and stages/00-preflight.sh enforce the same rule so
the check cannot silently regress to subset-only.

Safe/static only: no network, no services, no protected-file access.
``approval`` imports on Python 3.11+; schema names come from the JSON manifest
(ci.yml additionally proves their equality with ``tools.TOOL_SCHEMAS``).
"""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_RISK_EXTRA = ["artemis_run_task"]


def _schema_names() -> set[str]:
    disk = json.loads((REPO_ROOT / "features/celina/config/neural-schema.json").read_text(encoding="utf-8"))
    tp = disk["security_policy"]
    tier = set(tp["tier1_auto_tools"]) | set(tp["tier2_approval_tools"])
    domains = {n for d in disk["tool_domains"].values() for n in d.get("tools", [])}
    # CI enforces tier == domains == tools.TOOL_SCHEMAS; mirror that equality here.
    assert tier == domains, (
        f"schema tier lists != tool_domains: "
        f"missing={sorted(domains - tier)}, extra={sorted(tier - domains)}"
    )
    return tier


def test_risk_map_delta_is_exactly_artemis_run_task():
    from celina_pkg import approval

    schema = _schema_names()
    risk = set(approval.TOOL_RISK_MAP)
    missing = sorted(schema - risk)
    extra = sorted(risk - schema)
    assert not missing, f"TOOL_RISK_MAP missing tools: {missing}"
    assert extra == EXPECTED_RISK_EXTRA, (
        f"TOOL_RISK_MAP delta must be exactly {EXPECTED_RISK_EXTRA}, got: {extra}"
    )


def test_ci_workflow_enforces_exact_risk_delta():
    ci_txt = (REPO_ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    # subset direction must remain (also required by test_audit_p0_p1_fixes meta-test)
    assert "schema_names - risk_names" in ci_txt
    # exact-delta direction must be enforced, not just the subset check
    assert 'risk_extra == {"artemis_run_task"}' in ci_txt, (
        "ci.yml must assert the risk-map delta is exactly {artemis_run_task}"
    )


def test_stage00_enforces_exact_risk_delta():
    stage_txt = (REPO_ROOT / "stages/00-preflight.sh").read_text(encoding="utf-8")
    assert "schema_names - risk_names" in stage_txt
    assert 'risk_extra != ["artemis_run_task"]' in stage_txt, (
        "stage 00 must fail when the risk-map delta is not exactly ['artemis_run_task']"
    )
