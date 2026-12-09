"""Claude Desktop launcher with forced local proxy."""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

from .firewall import find_claude_install_exe


def _candidate_executables() -> list[Path]:
    candidates: list[Path] = []
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    if local_appdata:
        alias = Path(local_appdata) / "Microsoft" / "WindowsApps" / "claude-desktop.exe"
        if alias.exists():
            candidates.append(alias)

    direct = find_claude_install_exe()
    if direct:
        p = Path(direct)
        if p.exists() and p not in candidates:
            candidates.append(p)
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
    res = subprocess.run(
        ["taskkill.exe", "/F", "/IM", "claude.exe"],
        capture_output=True,
        text=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if res.returncode == 0:
        time.sleep(0.8)
        return True
    return False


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

    for exe in candidates:
        for label, extra_args in flag_sets:
            args = [str(exe), *extra_args]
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
            for _ in range(12):
                time.sleep(0.25)
                if is_claude_running():
                    started = True
                    break
                rc = proc.poll()
                if rc is not None:
                    exited_rc = rc
                    break

            err_file.close()
            if started or is_claude_running():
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
                errors.append(f"{exe.name} ({label}): код {exited_rc}{detail}")
            else:
                errors.append(f"{exe.name} ({label}): процесс не появился{detail}")

    raise RuntimeError("Не удалось запустить Claude Desktop: " + "; ".join(errors))
