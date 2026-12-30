"""Structured notification center, visible alert notices, and event history."""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Optional

from .diag_log import diag


@dataclass(frozen=True)
class CompanionEvent:
    """Single user-facing status or security event entry."""

    ts: str
    level: str  # "info" | "ok" | "warn" | "err"
    title: str
    detail: str = ""


@dataclass(frozen=True)
class ActiveNotice:
    """Prominent actionable speech-bubble notice for the Companion UI."""

    kind: str
    level: str  # "info" | "ok" | "warn" | "err"
    text: str
    primary_label: str = ""
    primary_action: str = ""  # "update_claude" | "refresh_shield" | "wake_claude" | "dismiss"
    secondary_label: str = ""
    secondary_action: str = ""


class NotificationCenter:
    """Thread-safe holder for actionable UI notices and recent status events."""

    def __init__(self, max_events: int = 12) -> None:
        self._lock = threading.Lock()
        self._events: deque[CompanionEvent] = deque(maxlen=max_events)
        self._notices: dict[str, ActiveNotice] = {}
        self._dismissed_update_versions: set[str] = set()

    def record(self, level: str, title: str, detail: str = "") -> CompanionEvent:
        """Append a timestamped event to the in-memory activity log and persistent companion.log."""
        ev = CompanionEvent(
            ts=datetime.now().strftime("%H:%M:%S"),
            level=level,
            title=title,
            detail=detail,
        )
        with self._lock:
            self._events.appendleft(ev)
        diag.log(level, "EVENT", title, detail)
        return ev

    def set_notice(self, notice: ActiveNotice) -> None:
        """Register or replace an active notice keyed by notice.kind."""
        with self._lock:
            self._notices[notice.kind] = notice

    def clear_notice(self, kind: str) -> None:
        """Remove an active notice by kind if present."""
        with self._lock:
            self._notices.pop(kind, None)

    def dismiss_update_version(self, version: str) -> None:
        """Remember that the user snoozed the update bubble for a specific version."""
        with self._lock:
            if version:
                self._dismissed_update_versions.add(version)
            self._notices.pop("claude_update", None)

    def is_update_dismissed(self, version: str) -> bool:
        with self._lock:
            return bool(version and version in self._dismissed_update_versions)

    def reset_update_dismissals(self) -> None:
        with self._lock:
            self._dismissed_update_versions.clear()

    def snapshot(self) -> dict[str, Any]:
        """Serialize highest-priority notice and recent events for the UI bridge."""
        priority = (
            "unproxied_leak",
            "shield_stale",
            "claude_update",
            "tunnel_recovered",
            "info_status",
        )
        with self._lock:
            chosen: Optional[ActiveNotice] = None
            for key in priority:
                if key in self._notices:
                    chosen = self._notices[key]
                    break
            if chosen is None and self._notices:
                chosen = next(iter(self._notices.values()))

            return {
                "notice": asdict(chosen) if chosen is not None else None,
                "events": [asdict(ev) for ev in list(self._events)[:6]],
            }
