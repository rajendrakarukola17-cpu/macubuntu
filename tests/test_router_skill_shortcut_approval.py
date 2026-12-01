"""Behavioral: router skill shortcuts require approval_cb consent (Fix 3).

Imports celina_pkg.router → requires Python 3.12+ (PEP 701 in tools.py);
runs in CI, not collectable on Python 3.11.

Deny paths must never touch the skills functions (zero side effects);
allow path must reach the (monkeypatched) handler with the parsed name.
"""

from __future__ import annotations

from celina_pkg import router, skills


def _make_router() -> router.CelinaRouter:
    return router.CelinaRouter()


def test_save_shortcut_denied_without_approval_cb(monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(
        skills, "save_last_actions_as_skill",
        lambda name, **_k: called.append(name) or "SAVED",
    )
    ans, src = _make_router().ask("save last actions as my shortcut")
    assert ans.startswith("Denied:"), ans
    assert "approval" in ans.lower()
    assert called == [], "denied path must not persist a skill"


def test_save_shortcut_denied_when_approval_refused(monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(
        skills, "save_last_actions_as_skill",
        lambda name, **_k: called.append(name) or "SAVED",
    )
    ans, _ = _make_router().ask(
        "save last actions as my shortcut",
        approval_cb=lambda _t, _d: False,
    )
    assert ans.startswith("Denied:"), ans
    assert called == []


def test_save_shortcut_allowed_with_approval(monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(
        skills, "save_last_actions_as_skill",
        lambda name, **_k: called.append(name) or "SAVED",
    )
    prompts: list[tuple[str, str]] = []

    def _approve(title: str, detail: str) -> bool:
        prompts.append((title, detail))
        return True

    ans, src = _make_router().ask(
        "save last actions as my shortcut",
        approval_cb=_approve,
    )
    assert ans == "SAVED", ans
    assert called == ["my shortcut"]
    assert prompts and prompts[0][0] == "Save skill"
    assert "my shortcut" in prompts[0][1]


def test_heal_shortcut_denied_without_approval_cb(monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(
        skills, "heal_skill_from_last_trace",
        lambda name, **_k: called.append(name) or "HEALED",
    )
    ans, _ = _make_router().ask("heal skill broken_one")
    assert ans.startswith("Denied:"), ans
    assert called == []


def test_heal_shortcut_allowed_with_approval(monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(
        skills, "heal_skill_from_last_trace",
        lambda name, **_k: called.append(name) or "HEALED",
    )
    ans, _ = _make_router().ask(
        "repair skill broken_one",
        approval_cb=lambda _t, _d: True,
    )
    assert ans == "HEALED", ans
    assert called == ["broken_one"]
