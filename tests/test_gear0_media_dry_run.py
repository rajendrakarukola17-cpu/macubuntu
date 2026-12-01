"""Static tests: gear0_media_execute must honor dry_run (no audio-stack calls).

Regression for the P3 #1 bypass: the router passes ``dry_run`` into every
Gear-0 executor, but ``gear0_media_execute`` previously ignored it and ran
``pactl``/``amixer``/MPRIS subprocesses even for "simulate:" prompts.

No network, no services, no real audio stack — subprocess/shutil are monkeypatched.
"""

from __future__ import annotations

from celina_pkg import gear0_media

_ALL_HANDLERS = ("play", "pause", "next", "previous", "volume_up", "volume_down")


def _forbid_subprocess(*_args, **_kwargs):
    raise AssertionError("subprocess.run must not be called in dry-run")


def test_dry_run_returns_simulated_result_without_subprocess(monkeypatch):
    monkeypatch.setattr(gear0_media.subprocess, "run", _forbid_subprocess)
    monkeypatch.setattr(gear0_media.shutil, "which", lambda *_a: "/usr/bin/pactl")
    for handler in _ALL_HANDLERS:
        res = gear0_media.gear0_media_execute(handler, "simulate anything", dry_run=True)
        assert res is not None, f"dry-run for {handler} must return a message"
        assert "Dry-Run" in res, f"unexpected dry-run message for {handler}: {res!r}"


def test_dry_run_unknown_handler_returns_none(monkeypatch):
    monkeypatch.setattr(gear0_media.subprocess, "run", _forbid_subprocess)
    res = gear0_media.gear0_media_execute("no_such_handler", "x", dry_run=True)
    assert res is None


def test_dry_run_false_still_reaches_audio_stack(monkeypatch):
    """Non-dry-run behavior is unchanged: the handler must call into the stack."""
    calls: list[list[str]] = []

    def _fake_run(cmd, *args, **kwargs):
        calls.append(list(cmd))

        class _R:
            returncode = 0
            stdout = ""
            stderr = ""

        return _R()

    monkeypatch.setattr(gear0_media.subprocess, "run", _fake_run)
    monkeypatch.setattr(gear0_media.shutil, "which", lambda name: f"/usr/bin/{name}")
    res = gear0_media.gear0_media_execute("volume_up", "volume up", dry_run=False)
    assert res is not None
    assert calls, "non-dry-run volume_up must invoke the audio stack"
    assert any("pactl" in cmd[0] or "amixer" in cmd[0] for cmd in calls)


def test_classify_volume_up_matches():
    """Classify -> execute wiring for the volume handlers used by the router."""
    assert gear0_media.gear0_media_classify("volume up") == "volume_up"
    assert gear0_media.gear0_media_classify("Volume down?") == "volume_down"
