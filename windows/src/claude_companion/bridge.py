"""JS <-> Python bridge supporting both HTTP/SOCKS5 proxies and native VLESS (Xray),
step-by-step onboarding, proxy padlock, trace cleaner, smart update indicator,
and synchronized tunnel/Claude lifecycle."""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from . import APP_NAME, VERSION
from .core.auth_guard import AuthLinkWatcher
from .core.browser import launch_proxy_browser
from .core.claude_code_guard import find_claude_code_binaries
from .core.cleaner import purge_claude_traces
from .core.config import (
    AppConfig,
    load_config,
    mask_proxy_for_lock,
    parse_proxy_string,
    save_config,
)
from .core.diag_log import diag, prompt_save_log_dialog
from .core.firewall import (
    disable_killswitch,
    enable_killswitch,
    find_claude_install_exe,
    get_killswitch_status,
)
from .core.installer import (
    check_claude_update,
    download_and_install_claude,
    get_installed_claude_version,
    is_claude_installed,
)
from .core.launcher import is_claude_running, launch_claude_desktop, stop_running_claude
from .core.notifier import ActiveNotice, NotificationCenter
from .core.process_guard import (
    inspect_claude_processes,
    is_local_proxy_listening,
    list_process_pids,
)
from .core.proxy_server import LocalProxyController, check_proxy_health
from .core.vless_client import (
    XrayVlessController,
    check_vless_health,
    is_vless_uri,
    parse_vless_uri,
)
from .tray import TrayController

UPDATE_CHECK_INTERVAL_SEC = 4 * 3600


