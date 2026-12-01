"""Live execute_tool dispatch for the 11 previously unmentioned tools.

Companion to test_unmentioned_tool_wiring.py (static, py3.11-safe). This file
imports ``celina_pkg.tools`` and therefore requires Python 3.12+ (PEP 701
f-strings) — it runs in CI; it cannot be collected on Python 3.11.

Contract asserted here:
- The 8 gated tools fail closed with the broker-denial message and never reach
  a handler.
- The 3 Tier-1 read-only tools (find_text_on_screen, list_running_apps,
  list_skills) dispatch to their handler — stubbed via monkeypatch, so no real
  screen scan / process listing / skill listing side effects occur.

No network, no live services; conftest redirects HOME/XDG to a temp dir.
"""

from __future__ import annotations

import pytest

from celina_pkg import tools

# Gate outcome pinned by test_unmentioned_tool_wiring.py::test_gate_outcome_pinned_for_eleven
DENIED_TOOLS = (
    "forget_skill",
    "press_hotkey",
    "reject_quarantined_skill",
    "save_last_actions_as_skill",
    "scroll_screen",
    "start_recording",
    "stop_recording",
    "update_skill",
)
PASS_TOOLS = (
    "find_text_on_screen",
    "list_running_apps",
    "list_skills",
)
BROKER_DENIAL = "Denied: this tool requires a trusted approval broker"


def test_eight_gated_tools_fail_closed_and_never_reach_handlers(monkeypatch):
    reached: list[str] = []

    def _should_not_run(**_kwargs):  # pragma: no cover - must stay uncalled
        reached.append("called")
        return "STUB-SHOULD-NOT-RUN"

    for name in DENIED_TOOLS:
        # Stub every possible map entry so a gate regression would be visible.
        monkeypatch.setitem(tools._AUTO_TOOL_MAP, name, _should_not_run, raising=False)
        monkeypatch.setitem(tools._APPROVAL_TOOL_MAP, name, _should_not_run, raising=False)
        result = tools.execute_tool(name, {})
        assert result.startswith("Denied:"), f"{name} not denied: {result!r}"
        assert BROKER_DENIAL in result or "invalid or unsupported" in result, (
            f"{name} unexpected denial reason: {result!r}"
        )
    assert reached == [], "a gated tool reached its handler — gate regression"


def test_three_read_only_tools_dispatch_to_stubbed_handlers(monkeypatch):
    calls: list[str] = []

    def _stub(**_kwargs):
        calls.append("dispatched")
        return "STUB-OK"

    for name in PASS_TOOLS:
        monkeypatch.setitem(tools._AUTO_TOOL_MAP, name, _stub)

    assert tools.execute_tool("list_skills", {}) == "STUB-OK"
    assert tools.execute_tool("list_running_apps", {}) == "STUB-OK"
    assert (
        tools.execute_tool("find_text_on_screen", {"target_text": "probe"})
        == "STUB-OK"
    )
    assert len(calls) == 3, f"expected 3 dispatches, got {len(calls)}"


def test_gate_denial_precedes_argument_validation():
    """Denied tools are refused before schema/argument checks run."""
    for name in DENIED_TOOLS:
        # Deliberately invalid/empty args: the gate must still deny, not error.
        result = tools.execute_tool(name, {"__bogus_arg__": True})
        assert result.startswith("Denied:"), f"{name}: {result!r}"
