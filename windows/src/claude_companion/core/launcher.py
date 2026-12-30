"""Claude Desktop launcher with forced local proxy."""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

from .diag_log import diag
from .firewall import find_claude_install_exe
from .process_guard import inspect_claude_processes


def _candidate_executables() -> list[Path]:
    """Order launch targets with direct MSIX binary FIRST.

    In newer Windows 11 / MSIX builds (Claude 19.x+), launching via the direct
    WindowsApps\\Claude_*\\app\\claude.exe binary runs mediumIL win32 directly,
    preserving --proxy-server=127.0.0.1:<port> and proxy environment variables
    without triggering the AppExecutionAlias / ClaudeDirect two-step repackaging
    handoff that can strip proxy environment or spawn transient unproxied PIDs.
    """
    candidates: list[Path] = []
    direct = find_claude_install_exe()
    if direct:
        p = Path(direct)
        if p.exists():
            candidates.append(p)

    local_appdata = os.environ.get("LOCALAPPDATA", "")
    if local_appdata:
        for rel in (
            Path("Microsoft") / "WindowsApps" / "Claude_pzs8sxrjxfjjc" / "claude-desktop.exe",
            Path("Microsoft") / "WindowsApps" / "claude-desktop.exe",
        ):
            alias = Path(local_appdata) / rel
            if alias.exists() and alias not in candidates:
                candidates.append(alias)
    return candidates


def is_claude_running() -> bool:
    res = subprocess.run(
        ["tasklist.exe", "/FI", "IMAGENAME eq claude.exe", "/NH"],
        capture_output=True,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return "claude.exe" in res.stdout.lower()


def stop_running_claude() -> bool:
    killed_any = False
    for img in ("claude.exe", "cowork-svc.exe", "chrome-native-host.exe"):
        res = subprocess.run(
            ["taskkill.exe", "/F", "/IM", img],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if res.returncode == 0 and img == "claude.exe":
            killed_any = True
    if killed_any:
        time.sleep(0.8)
    return killed_any


def launch_claude_desktop(local_port: int, restart_existing: bool = True) -> Path:
    candidates = _candidate_executables()
    if not candidates:
        raise FileNotFoundError("Claude Desktop не найден на этом ПК.")

    if restart_existing:
        stop_running_claude()

    proxy_url = f"http://127.0.0.1:{local_port}"
    env = os.environ.copy()
    env["HTTP_PROXY"] = proxy_url
    env["HTTPS_PROXY"] = proxy_url
    env["ALL_PROXY"] = proxy_url
    env["http_proxy"] = proxy_url
    env["https_proxy"] = proxy_url
    env["all_proxy"] = proxy_url
    env["NO_PROXY"] = "localhost,127.0.0.1,::1"
    env["no_proxy"] = "localhost,127.0.0.1,::1"
    env.pop("PYTHONHOME", None)

    flag_sets: list[tuple[str, list[str]]] = [
        ("with --proxy-server", [f"--proxy-server={proxy_url}"]),
        ("env-only", []),
    ]

    errors: list[str] = []
    home_dir = str(Path.home())
    diag.info("LAUNCH", f"Кандидаты запуска Claude Desktop: {[str(c) for c in candidates]}")

    for exe in candidates:
        for label, extra_args in flag_sets:
            args = [str(exe), *extra_args]
            diag.info("LAUNCH", f"Пробую запуск: {exe} ({label})", f"args={extra_args}")
            err_file = tempfile.NamedTemporaryFile(
                mode="w+", prefix="claude_launch_", suffix=".log", delete=False, encoding="utf-8", errors="replace"
            )
            err_path = Path(err_file.name)
            try:
                proc = subprocess.Popen(
                    args,
                    env=env,
                    cwd=home_dir,
                    stdout=err_file,
                    stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
                )
            except Exception as exc:
                err_file.close()
                err_path.unlink(missing_ok=True)
                errors.append(f"{exe.name} ({label}): {exc}")
                continue

            started = False
            exited_rc: Optional[int] = None
            for _ in range(18):
                time.sleep(0.3)
                if is_claude_running():
                    # Give Claude 19.x MSIX startup/ClaudeDirect handoff a moment to settle
                    time.sleep(0.9)
                    if is_claude_running():
                        started = True
                        break
                rc = proc.poll()
                if rc is not None and not is_claude_running():
                    # Wait briefly in case MSIX alias / ClaudeDirect handed off to a new PID
                    time.sleep(0.8)
                    if is_claude_running():
                        started = True
                        break
                    exited_rc = rc
                    break

            err_file.close()
            if started or is_claude_running():
                # If --proxy-server was requested, verify it survived MSIX activation;
                # if an alias dropped it, try the next candidate (e.g. direct app\claude.exe).
                if extra_args:
                    snap = inspect_claude_processes(local_port)
                    if snap.has_unproxied_main and exe != candidates[-1]:
                        diag.warn(
                            "LAUNCH",
                            f"{exe.name} сбросил флаг --proxy-server при MSIX активации, пробую следующий бинарник",
                        )
                        stop_running_claude()
                        err_path.unlink(missing_ok=True)
                        errors.append(f"{exe.name} ({label}): MSIX alias сбросил флаг прокси")
                        continue
                diag.ok("LAUNCH", f"Claude Desktop успешно запущен через {exe} ({label})")
                try:
                    err_path.unlink(missing_ok=True)
                except OSError:
                    pass
                return exe

            detail = ""
            try:
                out_text = err_path.read_text(encoding="utf-8", errors="replace").strip()
                if out_text:
                    detail = " | " + out_text.splitlines()[-1][:180]
            except OSError:
                pass
            finally:
                try:
                    err_path.unlink(missing_ok=True)
                except OSError:
                    pass

            if exited_rc is not None:
                msg_err = f"{exe.name} ({label}): код {exited_rc}{detail}"
                diag.warn("LAUNCH", "Попытка запуска завершилась с кодом выхода", msg_err)
                errors.append(msg_err)
            else:
                msg_err = f"{exe.name} ({label}): процесс не появился{detail}"
                diag.warn("LAUNCH", "Процесс Claude не появился после старта", msg_err)
                errors.append(msg_err)

    diag.err("LAUNCH", "Все попытки запуска Claude Desktop исчерпаны", "; ".join(errors))
    raise RuntimeError("Не удалось запустить Claude Desktop: " + "; ".join(errors))
