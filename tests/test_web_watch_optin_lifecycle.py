"""Static lifecycle checks for the web-watch opt-in (P4 proposal, points 1-10).

Covers: non-template user-context unit pair, explicit timer→service binding,
preserved schedule, dropped network-online/macubuntu-hw-probe refs,
graphical-session.target, venv-python ExecStart, separate svc_web_watch
opt-in (default OFF, never implied by App Nap), install/teardown wiring, and
stopping an already-running watcher.

Static only: no systemctl, no live services, no network.
"""

from __future__ import annotations

import configparser
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
UNITS = REPO_ROOT / "system" / "systemd"

# Preserved schedule (standing constraint: no change without explicit approval)
SCHEDULE = {
    "OnBootSec": "5min",
    "OnUnitActiveSec": "2h",
    "RandomizedDelaySec": "5min",
    "Persistent": "true",
}


def _unit(name: str) -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    with (UNITS / name).open(encoding="utf-8") as stream:
        parser.read_file(stream)
    return parser


def test_timer_binds_explicit_service_and_preserves_schedule():
    timer = _unit("celina-web-watch.timer")
    assert timer.get("Timer", "Unit") == "celina-web-watch.service"
    for key, expected in SCHEDULE.items():
        assert timer.get("Timer", key) == expected, f"schedule changed: {key}"
    assert timer.get("Install", "WantedBy") == "timers.target"


def test_timer_has_no_network_online_dependency():
    raw = (UNITS / "celina-web-watch.timer").read_text(encoding="utf-8")
    assert "network-online" not in raw
    assert "macubuntu-hw-probe" not in raw


def _active_lines(text: str) -> str:
    """Return text with comment lines removed (comments may name removed refs)."""
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )


def test_service_is_user_context_non_template():
    assert not (UNITS / "celina-web-watch@.service").exists(), (
        "template unit must be replaced by the non-template pair"
    )
    raw = (UNITS / "celina-web-watch.service").read_text(encoding="utf-8")
    assert "%i" not in raw, "user-context unit must not use %i (no instantiation)"
    service = _unit("celina-web-watch.service")
    assert service.get("Unit", "After") == "graphical-session.target"
    active = _active_lines(raw)
    assert "network-online" not in active and "macubuntu-hw-probe" not in active
    assert service.get("Unit", "ConditionACPower") == "true"
    assert service.get("Install", "WantedBy") == "default.target"


def test_service_execstart_uses_venv_python_and_app_copy():
    service = _unit("celina-web-watch.service")
    exec_start = service.get("Service", "ExecStart")
    assert exec_start.endswith("--run-once")
    assert "%h/.local/share/celina/venv/bin/python3" in exec_start
    assert "%h/.local/share/celina/app/celina/tools/web_watch.py" in exec_start
    assert service.get("Service", "Type") == "oneshot"
    assert "PYTHONPATH=%h/.local/share/celina/app" in service.get("Service", "Environment")


def test_installer_gates_web_watch_on_separate_optin_default_off():
    installer = (REPO_ROOT / "apps/macubuntu-center/installer.py").read_text(encoding="utf-8")
    # separate opt-in, default False
    assert 'settings.get("svc_web_watch", False)' in installer
    # App Nap flag must no longer start the web-watch timer
    assert 'settings.get("svc_app_nap"' not in installer
    # teardown stops BOTH units
    assert '"celina-web-watch.timer"' in installer
    assert '"celina-web-watch.service"' in installer


def test_center_declares_web_watch_optin_and_stops_running_watcher():
    main_py = (REPO_ROOT / "apps/macubuntu-center/main.py").read_text(encoding="utf-8")
    assert "self._install_svc_web_watch: bool = False" in main_py
    assert '"svc_web_watch": getattr(self, "_install_svc_web_watch", False)' in main_py
    # UI exposes the opt-in (replaces the mislabeled App Nap checkbox)
    assert '("web_watch"' in main_py
    # emergency pause must stop an already-running watcher, not only the timer
    pause_block = re.search(
        r"def _on_pause_agents.*?(?=\n    def )", main_py, re.S
    )
    assert pause_block, "_on_pause_agents not found"
    assert '"celina-web-watch.service"' in pause_block.group(0)
    assert '"celina-web-watch.timer"' in pause_block.group(0)


def test_install_sh_installs_both_units_without_activating():
    install_sh = (REPO_ROOT / "features/celina/install.sh").read_text(encoding="utf-8")
    assert "for unit in celina-web-watch; do" in install_sh
    assert 'for ext in service timer; do' in install_sh
    # app copy gains celina/tools (web_watch.py lives there, not in celina_pkg)
    assert 'cp -r "${CELINA_DIR}/celina" "${CELINA_APP}/"' in install_sh
    # installed but NOT activated by install.sh (opt-in happens elsewhere);
    # check executable lines only — comments may document the manual opt-in.
    active = _active_lines(install_sh)
    assert "enable --now celina-web-watch" not in active


def test_uninstall_disables_both_units():
    uninstall_sh = (REPO_ROOT / "uninstall.sh").read_text(encoding="utf-8")
    assert "celina-web-watch.service celina-web-watch.timer" in uninstall_sh
    # disable --now stops an already-running watcher/timer and removes units
    assert 'systemctl --user disable --now "$svc"' in uninstall_sh