class CompanionBridge:
    """API exposed to the minimalist webview UI."""

    def __init__(self) -> None:
        self.cfg: AppConfig = load_config()
        self.proxy_ctrl = LocalProxyController()
        self.vless_ctrl = XrayVlessController()
        self.auth_watcher = AuthLinkWatcher(on_auth_url=self._handle_intercepted_auth_url)
        self.notifier = NotificationCenter()
        self._window: Any = None
        self._tray: Optional[TrayController] = None
        self._last_win_h: int = 524

        self._state: str = self._compute_resting_state()
        self._external_ip: str = ""
        self._latency_ms: int = 0
        self._scheme: str = ""
        self._fw_enabled: bool = False
        self._hosts_shield: bool = False
        self._rules_need_refresh: bool = False
        self._claude_installed: bool = False
        self._installed_version: str = ""
        self._update_available: bool = False
        self._latest_version: str = ""
        self._latest_msix_url: str = ""
        self._notified_update_ver: str = ""
        self._install_pct: int = 0
        self._browser_only_mode: bool = False
        self._lock = threading.Lock()
        self._checking_updates = False
        self._last_update_check_ts: float = 0.0
        self._last_launch_mono: float = 0.0
        self._last_inspect_mono: float = 0.0
        self._verified_pids: set[int] = set()
        self._known_code_cli_pids: set[int] = set()
        self._warned_stray_pids: set[int] = set()
        self._reintercept_times: list[float] = []
        self._stop_monitor = threading.Event()
        self._monitor_thread: Optional[threading.Thread] = None

    def _is_tunnel_running(self) -> bool:
        return self.proxy_ctrl.is_running or self.vless_ctrl.is_running

    def _stop_all_tunnels(self) -> None:
        self.proxy_ctrl.stop()
        self.vless_ctrl.stop()

    def _is_proxy_locked_and_valid(self) -> bool:
        raw = self.cfg.proxy_raw.strip()
        ver = self.cfg.verified_proxy_raw.strip()
        return bool(self.cfg.proxy_locked and raw and ver and raw == ver)

    def _needs_clean_prompt(self) -> bool:
        ver = self.cfg.verified_proxy_raw.strip()
        return bool(ver and self.cfg.clean_choice_done_for_proxy.strip() != ver)

    def _compute_resting_state(self) -> str:
        if not self._is_proxy_locked_and_valid():
            return "need_proxy"
        if self._needs_clean_prompt():
            return "ask_clean"
        return "sleeping"

    def attach(self, window: Any, tray: TrayController) -> None:
        self._window = window
        self._tray = tray
        threading.Thread(target=self._refresh_env_bg, daemon=True).start()
        self._start_monitor()

    def _sync_shield_state(self) -> None:
        self._claude_installed = is_claude_installed()
        self._installed_version = get_installed_claude_version() if self._claude_installed else ""
        st = get_killswitch_status(self.cfg.package_family_name)
        self._fw_enabled = st.enabled and st.hosts_shield
        self._hosts_shield = st.hosts_shield
        self._rules_need_refresh = st.rules_need_refresh
        if self._fw_enabled and st.rules_need_refresh:
            reasons: list[str] = []
            if st.stale_exe_rule:
                reasons.append("новая версия Claude Desktop")
            if st.stale_code_rule:
                reasons.append("новый бинарник Claude Code")
            if st.hosts_outdated:
                reasons.append("расширение hosts-щита")
            reason = ", ".join(reasons) or "обновление правил"
            self.notifier.set_notice(
                ActiveNotice(
                    kind="shield_stale",
                    level="warn",
                    text=f"Щит требует обновления ({reason}) — обнови правила, чтобы закрыть утечки мимо VPN.",
                    primary_label="Обновить щит (UAC)",
                    primary_action="refresh_shield",
                    secondary_label="Позже",
                    secondary_action="dismiss",
                )
            )
        else:
            self.notifier.clear_notice("shield_stale")

    def _refresh_env_bg(self) -> None:
        self._sync_shield_state()
        self._push_state()

    def _check_updates_bg(self) -> None:
        if not self._is_tunnel_running() or not is_claude_installed() or self._checking_updates:
            return
        self._checking_updates = True
        try:
            self._last_update_check_ts = time.monotonic()
            info = check_claude_update(self.cfg.local_port)
            self._installed_version = str(info.get("installed_version") or self._installed_version)
            if info.get("ok"):
                has_upd = bool(info.get("update_available", False))
                latest_v = str(info.get("latest_version") or "")
                dl_url = str(info.get("download_url") or "")
                self._update_available = has_upd
                self._latest_version = latest_v
                self._latest_msix_url = dl_url

                if has_upd and latest_v:
                    if self._notified_update_ver != latest_v:
                        self._notified_update_ver = latest_v
                        self.notifier.record(
                            "warn",
                            f"Доступен Claude {latest_v}",
                            "Автообновление заблокировано ради защиты — обнови кнопкой через туннель",
                        )
                        if self._tray is not None:
                            self._tray.notify(
                                f"Доступен Claude {latest_v}",
                                "Автообновление заблокировано. Открой Companion и нажми «Обновить Claude» для безопасной загрузки через туннель.",
                            )
                    if not self.notifier.is_update_dismissed(latest_v):
                        ver_hint = f" (у тебя {self._installed_version})" if self._installed_version else ""
                        self.notifier.set_notice(
                            ActiveNotice(
                                kind="claude_update",
                                level="warn",
                                text=f"Вышел Claude {latest_v}{ver_hint}! Автообновление заблокировано ради безопасности — обнови вручную через туннель.",
                                primary_label=f"Обновить до {latest_v}",
                                primary_action="update_claude",
                                secondary_label="Позже",
                                secondary_action="dismiss",
                            )
                        )
                else:
                    self._latest_msix_url = ""
                    self.notifier.clear_notice("claude_update")
                self._push_state()
        finally:
            self._checking_updates = False

    def _handle_intercepted_auth_url(self, url: str) -> None:
        if not self._is_tunnel_running():
            return
        try:
            launch_proxy_browser(self.cfg.local_port, url=url)
            self._push_state(message="Ссылка входа открыта в защищённом прокси-браузере")
            if self._tray is not None:
                self._tray.notify(
                    "Вход через прокси",
                    "Скопированная ссылка входа открыта в защищённом прокси-браузере.",
                )
        except Exception:
            pass

    def _snapshot(self, message: str = "", error: str = "") -> dict[str, Any]:
        locked = self._is_proxy_locked_and_valid()
        notif = self.notifier.snapshot()
        return {
            "app_version": VERSION,
            "state": self._state,
            "proxy_raw": self.cfg.proxy_raw,
            "proxy_masked": mask_proxy_for_lock(self.cfg.proxy_raw) if locked else "",
            "proxy_locked": locked,
            "verified_proxy_raw": self.cfg.verified_proxy_raw,
            "local_port": self.cfg.local_port,
            "fw_enabled": self._fw_enabled,
            "hosts_shield": self._hosts_shield,
            "rules_need_refresh": self._rules_need_refresh,
            "claude_installed": self._claude_installed,
            "installed_version": self._installed_version,
            "update_available": self._update_available,
            "latest_version": self._latest_version,
            "install_pct": self._install_pct,
            "external_ip": self._external_ip,
            "latency_ms": self._latency_ms,
            "scheme": self._scheme,
            "is_vless": self.vless_ctrl.is_running,
            "proxy_alive": is_local_proxy_listening(self.cfg.local_port, timeout=0.15)
            if self._is_tunnel_running()
            else False,
            "active_conns": self.proxy_ctrl.active_connections,
            "tunnel_running": self._is_tunnel_running(),
            "notice": notif["notice"],
            "events": notif["events"],
            "message": message,
            "error": error,
        }

    def _push_state(self, message: str = "", error: str = "") -> None:
        payload = self._snapshot(message=message, error=error)
        if self._tray is not None:
            if self._state == "active":
                ip_part = f" ({self._external_ip})" if self._external_ip else ""
                line = f"Claude в сети{ip_part}"
            elif self._state == "claude_closed":
                line = "Claude закрыт — запускай через Companion"
            elif self._state in ("waking", "searching", "installing", "cleaning"):
                line = message or "Подготовка..."
            else:
                line = "Claude спит"
            self._tray.update(
                self._state,
                line,
                has_update=self._update_available,
                update_label=self._latest_version,
            )

        if self._window is not None:
            try:
                js_arg = json.dumps(payload, ensure_ascii=False)
                self._window.evaluate_js(f"window.onBackendState && window.onBackendState({js_arg})")
            except Exception:
                pass

    def _ensure_tunnel_started(self, raw_proxy: str, require_shield_now: bool = True) -> tuple[bool, str]:
        text = raw_proxy.strip()
        is_vless = is_vless_uri(text)

        if is_vless:
            try:
                vprofile = parse_vless_uri(text)
            except ValueError as exc:
                return False, str(exc)
            if not self.vless_ctrl.is_running:
                self._push_state(message="Проверяю VLESS-соединение с сервером...")
                vres = check_vless_health(vprofile)
                if not vres.ok:
                    return False, f"VLESS недоступен: {vres.error}"
                self._external_ip = vres.external_ip
                self._latency_ms = vres.latency_ms
                self._scheme = "VLESS"
        else:
            try:
                upstream = parse_proxy_string(text, default_scheme="auto")
            except ValueError as exc:
                return False, str(exc)
            if not self.proxy_ctrl.is_running:
                self._push_state(message="Проверяю прокси...")
                res = check_proxy_health(upstream)
                if not res.ok:
                    return False, f"Прокси недоступен: {res.error}"
                self._external_ip = res.external_ip
                self._latency_ms = res.latency_ms
                self._scheme = res.scheme.upper()

        if require_shield_now:
            fw = get_killswitch_status(self.cfg.package_family_name)
            self._rules_need_refresh = fw.rules_need_refresh
            if not (fw.enabled and fw.hosts_shield) or fw.rules_need_refresh:
                self._push_state(message="Актуализирую защиту файрвола и hosts-щит (UAC)...")
                ok_fw, msg_fw = enable_killswitch(self.cfg.package_family_name)
                fw = get_killswitch_status(self.cfg.package_family_name)
                self._fw_enabled = fw.enabled and fw.hosts_shield
                self._hosts_shield = fw.hosts_shield
                self._rules_need_refresh = fw.rules_need_refresh
                if not ok_fw or not self._fw_enabled:
                    return False, f"Защита не обновлена: {msg_fw}"
                self.notifier.clear_notice("shield_stale")
                self.notifier.record("ok", "Щит защиты актуален", "Правила Desktop, Claude Code и hosts включены")
            else:
                self._fw_enabled = True
                self._hosts_shield = True

        if not self._is_tunnel_running():
            self._push_state(message="Поднимаю защищённый туннель...")
            try:
                if is_vless:
                    self.vless_ctrl.start(vprofile, self.cfg.local_port)  # type: ignore[possibly-unbound]
                else:
                    self.proxy_ctrl.start(
                        upstream,  # type: ignore[possibly-unbound]
                        self._scheme.lower(),
                        self.cfg.local_port,
                    )
            except Exception as exc:
                return False, f"Порт 127.0.0.1:{self.cfg.local_port} занят: {exc}"

        self.auth_watcher.start()
        threading.Thread(target=self._check_updates_bg, daemon=True).start()
        return True, "OK"

    # --- Methods callable from JavaScript ---

    def get_initial_state(self) -> dict[str, Any]:
        self._claude_installed = is_claude_installed()
        self._installed_version = get_installed_claude_version() if self._claude_installed else ""
        self._state = self._compute_resting_state()
        return self._snapshot()

    def apply_and_lock_proxy(self, proxy_raw: str) -> dict[str, Any]:
        """Step 1: Validate & test proxy OR vless:// URI, lock under padlock."""
        raw = proxy_raw.strip()
        if is_vless_uri(raw):
            try:
                vprofile = parse_vless_uri(raw)
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            vres = check_vless_health(vprofile)
            if not vres.ok:
                return {"ok": False, "error": vres.error}
            self._external_ip = vres.external_ip
            self._latency_ms = vres.latency_ms
            self._scheme = "VLESS"
        else:
            try:
                upstream = parse_proxy_string(raw, default_scheme="auto")
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            res = check_proxy_health(upstream)
            if not res.ok:
                return {"ok": False, "error": res.error}
            self._external_ip = res.external_ip
            self._latency_ms = res.latency_ms
            self._scheme = res.scheme.upper()

        self.cfg.proxy_raw = raw
        self.cfg.verified_proxy_raw = raw
        self.cfg.proxy_locked = True
        save_config(self.cfg)
        self.notifier.record(
            "ok",
            f"Прокси закреплён ({self._scheme})",
            f"{self._external_ip} · {self._latency_ms} мс",
        )

        if self._needs_clean_prompt():
            self._state = "ask_clean"
            msg = f"Закреплён ({self._external_ip}, {self._scheme}). Решим вопрос с чистотой профиля."
        else:
            self._state = "sleeping"
            msg = f"Закреплён: {self._external_ip} ({self._scheme}, {self._latency_ms} мс)"

        self._push_state(message=msg)
        return {
            "ok": True,
            "ip": self._external_ip,
            "scheme": self._scheme,
            "latency_ms": self._latency_ms,
            "snapshot": self._snapshot(message=msg),
        }

    def unlock_proxy(self) -> dict[str, Any]:
        """Unlock field for editing (safely stops Claude + active tunnel if running)."""
        if self._state in ("active", "claude_closed") or self._is_tunnel_running():
            self.auth_watcher.stop()
            stop_running_claude()
            self._stop_all_tunnels()
            self._verified_pids.clear()

        self.cfg.proxy_locked = False
        save_config(self.cfg)
        self._state = "need_proxy"
        self.notifier.record("info", "Замочек снят", "Ожидание нового адреса прокси")
        msg = "Замочек снят — введи прокси или vless:// ссылку и нажми «Применить»"
        self._push_state(message=msg)
        return self._snapshot(message=msg)

    def confirm_clean_choice(self, choice: Any) -> dict[str, Any]:
        """Handle trace clean choice: 'soft' | 'full' | 'skip' (also accepts legacy bool)."""
        ver = self.cfg.verified_proxy_raw.strip()
        if isinstance(choice, bool):
            mode = "soft" if choice else "skip"
        else:
            mode = str(choice or "skip").strip().lower()

        if mode in ("soft", "full"):
            self._state = "cleaning"
            self._install_pct = 8
            start_msg = (
                "Мягкая чистка: убираю хвосты телеметрии, сохраняя чаты и вход..."
                if mode == "soft"
                else "Полный сброс: удаляю Device ID и куки для нового аккаунта..."
            )
            self._push_state(message=start_msg)

            def _on_clean_prog(msg: str, pct: int) -> None:
                self._install_pct = pct
                self._push_state(message=msg)

            removed = purge_claude_traces(
                mode=mode,
                preserve_mcp=True,
                package_family_name=self.cfg.package_family_name,
                on_progress=_on_clean_prog,
            )
            self.cfg.clean_choice_done_for_proxy = ver
            save_config(self.cfg)
            self._claude_installed = is_claude_installed()
            self._state = "cleaned_ready"
            if mode == "soft":
                self.notifier.record(
                    "ok",
                    "Мягкая чистка выполнена",
                    f"Убрано хвостов: {removed} · чаты, сессии и вход сохранены",
                )
                msg = f"Хвосты убраны ({removed}), а все чаты, сессии Code, вход и MCP на месте!"
            else:
                self.notifier.record(
                    "ok",
                    "Полный сброс ID выполнен",
                    f"Удалено объектов: {removed} · готово для нового аккаунта",
                )
                msg = f"Device ID и куки сброшены ({removed}). Локальные чаты и MCP сохранены!"
            self._push_state(message=msg)
            return self._snapshot(message=msg)

        self.cfg.clean_choice_done_for_proxy = ver
        save_config(self.cfg)
        self._state = "sleeping"
        msg = "Очистка пропущена — профиль не тронут. Нажми на Антропика для запуска!"
        self._push_state(message=msg)
        return self._snapshot(message=msg)

    def ask_clean_manually(self) -> dict[str, Any]:
        if not self._is_proxy_locked_and_valid():
            self._state = "need_proxy"
            self._push_state(message="Сначала закрепи прокси или VLESS замочком снизу")
            return self._snapshot(message="Сначала закрепи прокси или VLESS замочком снизу")

        if self._state in ("active", "claude_closed") or self._is_tunnel_running():
            self.auth_watcher.stop()
            stop_running_claude()
            self._stop_all_tunnels()
            self._verified_pids.clear()

        self._state = "ask_clean"
        self._push_state(message="Подтверди очистку старых следов профиля")
        return self._snapshot(message="Подтверди очистку старых следов профиля")

    def toggle_companion(self, proxy_raw: str = "") -> dict[str, Any]:
        with self._lock:
            if self._state in ("waking", "searching", "installing", "cleaning"):
                return self._snapshot(message="Подожди пару секунд...")

            if self._state == "active":
                # Golden-middle rule: putting Anthropic to sleep cleanly closes background Claude FIRST,
                # then shuts down the tunnel so no orphan Claude.exe lingers in Windows tray!
                self.auth_watcher.stop()
                stop_running_claude()
                self._stop_all_tunnels()
                self._verified_pids.clear()
                self._browser_only_mode = False
                self._state = "sleeping"
                self.notifier.clear_notice("unproxied_leak")
                self.notifier.record("info", "Туннель усыплён", "Claude закрыт")
                self._push_state(message="Claude закрыт, туннель усыплён")
                return self._snapshot(message="Claude закрыт, туннель усыплён")

        if not self._is_proxy_locked_and_valid():
            self._state = "need_proxy"
            self._push_state(message="Сначала вставь прокси или VLESS снизу и нажми «Применить»")
            return self._snapshot(message="Сначала вставь прокси или VLESS снизу и нажми «Применить»")

        if self._needs_clean_prompt():
            self._state = "ask_clean"
            self._push_state(message="Сначала выбери сверху: очистить старые следы или оставить")
            return self._snapshot(message="Сначала выбери сверху: очистить старые следы или оставить")

        self._claude_installed = is_claude_installed()
        if not self._claude_installed:
            self._state = "searching"
            self._push_state(message="Ищу Claude Desktop на компьютере...")
            time.sleep(1.85)
            self._state = "missing_claude"
            self._push_state(message="Claude Desktop не установлен на этом ПК")
            return self._snapshot(message="Claude Desktop не установлен на этом ПК")

        self._state = "waking"
        self._push_state(message="Просыпаюсь...")

        ok, err = self._ensure_tunnel_started(self.cfg.verified_proxy_raw.strip(), require_shield_now=True)
        if not ok:
            self._state = "sleeping"
            self._push_state(error=err)
            return self._snapshot(error=err)

        self._push_state(message="Запускаю Claude Desktop...")
        try:
            self._last_launch_mono = time.monotonic()
            launch_claude_desktop(self.cfg.local_port, restart_existing=True)
        except Exception as exc:
            self._stop_all_tunnels()
            self._state = "sleeping"
            self.notifier.record("err", "Ошибка запуска Claude", str(exc))
            self._push_state(error=str(exc))
            return self._snapshot(error=str(exc))

        self._state = "active"
        self._browser_only_mode = False
        self._verified_pids.clear()
        self._warned_stray_pids.clear()
        self.notifier.clear_notice("unproxied_leak")
        self.notifier.record("ok", f"Claude в сети ({self._scheme})", f"IP выхода: {self._external_ip}")
        self._push_state(message=f"Работает через {self._external_ip} ({self._scheme})")
        return self._snapshot(message=f"Работает через {self._external_ip} ({self._scheme})")

    def update_or_install_claude(self) -> dict[str, Any]:
        """Smart 'Обновить Claude' handler: checks version first before downloading 130 MB."""
        if not self._is_proxy_locked_and_valid():
            self._state = "need_proxy"
            self._push_state(message="Сначала закрепи прокси или VLESS снизу")
            return self._snapshot(message="Сначала закрепи прокси или VLESS снизу")

        if is_claude_installed() and not self._update_available:
            # Ensure tunnel is up to check remote version header quickly
            ok, err = self._ensure_tunnel_started(self.cfg.verified_proxy_raw.strip(), require_shield_now=False)
            if not ok:
                self._push_state(error=err)
                return self._snapshot(error=err)

            info = check_claude_update(self.cfg.local_port)
            installed_v = str(info.get("installed_version") or get_installed_claude_version())
            latest_v = str(info.get("latest_version") or "")
            dl_url = str(info.get("download_url") or "")
            self._installed_version = installed_v
            if dl_url:
                self._latest_msix_url = dl_url
            if info.get("ok") and latest_v and not info.get("update_available"):
                self._update_available = False
                self._latest_msix_url = ""
                self.notifier.clear_notice("claude_update")
                if not is_claude_running() and self._state != "active":
                    self._stop_all_tunnels()
                self.notifier.record("ok", "Обновлений нет", f"Установлена актуальная версия {installed_v}")
                msg = f"У тебя уже последняя версия Claude ({installed_v})!"
                self._push_state(message=msg)
                return self._snapshot(message=msg)

        return self.install_and_launch_claude()

    def install_and_launch_claude(self, proxy_raw: str = "") -> dict[str, Any]:
        if not self._is_proxy_locked_and_valid():
            self._state = "need_proxy"
            self._push_state(message="Сначала вставь прокси или VLESS снизу и нажми «Применить»")
            return self._snapshot(message="Сначала вставь прокси или VLESS снизу и нажми «Применить»")

        if self._needs_clean_prompt():
            self._state = "ask_clean"
            self._push_state(message="Сначала ответь на вопрос о чистоте установки")
            return self._snapshot(message="Сначала ответь на вопрос о чистоте установки")

        with self._lock:
            if self._state in ("installing", "waking", "searching", "cleaning"):
                return self._snapshot(message="Уже выполняется...")
            self._state = "installing"
            self._install_pct = 1

        self._push_state(message="Поднимаю защищённый туннель для загрузки...")
        ok, err = self._ensure_tunnel_started(self.cfg.verified_proxy_raw.strip(), require_shield_now=False)
        if not ok:
            self._state = "missing_claude" if not is_claude_installed() else "sleeping"
            self._install_pct = 0
            self._push_state(error=err)
            return self._snapshot(error=err)

        stop_running_claude()

        def _on_prog(msg: str, pct: int) -> None:
            self._install_pct = pct
            self._push_state(message=msg)

        try:
            download_and_install_claude(
                self.cfg.local_port,
                self.cfg.package_family_name,
                on_progress=_on_prog,
                preferred_url=self._latest_msix_url,
            )
        except Exception as exc:
            self._claude_installed = is_claude_installed()
            self._state = "missing_claude" if not self._claude_installed else "sleeping"
            self._install_pct = 0
            err_msg = f"Ошибка установки: {exc}"
            self.notifier.record("err", "Сбой установки Claude", str(exc))
            self._push_state(error=err_msg)
            return self._snapshot(error=err_msg)

        fw = get_killswitch_status(self.cfg.package_family_name)
        self._fw_enabled = fw.enabled and fw.hosts_shield
        self._hosts_shield = fw.hosts_shield
        self._rules_need_refresh = fw.rules_need_refresh
        self._claude_installed = is_claude_installed()
        self._installed_version = get_installed_claude_version() if self._claude_installed else ""
        self._update_available = False
        self._latest_version = ""
        self._latest_msix_url = ""
        self.notifier.clear_notice("claude_update")
        self.notifier.clear_notice("shield_stale")
        self.notifier.reset_update_dismissals()
        self._install_pct = 100
        self._push_state(message="Запускаю обновлённый Claude Desktop...")

        try:
            self._last_launch_mono = time.monotonic()
            launch_claude_desktop(self.cfg.local_port, restart_existing=True)
        except Exception as exc:
            self._state = "sleeping"
            self._push_state(error=str(exc))
            return self._snapshot(error=str(exc))

        self._state = "active"
        self._browser_only_mode = False
        self._verified_pids.clear()
        self._warned_stray_pids.clear()
        self.notifier.record(
            "ok",
            f"Claude обновлён ({self._installed_version or 'latest'})",
            "Загрузка и перенастройка щита прошли через туннель",
        )
        self._push_state(message=f"Работает через {self._external_ip} ({self._scheme})")
        return self._snapshot(message=f"Работает через {self._external_ip} ({self._scheme})")

    def toggle_firewall(self) -> dict[str, Any]:
        if self._fw_enabled:
            ok, msg = disable_killswitch()
        else:
            ok, msg = enable_killswitch(self.cfg.package_family_name)

        fw = get_killswitch_status(self.cfg.package_family_name)
        self._fw_enabled = fw.enabled and fw.hosts_shield
        self._hosts_shield = fw.hosts_shield
        self._rules_need_refresh = fw.rules_need_refresh
        if ok:
            if self._fw_enabled:
                self.notifier.clear_notice("shield_stale")
                self.notifier.record("ok", "Щит включён", "Файрвол и hosts обновлены")
            else:
                self.notifier.record("warn", "Щит временно отключён", "Прямой доступ открыт")
        err = "" if ok else msg
        self._push_state(error=err)
        return self._snapshot(error=err)

    def refresh_shield(self) -> dict[str, Any]:
        """Re-apply Firewall Exe/Svc rules and extended hosts shield for latest Claude path."""
        ok, msg = enable_killswitch(self.cfg.package_family_name)
        fw = get_killswitch_status(self.cfg.package_family_name)
        self._fw_enabled = fw.enabled and fw.hosts_shield
        self._hosts_shield = fw.hosts_shield
        self._rules_need_refresh = fw.rules_need_refresh
        if ok and self._fw_enabled:
            self.notifier.clear_notice("shield_stale")
            self.notifier.record(
                "ok",
                "Щит обновлён",
                "Правила WindowsApps, Claude Code и блокировка фоновых обновлений актуальны",
            )
            self._push_state(message="Щит защиты обновлён под текущую версию Claude")
            return self._snapshot(message="Щит защиты обновлён под текущую версию Claude")
        err = msg if not ok else "Не все правила щита применились"
        self.notifier.record("err", "Ошибка обновления щита", err)
        self._push_state(error=err)
        return self._snapshot(error=err)

    def dismiss_notice(self, kind: str = "") -> dict[str, Any]:
        """Dismiss an active speech bubble notice from the UI."""
        if kind == "claude_update":
            self.notifier.dismiss_update_version(self._latest_version)
        elif kind:
            self.notifier.clear_notice(kind)
        self._push_state()
        return self._snapshot()

    def open_billing_browser(self, proxy_raw: str = "") -> dict[str, Any]:
        if not self._is_proxy_locked_and_valid():
            self._state = "need_proxy"
            self._push_state(message="Сначала закрепи прокси или VLESS замочком снизу")
            return {"ok": False, "error": "Сначала закрепи прокси или VLESS кнопкой «Применить»."}

        if not self._is_tunnel_running():
            ok, err = self._ensure_tunnel_started(self.cfg.verified_proxy_raw.strip(), require_shield_now=False)
            if not ok:
                return {"ok": False, "error": err}

        # Sync visual mascot state: never show "sleeping" while tunnel is actively running!
        if self._state in ("sleeping", "claude_closed"):
            self._browser_only_mode = True
            self._state = "active"
            self.notifier.record("ok", "Туннель открыт для браузера", f"IP выхода: {self._external_ip}")
            self._push_state(message=f"Туннель активен для браузера ({self._external_ip})")

        self.auth_watcher.start()
        try:
            browser_name = launch_proxy_browser(self.cfg.local_port)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

        return {
            "ok": True,
            "browser": browser_name,
            "ip": self._external_ip,
        }

    def _restart_tunnel_after_sleep(self) -> tuple[bool, str]:
        raw = self.cfg.verified_proxy_raw.strip()
        if not raw:
            return False, "Нет сохранённого прокси"
        self._stop_all_tunnels()
        if is_vless_uri(raw):
            try:
                vprofile = parse_vless_uri(raw)
                self.vless_ctrl.start(vprofile, self.cfg.local_port)
                self._scheme = "VLESS"
                return True, "OK"
            except Exception as exc:
                return False, str(exc)
        try:
            upstream = parse_proxy_string(raw, default_scheme="auto")
            self.proxy_ctrl.start(upstream, self._scheme.lower() or "http", self.cfg.local_port)
            return True, "OK"
        except Exception as exc:
            return False, str(exc)

    def _handle_unproxied_claude_while_active(self) -> None:
        now_mono = time.monotonic()
        self._reintercept_times = [t for t in self._reintercept_times if now_mono - t < 45.0]
        if len(self._reintercept_times) >= 2:
            self.notifier.record(
                "err",
                "Повторный запуск без прокси",
                "Сработал лимит автоперезапуска — нажми вручную",
            )
            self.notifier.set_notice(
                ActiveNotice(
                    kind="unproxied_leak",
                    level="err",
                    text="Claude несколько раз перезапустился без прокси! Закрой его и перезапусти кнопкой ниже.",
                    primary_label="Вернуть в туннель",
                    primary_action="wake_claude",
                    secondary_label="Скрыть",
                    secondary_action="dismiss",
                )
            )
            self._push_state()
            return

        self._reintercept_times.append(now_mono)
        self.notifier.record(
            "warn",
            "Перехвачен запуск Claude без прокси",
            "Возвращаю процесс внутрь туннеля",
        )
        if self._tray is not None:
            self._tray.notify(
                "Перехвачен Claude без прокси",
                "Обнаружен запуск мимо туннеля — автоматически перезапускаю через защиту.",
            )

        if not is_local_proxy_listening(self.cfg.local_port):
            self._restart_tunnel_after_sleep()

        try:
            self._last_launch_mono = time.monotonic()
            launch_claude_desktop(self.cfg.local_port, restart_existing=True)
            self._verified_pids.clear()
            self._sync_shield_state()
            self.notifier.set_notice(
                ActiveNotice(
                    kind="tunnel_recovered",
                    level="warn",
                    text="Claude перезапустился без флага прокси (после обновления или ярлыка) — Companion перехватил его и вернул в туннель.",
                    primary_label="Понятно",
                    primary_action="dismiss",
                )
            )
            self._push_state(message=f"Перехвачен и возвращён в {self._external_ip}")
        except Exception as exc:
            self.notifier.record("err", "Не удалось вернуть Claude", str(exc))
            self._push_state(error=f"Ошибка перехвата Claude: {exc}")

    def _start_monitor(self) -> None:
        self._stop_monitor.clear()
        if self._monitor_thread and self._monitor_thread.is_alive():
            return

        def _loop() -> None:
            prev_wall = time.time()
            while not self._stop_monitor.wait(2.0):
                now_wall = time.time()
                woke_from_sleep = (now_wall - prev_wall) > 25.0
                prev_wall = now_wall
                now_mono = time.monotonic()

                if woke_from_sleep and self._is_tunnel_running():
                    self.notifier.record("info", "ПК вышел из сна", "Проверяю целостность туннеля...")
                    self._verified_pids.clear()
                    if not is_local_proxy_listening(self.cfg.local_port):
                        ok_rec, err_rec = self._restart_tunnel_after_sleep()
                        if ok_rec:
                            self.notifier.record("ok", "Туннель восстановлен после сна")
                            self.notifier.set_notice(
                                ActiveNotice(
                                    kind="tunnel_recovered",
                                    level="ok",
                                    text="Компьютер вышел из сна — локальный туннель переподключён и защищает Claude.",
                                    primary_label="Отлично",
                                    primary_action="dismiss",
                                )
                            )
                        else:
                            self.notifier.record("err", "Сбой туннеля после сна", err_rec)
                    threading.Thread(target=self._check_updates_bg, daemon=True).start()

                if self._state == "active":
                    if not self._is_tunnel_running() or not is_local_proxy_listening(self.cfg.local_port):
                        ok_rec, err_rec = self._restart_tunnel_after_sleep()
                        if ok_rec:
                            self.notifier.record("warn", "Локальный туннель перезапущен")
                        else:
                            self.notifier.record("err", "Туннель остановлен", err_rec)
                            self._push_state(error=f"Туннель прервался: {err_rec}")
                            continue

                    pids = list_process_pids("claude.exe")
                    if pids:
                        self._browser_only_mode = False
                    elif not self._browser_only_mode:
                        if (now_mono - self._last_launch_mono) >= 4.0:
                            self._state = "claude_closed"
                            self._verified_pids.clear()
                            self.notifier.record("warn", "Claude полностью закрыт", "Запускай заново через Companion")
                            self._push_state(
                                message="Claude полностью закрыт. Туннель наготове — нажми на меня, чтобы открыть снова."
                            )
                            if self._tray is not None:
                                self._tray.notify(
                                    "Claude Desktop закрыт",
                                    "Запускай Claude только через Claude Companion, чтобы он шёл строго через туннель.",
                                )
                        continue
                    else:
                        if (now_mono - self._last_update_check_ts) >= UPDATE_CHECK_INTERVAL_SEC:
                            threading.Thread(target=self._check_updates_bg, daemon=True).start()
                        continue

                    need_inspect = (not pids.issubset(self._verified_pids)) or (
                        (now_mono - self._last_inspect_mono) >= 15.0
                    )
                    if need_inspect and (now_mono - self._last_launch_mono) >= 4.5:
                        self._last_inspect_mono = now_mono
                        snap = inspect_claude_processes(self.cfg.local_port)
                        cur_code_pids = set(snap.code_cli_pids)
                        if cur_code_pids - self._known_code_cli_pids:
                            self._known_code_cli_pids = cur_code_pids
                            self._sync_shield_state()
                            if self._rules_need_refresh and self._tray is not None:
                                self._tray.notify(
                                    "Обнаружен новый Claude Code",
                                    "Открой Companion и нажми «Обновить щит», чтобы закрыть новый бинарник файрволом.",
                                )
                        else:
                            self._known_code_cli_pids = cur_code_pids

                        if snap.has_unproxied_main:
                            # Double-check after 1.2s so transient MSIX ClaudeDirect handoff PIDs
                            # or short-lived worker startups never trigger false-positive kill loops
                            diag.warn(
                                "MONITOR",
                                f"Подозрение на unproxied main PID={list(snap.unproxied_main_pids)}, перепроверяю через 1.2 сек...",
                            )
                            time.sleep(1.2)
                            snap_recheck = inspect_claude_processes(self.cfg.local_port)
                            if snap_recheck.has_unproxied_main:
                                diag.warn(
                                    "MONITOR",
                                    f"Подтверждён запуск Claude без прокси PID={list(snap_recheck.unproxied_main_pids)} — запускаю перехват",
                                )
                                self._handle_unproxied_claude_while_active()
                            else:
                                diag.ok(
                                    "MONITOR",
                                    "Переходный процесс завершился штатно, перезапуск не требуется",
                                )
                                if snap_recheck.main_pids or snap_recheck.code_cli_pids:
                                    self._verified_pids = set(snap_recheck.all_pids)
                        elif snap.main_pids or snap.code_cli_pids:
                            self._verified_pids = set(pids)

                    if (now_mono - self._last_update_check_ts) >= UPDATE_CHECK_INTERVAL_SEC:
                        threading.Thread(target=self._check_updates_bg, daemon=True).start()
                    else:
                        self._push_state()

                elif self._state in ("sleeping", "claude_closed"):
                    pids = list_process_pids("claude.exe")
                    if not pids:
                        self._known_code_cli_pids.clear()
                        if self._warned_stray_pids:
                            self._warned_stray_pids.clear()
                            self.notifier.clear_notice("unproxied_leak")
                            self._push_state()
                    elif not pids.issubset(self._warned_stray_pids):
                        snap = inspect_claude_processes(self.cfg.local_port)
                        if snap.has_unproxied_main or snap.code_cli_pids:
                            self._warned_stray_pids = set(pids)
                            label_app = "Claude" if snap.has_unproxied_main else "Claude Code"
                            self.notifier.record(
                                "warn",
                                f"{label_app} запущен мимо Companion",
                                "Блокируется щитом без прокси",
                            )
                            self.notifier.set_notice(
                                ActiveNotice(
                                    kind="unproxied_leak",
                                    level="warn",
                                    text=f"{label_app} запущен при выключенном туннеле! Щит блокирует сеть — нажми кнопку ниже, чтобы запустить через защиту.",
                                    primary_label="Запустить через туннель",
                                    primary_action="wake_claude",
                                    secondary_label="Скрыть",
                                    secondary_action="dismiss",
                                )
                            )
                            if self._tray is not None:
                                self._tray.notify(
                                    f"{label_app} открыт без туннеля",
                                    "Сеть заблокирована щитом без VPN. Нажми на Антропика в Companion для запуска через туннель.",
                                )
                            self._push_state()

        self._monitor_thread = threading.Thread(target=_loop, name="CompanionMonitor", daemon=True)
        self._monitor_thread.start()

    # --- Diagnostic Log Viewer & Export API (callable from JS) ---

    def _collect_diagnostic_header(self) -> list[str]:
        """Collect current system, firewall, tunnel, and Claude process snapshot for exported logs."""
        lines: list[str] = [
            f"State:             {self._state}",
            f"Claude Installed:  {self._claude_installed} (version={self._installed_version or 'none'})",
            f"Claude Exe Path:   {find_claude_install_exe() or 'not found'}",
            f"Claude Code Bins:  {list(find_claude_code_binaries())}",
            f"Tunnel Running:    {self._is_tunnel_running()} (scheme={self._scheme or 'none'}, vless={self.vless_ctrl.is_running}, port={self.cfg.local_port})",
            f"Local Port Alive:  {is_local_proxy_listening(self.cfg.local_port, timeout=0.25)}",
            f"Shield Enabled:    fw={self._fw_enabled}, hosts={self._hosts_shield}, needs_refresh={self._rules_need_refresh}",
            f"Proxy Locked:      {self._is_proxy_locked_and_valid()} ({mask_proxy_for_lock(self.cfg.proxy_raw) or 'unset'})",
        ]
        try:
            snap = inspect_claude_processes(self.cfg.local_port)
            lines.append(
                f"Running PIDs:      all={sorted(snap.all_pids)} desktop={list(snap.desktop_pids)} "
                f"main={list(snap.main_pids)} unproxied={list(snap.unproxied_main_pids)} code_cli={list(snap.code_cli_pids)}"
            )
            lines.append(f"Process Exe Paths: {list(snap.exe_paths)}")
        except Exception as exc:
            lines.append(f"Process Snapshot Error: {exc}")

        # Include tail of Claude Desktop's own main.log if available (scrubbing any secrets)
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            for rel_log in (
                Path("Claude") / "logs" / "main.log",
                Path("Claude-Data") / "logs" / "main.log",
                Path("Claude-3p") / "logs" / "main.log",
            ):
                claude_log = Path(local_app) / rel_log
                if claude_log.exists():
                    try:
                        tail = claude_log.read_text(encoding="utf-8", errors="replace").splitlines()[-35:]
                        lines.append(f"--- Tail of %LOCALAPPDATA%\\{rel_log} (last 35 lines) ---")
                        lines.extend(tail)
                    except OSError:
                        pass
        return lines

    def get_diagnostic_logs(self) -> dict[str, Any]:
        """Return recent log lines and path for the in-app Log modal."""
        return {
            "ok": True,
            "path": str(diag.path),
            "text": diag.read_text(max_lines=400),
        }

    def clear_diagnostic_logs(self) -> dict[str, Any]:
        """Clear persistent companion.log and return fresh state."""
        diag.clear()
        return {
            "ok": True,
            "path": str(diag.path),
            "text": diag.read_text(max_lines=400),
        }

    def open_log_file_external(self) -> dict[str, Any]:
        """Open companion.log in Notepad."""
        diag.open_in_explorer()
        return {"ok": True}

    def save_diagnostic_log_file(self) -> dict[str, Any]:
        """Open native Windows 'Save As...' dialog to export a shareable diagnostic .txt file."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        default_name = f"ClaudeCompanion_diag_{stamp}.txt"
        diag.info("EXPORT", "Пользователь запросил выгрузку диагностического файла")
        header_lines = self._collect_diagnostic_header()
        report_text = diag.build_export_report(extra_header_lines=header_lines)
        try:
            saved, out_path = prompt_save_log_dialog(default_name, report_text)
            if not saved:
                return {"ok": False, "cancelled": True}
            diag.ok("EXPORT", f"Диагностический отчёт сохранён: {out_path}")
            return {"ok": True, "path": out_path}
        except Exception as exc:
            diag.exception("EXPORT", "Ошибка сохранения файла лога", exc)
            return {"ok": False, "error": str(exc)}

    def minimize_window(self) -> dict[str, Any]:
        """Minimize frameless 16-Bit Pixel OS window to taskbar."""
        if self._window is not None:
            try:
                self._window.minimize()
            except Exception:
                pass
        return {"ok": True}

    def hide_to_tray(self) -> dict[str, Any]:
        """Hide frameless window to Windows System Tray (same behavior as titlebar X)."""
        if self._window is not None:
            try:
                self._window.hide()
            except Exception:
                pass
        if self._tray is not None:
            try:
                self._tray.notify(
                    APP_NAME,
                    "Свёрнуто в трей. Для полного выхода нажми ПКМ по иконке → Выход.",
                )
            except Exception:
                pass
        return {"ok": True}

    def sync_window_height(self, height_px: int) -> dict[str, Any]:
        """Auto-fit frameless window height to content (e.g. when onboarding bubble appears)."""
        if self._window is not None:
            try:
                target_h = max(490, min(720, int(height_px)))
                if abs(target_h - self._last_win_h) >= 2:
                    self._last_win_h = target_h
                    self._window.resize(408, target_h)
            except Exception:
                pass
        return {"ok": True}

    def shutdown(self) -> None:
        diag.info("SESSION", "Завершение работы Claude Companion")
        self._stop_monitor.set()
        self.auth_watcher.stop()
        stop_running_claude()
        self._stop_all_tunnels()
