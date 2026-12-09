/* Prominent bubble notifications & compact event ticker for Claude Companion. */

(() => {
  const LEVEL_PREFIX = {
    ok: "Готово",
    warn: "Внимание",
    err: "Сбой",
    info: "Инфо",
  };

  /**
   * Render the active speech bubble from either onboarding state or backend notice.
   * @param {object} data
   * @param {object} handlers
   * @returns {boolean} true if a bubble was displayed
   */
  function renderNotificationBubble(data, handlers) {
    const notice = data && data.notice ? data.notice : null;
    if (!notice || !notice.text) {
      handlers.hideBubble();
      return false;
    }

    const resolveAction = (actionName) => {
      if (!actionName) return null;
      if (actionName === "update_claude") return handlers.onUpdateClaude;
      if (actionName === "refresh_shield") return handlers.onRefreshShield;
      if (actionName === "wake_claude") return handlers.onWakeClaude;
      if (actionName === "dismiss") {
        return () => handlers.onDismissNotice(notice.kind);
      }
      return null;
    };

    handlers.showBubble(
      notice.text,
      notice.primary_label || null,
      resolveAction(notice.primary_action),
      notice.secondary_label || null,
      resolveAction(notice.secondary_action),
      notice.level || "info"
    );
    return true;
  }

  /**
   * Render compact latest-event ticker and expandable recent history popover.
   * @param {Array<object>} events
   * @param {object} els
   */
  function renderEventFeed(events, els) {
    const { tickerBtn, tickerDot, tickerText, popoverList, emptyLabel } = els;
    const list = Array.isArray(events) ? events : [];

    if (list.length === 0) {
      tickerDot.className = "ticker-dot is-info";
      tickerText.textContent = emptyLabel || "Событий пока нет — всё спокойно";
      popoverList.innerHTML = `<div class="event-empty">Журнал пока пуст</div>`;
      tickerBtn.title = "Журнал событий Компаньона";
      return;
    }

    const latest = list[0];
    const level = latest.level || "info";
    tickerDot.className = `ticker-dot is-${level}`;
    tickerText.textContent = `${latest.ts} · ${latest.title}`;
    tickerBtn.title = latest.detail || latest.title;

    popoverList.innerHTML = list
      .map((ev) => {
        const evLevel = ev.level || "info";
        const tag = LEVEL_PREFIX[evLevel] || "Инфо";
        const safeTitle = escapeHtml(ev.title || "");
        const safeDetail = ev.detail ? `<div class="event-detail">${escapeHtml(ev.detail)}</div>` : "";
        return `
          <div class="event-row is-${evLevel}">
            <div class="event-head">
              <span class="event-badge">${tag}</span>
              <span class="event-time">${escapeHtml(ev.ts || "")}</span>
              <span class="event-title">${safeTitle}</span>
            </div>
            ${safeDetail}
          </div>
        `;
      })
      .join("");
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  window.CompanionNotifications = {
    renderNotificationBubble,
    renderEventFeed,
  };
})();
