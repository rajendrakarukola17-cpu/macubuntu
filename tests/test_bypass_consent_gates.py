"""Static checks: island/router direct-call bypasses now carry consent gates.

Fix plan Fixes 2 & 3 — interim consistency patches until broker wiring (Fix 4):
- island_ui: OCR (`_trigger_live_text`) and media (`_quick_media`) must ask
  `_request_approval` BEFORE the direct tool call; the reminder notification
  is a documented user-initiated exception; `_quick_media` must run its gate
  on a worker thread (calling `_request_approval` on the GTK main thread
  would deadlock: it blocks on an event the blocked main loop must serve).
- router: "heal skill …" and "save last actions as …" shortcuts must fail
  closed when `approval_cb` is None or refuses.

Static/text-order only: island_ui needs GTK and router imports tools.py, so
behavioral tests live in test_router_skill_shortcut_approval.py (CI, 3.12+).
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
ISLAND = (REPO_ROOT / "features/celina/celina_pkg/island_ui.py").read_text(encoding="utf-8")
ROUTER = (REPO_ROOT / "features/celina/celina_pkg/router.py").read_text(encoding="utf-8")


def _function_body(src: str, def_name: str) -> str:
    """Extract one top-level (class) method body by name."""
    m = re.search(rf"\n    def {re.escape(def_name)}\(.*?(?=\n    def |\nclass |\Z)", src, re.S)
    assert m, f"function {def_name} not found"
    return m.group(0)


def test_island_ocr_gated_before_direct_call():
    body = _function_body(ISLAND, "_trigger_live_text")
    gate = body.find("_request_approval")
    call = body.find("live_text_ocr_region")
    assert gate != -1, "OCR path has no _request_approval gate"
    assert call != -1
    assert gate < call, "approval gate must precede the direct OCR call"
    assert 'GLib.idle_add(self._show_quick_result, "Denied by user.")' in body


def test_island_media_gated_on_worker_thread_before_direct_call():
    body = _function_body(ISLAND, "_quick_media")
    gate = body.find("_request_approval")
    call = body.find("tools.control_media")
    assert gate != -1, "media path has no _request_approval gate"
    assert call != -1
    assert gate < call, "approval gate must precede the direct media call"
    # Main-thread safety: the gate must run on a worker thread, and the
    # direct call must only happen after the gate inside that worker.
    assert "threading.Thread" in body, "_quick_media must not block the GTK main thread"
    worker = body.find("def _worker")
    assert worker != -1 and worker < gate, "gate must live inside _worker"
    assert 'GLib.idle_add(self.response_label.set_text, "Denied by user.")' in body


def test_island_reminder_notification_is_documented_exception():
    # The reminder loop (inside the timer callback) must carry the exception
    # comment immediately before the direct send_notification call.
    idx = ISLAND.find("tools.send_notification")
    assert idx != -1
    preceding = ISLAND[max(0, idx - 600):idx]
    assert "ALLOWED EXCEPTION" in preceding, (
        "reminder send_notification must be documented as a user-initiated exception"
    )


def test_router_heal_shortcut_fails_closed():
    body = _function_body(ROUTER, "ask")
    # locate the heal shortcut block inside ask()
    heal_gate = body.find('return "Denied: healing a skill requires approval.", "skills"')
    heal_call = body.find("skills.heal_skill_from_last_trace")
    assert heal_gate != -1, "heal shortcut has no fail-closed gate"
    assert heal_call != -1
    assert heal_gate < heal_call, "denial must precede the heal call"
    # None-callback must deny
    assert "approval_cb is None or not approval_cb" in body


def test_router_save_shortcut_fails_closed():
    body = _function_body(ROUTER, "ask")
    save_gate = body.find('return "Denied: saving a skill requires approval.", "skills"')
    save_call = body.find("skills.save_last_actions_as_skill")
    assert save_gate != -1, "save shortcut has no fail-closed gate"
    assert save_call != -1
    assert save_gate < save_call, "denial must precede the save call"
