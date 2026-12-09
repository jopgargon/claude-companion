"""Claude.app launcher on macOS with forced local proxy and Claude Code env propagation."""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

from .firewall import find_claude_install_exe
from .process_guard import inspect_claude_processes, list_process_pids


def is_claude_running() -> bool:
    return bool(list_process_pids())


def stop_running_claude() -> bool:
    """Gracefully then forcefully terminate Claude.app and Claude Code CLI processes."""
    pids = list_process_pids()
    if not pids:
        return False
    subprocess.run(["/usr/bin/pkill", "-TERM", "-f", "Claude.app/Contents/MacOS/Claude"], capture_output=True)
    subprocess.run(["/usr/bin/pkill", "-TERM", "-x", "claude"], capture_output=True)
    time.sleep(0.6)
    remaining = list_process_pids()
    if remaining:
        for pid in remaining:
            try:
                os.kill(pid, 9)
            except OSError:
                pass
        time.sleep(0.3)
    return True


def launch_claude_desktop(local_port: int, restart_existing: bool = True) -> Path:
    exe_str = find_claude_install_exe()
    if not exe_str:
        raise FileNotFoundError("Claude.app не найден в /Applications.")
    exe = Path(exe_str)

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

    args = [str(exe), f"--proxy-server={proxy_url}"]
    err_file = tempfile.NamedTemporaryFile(
        mode="w+", prefix="claude_mac_launch_", suffix=".log", delete=False, encoding="utf-8", errors="replace"
    )
    err_path = Path(err_file.name)
    try:
        proc = subprocess.Popen(
            args,
            env=env,
            cwd=str(Path.home()),
            stdout=err_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    except Exception as exc:
        err_file.close()
        err_path.unlink(missing_ok=True)
        raise RuntimeError(f"Не удалось запустить Claude.app: {exc}") from exc

    started = False
    exited_rc: Optional[int] = None
    for _ in range(16):
        time.sleep(0.25)
        snap = inspect_claude_processes(local_port)
        if snap.desktop_pids:
            started = True
            break
        rc = proc.poll()
        if rc is not None:
            exited_rc = rc
            break

    err_file.close()
    if started or inspect_claude_processes(local_port).desktop_pids:
        err_path.unlink(missing_ok=True)
        return exe

    detail = ""
    try:
        out_text = err_path.read_text(encoding="utf-8", errors="replace").strip()
        if out_text:
            detail = " | " + out_text.splitlines()[-1][:180]
    except OSError:
        pass
    finally:
        err_path.unlink(missing_ok=True)

    raise RuntimeError(f"Claude.app не запустился (код {exited_rc}){detail}")
