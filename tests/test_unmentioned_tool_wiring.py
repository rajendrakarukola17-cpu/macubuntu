"""Static wiring + gate-outcome pins for the 11 tools previously unmentioned.

During the 2026-11-27 assessment, 11 of the 106 declared tools appeared in no
test file: find_text_on_screen, forget_skill, list_running_apps, list_skills,
press_hotkey, reject_quarantined_skill, save_last_actions_as_skill,
scroll_screen, start_recording, stop_recording, update_skill.

This module pins their *gate inputs* (schema tier, TOOL_RISK_MAP risk,
handler-map membership) and the resulting execute_tool outcome, using only
py3.11-safe sources (JSON manifest + approval import + tools.py text parsing).
Live dispatch assertions live in test_unmentioned_tool_dispatch.py (CI,
Python 3.12+).

Static only: no execution, no network, no services.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "features" / "celina"))

ELEVEN = (
    "find_text_on_screen",
    "forget_skill",
    "list_running_apps",
    "list_skills",
    "press_hotkey",
    "reject_quarantined_skill",
    "save_last_actions_as_skill",
    "scroll_screen",
    "start_recording",
    "stop_recording",
    "update_skill",
)

# Pinned gate outcomes for execute_tool (tools.py:5460-5481):
# PASS = Tier-1 AND not in _APPROVAL_TOOL_MAP AND risk == READ_ONLY.
EXPECTED_PASS = frozenset({"find_text_on_screen", "list_running_apps", "list_skills"})
EXPECTED_DENIED = frozenset(ELEVEN) - EXPECTED_PASS


def _schema_state() -> tuple[set[str], set[str], set[str]]:
    disk = json.loads(
        (REPO_ROOT / "features/celina/config/neural-schema.json").read_text(encoding="utf-8")
    )
    tp = disk["security_policy"]
    tier1 = set(tp["tier1_auto_tools"])
    tier2 = set(tp["tier2_approval_tools"])
    domains = {n for d in disk["tool_domains"].values() for n in d.get("tools", [])}
    return tier1, tier2, domains


def _map_blocks() -> tuple[set[str], set[str]]:
    """Text-parse the two handler maps from tools.py (not importable on 3.11)."""
    src = (REPO_ROOT / "features/celina/celina_pkg/tools.py").read_text(encoding="utf-8")

    def block(var: str) -> set[str]:
        m = re.search(re.escape(var) + r"\s*[:=][^=]*=\s*\{(.*?)\n\}", src, re.S)
        assert m, f"{var} block not found in tools.py"
        return set(re.findall(r'"(\w+)"\s*:', m.group(1)))

    return block("_AUTO_TOOL_MAP"), block("_APPROVAL_TOOL_MAP")


def test_eleven_declared_in_schema_tiers_and_domains():
    tier1, tier2, domains = _schema_state()
    for name in ELEVEN:
        assert (name in tier1) ^ (name in tier2), f"{name} not in exactly one tier"
        assert name in domains, f"{name} missing from tool_domains"


def test_eleven_present_in_tool_risk_map():
    from celina_pkg import approval

    for name in ELEVEN:
        risk = approval.TOOL_RISK_MAP.get(name)
        assert risk is not None, f"{name} missing from TOOL_RISK_MAP"
        assert risk.value, f"{name} has empty risk value"


def test_eleven_have_exactly_one_handler_map_entry():
    auto_map, appr_map = _map_blocks()
    for name in ELEVEN:
        membership = (name in auto_map) + (name in appr_map)
        assert membership == 1, (
            f"{name} must be in exactly one of _AUTO_TOOL_MAP/_APPROVAL_TOOL_MAP "
            f"(auto={name in auto_map}, approval={name in appr_map})"
        )


def test_gate_outcome_pinned_for_eleven():
    """Pin the deny/pass split so drift in tier, risk, or maps is caught."""
    from celina_pkg import approval

    tier1, tier2, _ = _schema_state()
    auto_map, appr_map = _map_blocks()
    passes: set[str] = set()
    denied: set[str] = set()
    for name in ELEVEN:
        is_t2 = name in tier2
        risk = approval.TOOL_RISK_MAP[name]
        gate_pass = (
            not is_t2
            and name in tier1
            and name not in appr_map
            and risk.value == "read_only"
        )
        (passes if gate_pass else denied).add(name)
    assert passes == set(EXPECTED_PASS), f"pass set drifted: {sorted(passes)}"
    assert denied == set(EXPECTED_DENIED), f"denied set drifted: {sorted(denied)}"


def test_deny_message_constant_present_in_tools_source():
    """The fail-closed message the eight gated tools must return."""
    src = (REPO_ROOT / "features/celina/celina_pkg/tools.py").read_text(encoding="utf-8")
    assert "Denied: this tool requires a trusted approval broker" in src
    # fast-intent actuator path stays disabled
    assert "_trusted_fast_intent_dispatch_available" in src
