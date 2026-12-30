/* 16-Bit Pixel OS UI controller wired to pywebview Python bridge. */

(() => {
  const shellRoot = document.getElementById("shell-root");
  const winMinBtn = document.getElementById("win-min-btn");
  const winCloseBtn = document.getElementById("win-close-btn");

  const mascotBtn = document.getElementById("mascot-btn");
  const mascotStage = document.getElementById("mascot-stage");
  const speechBubble = document.getElementById("speech-bubble");
  const bubbleText = document.getElementById("bubble-text");
  const bubbleActions = document.getElementById("bubble-actions");
  const bubblePrimaryBtn = document.getElementById("bubble-primary-btn");
  const bubbleSecondaryBtn = document.getElementById("bubble-secondary-btn");

  const progressWrap = document.getElementById("install-progress-wrap");
  const progressBar = document.getElementById("install-progress-bar");
  const progressPct = document.getElementById("install-progress-pct");

  const appVersionTag = document.getElementById("app-version-tag");
  const heroTitle = document.getElementById("hero-title");
  const heroTitleMessage = document.getElementById("hero-title-message");
  const heroTunnelState = document.getElementById("hero-tunnel-state");
  const heroTunnelStateValue = document.getElementById("hero-tunnel-state-value");
  const heroSubtitle = document.getElementById("hero-subtitle");
  const heroAddressLabel = document.getElementById("hero-address-label");
  const heroAddressValue = document.getElementById("hero-address-value");
  const heroLatency = document.getElementById("hero-latency");
  const heroLatencyValue = document.getElementById("hero-latency-value");

  const inputWrap = document.getElementById("input-wrap");
  const proxyInput = document.getElementById("proxy-input");
  const applyBtn = document.getElementById("apply-btn");
  const applyBtnLabel = document.getElementById("apply-btn-label");
  const lockBtn = document.getElementById("lock-btn");
  const proxyFeedback = document.getElementById("proxy-feedback");

  const billingBtn = document.getElementById("billing-btn");
  const billingBtnLabel = document.getElementById("billing-btn-label");
  const fwBtn = document.getElementById("fw-btn");
  const fwText = document.getElementById("fw-text");
  const cleanBtn = document.getElementById("clean-btn");
  const reinstallBtn = document.getElementById("reinstall-btn");
  const reinstallLabel = document.getElementById("reinstall-label");
  const updateDot = document.getElementById("update-dot");
  const logBtn = document.getElementById("log-btn");
  const logModal = document.getElementById("log-modal");
  const logCloseBtn = document.getElementById("log-close-btn");
  const logOutput = document.getElementById("log-output");
  const logStatus = document.getElementById("log-status");
  const logSaveBtn = document.getElementById("log-save-btn");
  const logCopyBtn = document.getElementById("log-copy-btn");
  const logRefreshBtn = document.getElementById("log-refresh-btn");
  const logClearBtn = document.getElementById("log-clear-btn");
  const cleanModal = document.getElementById("clean-modal");
  const cleanCloseBtn = document.getElementById("clean-close-btn");
  const cleanSoftBtn = document.getElementById("clean-soft-btn");
  const cleanFullBtn = document.getElementById("clean-full-btn");
  const cleanSkipBtn = document.getElementById("clean-skip-btn");
  const eventWrap = document.getElementById("event-wrap");
  const tickerBtn = document.getElementById("ticker-btn");
  const tickerDot = document.getElementById("ticker-dot");
  const tickerText = document.getElementById("ticker-text");
  const eventPopover = document.getElementById("event-popover");
  const eventList = document.getElementById("event-list");
  const versionBadge = document.getElementById("version-badge");

  let currentState = "need_proxy";
  let realProxyRaw = "";
  let proxyLocked = false;
  let rulesNeedRefresh = false;
  let fwEnabled = false;
  let primaryActionHandler = null;
  let secondaryActionHandler = null;
  let busy = false;

  /* Custom 16-Bit Frameless Window Controls */
  if (winMinBtn) {
    winMinBtn.addEventListener("click", () => {
      if (window.pywebview && window.pywebview.api) {
        window.pywebview.api.minimize_window();
      }
    });
  }

  if (winCloseBtn) {
    winCloseBtn.addEventListener("click", () => {
      if (window.pywebview && window.pywebview.api) {
        window.pywebview.api.hide_to_tray();
      }
    });
  }

  function requestWindowHeightSync() {
    if (!shellRoot || !window.pywebview || !window.pywebview.api) return;
    requestAnimationFrame(() => {
      const h = Math.ceil(shellRoot.getBoundingClientRect().height);
      if (h > 400) {
        window.pywebview.api.sync_window_height(h);
      }
    });
  }

  function setTunnelText(text, tone = "", stateLabel = "") {
    heroTitle.className = `arc-status-row arc-tunnel-line ${tone}`.trim();
    heroTitleMessage.textContent = text;
    heroTunnelStateValue.textContent = stateLabel;
    heroTunnelState.classList.toggle("is-hidden", !stateLabel);
    requestWindowHeightSync();
  }

  function setConnectionDetails({ label = "IP:", address, latency = "", tone = "" }) {
    heroSubtitle.className = `arc-status-row arc-ip-line ${tone}`.trim();
    heroAddressLabel.textContent = label;
    heroAddressValue.textContent = address;
    heroLatencyValue.textContent = latency;
    heroLatency.classList.toggle("is-hidden", !latency);
  }

  function setFeedback(text, tone = "") {
    if (!text) {
      proxyFeedback.textContent = "";
      proxyFeedback.className = "proxy-feedback is-hidden";
    } else {
      proxyFeedback.textContent = text;
      proxyFeedback.className = tone ? `proxy-feedback is-${tone}` : "proxy-feedback";
    }
    requestWindowHeightSync();
  }

  function configureBubble(text, primaryLabel, onPrimary, secondaryLabel, onSecondary, level = "info") {
    if (!text) {
      speechBubble.className = "speech-bubble px-notched is-hidden";
      return;
    }
    bubbleText.textContent = text;
    speechBubble.className = `speech-bubble px-notched is-${level || "info"}`;

    primaryActionHandler = onPrimary || null;
    secondaryActionHandler = onSecondary || null;

    if (primaryLabel) {
      bubbleActions.classList.remove("is-hidden");
      bubblePrimaryBtn.textContent = primaryLabel;
      bubblePrimaryBtn.classList.remove("is-hidden");
    } else {
      bubbleActions.classList.add("is-hidden");
    }

    if (secondaryLabel) {
      bubbleSecondaryBtn.textContent = secondaryLabel;
      bubbleSecondaryBtn.classList.remove("is-hidden");
    } else {
      bubbleSecondaryBtn.classList.add("is-hidden");
    }
  }

  bubblePrimaryBtn.addEventListener("click", () => {
    if (primaryActionHandler) primaryActionHandler();
  });

  bubbleSecondaryBtn.addEventListener("click", () => {
    if (secondaryActionHandler) secondaryActionHandler();
  });

  function syncLockUi(data) {
    if (typeof data.proxy_raw === "string") {
      realProxyRaw = data.proxy_raw;
    }
    proxyLocked = Boolean(data.proxy_locked);

    if (proxyLocked) {
      proxyInput.readOnly = true;
      proxyInput.value = data.proxy_masked || realProxyRaw;
      proxyInput.classList.add("is-locked");
      proxyInput.classList.remove("needs-attention");
      inputWrap.classList.add("is-locked");
      applyBtn.classList.add("is-hidden");
      lockBtn.classList.remove("is-hidden");
    } else {
      const wasLocked = proxyInput.readOnly;
      proxyInput.readOnly = false;
      proxyInput.classList.remove("is-locked");
      inputWrap.classList.remove("is-locked");
      lockBtn.classList.add("is-hidden");
      applyBtn.classList.remove("is-hidden");

      if (wasLocked || (!proxyInput.matches(":focus") && !proxyInput.value && realProxyRaw)) {
        proxyInput.value = realProxyRaw;
      }

      if (currentState === "need_proxy") {
        proxyInput.classList.add("needs-attention");
        applyBtn.classList.add("needs-attention");
      } else {
        proxyInput.classList.remove("needs-attention");
        applyBtn.classList.remove("needs-attention");
      }
    }
  }

  function formatIpAndLatency(data, state) {
    const ip = (data.external_ip || "").trim();
    const ms = Number(data.latency_ms || 0);
    const latency = ms > 0 ? `${ms} мс` : "";

    if (state === "active") {
      if (ip) {
        return { address: ip, latency: latency || "—", tone: "is-ok" };
      }
      return { label: "Локальный туннель:", address: `127.0.0.1:${data.local_port || 18080}`, tone: "is-ok" };
    }

    if (state === "waking" || state === "installing") {
      if (ip && ms > 0) {
        return { address: ip, latency, tone: "is-info" };
      }
      return { address: "соединение с узлом…", latency: "замер…", tone: "is-info" };
    }

    if (state === "cleaning") {
      return { label: "Локальный профиль:", address: "чаты и вход сохраняются", tone: "is-info" };
    }

    if (state === "need_proxy") {
      return { label: "Маршрут не задан.", address: "Закрепи VLESS или прокси", tone: "is-err" };
    }

    return { address: ip || "не подключён", latency: (ip && latency) || "ожидание" };
  }

  function applyState(data) {
    if (!data) return;
    currentState = data.state || "sleeping";

    if (appVersionTag && data.app_version) {
      appVersionTag.textContent = `[v${data.app_version}]`;
    }

    fwEnabled = Boolean(data.fw_enabled);
    rulesNeedRefresh = Boolean(data.rules_need_refresh);

    window.MascotRenderer.render(mascotStage, currentState, {
      fwEnabled,
      rulesNeedRefresh,
      updateAvailable: Boolean(data.update_available),
    });

    syncLockUi(data);

    // Step-by-step onboarding bubbles + backend notifications
    if (currentState === "need_proxy") {
      configureBubble(
        "Вставь свой прокси или ссылку vless:// снизу и нажми «ПРИМЕНИТЬ»",
        null,
        null,
        null,
        null,
        "warn"
      );
    } else if (currentState === "ask_clean") {
      configureBubble(
        "Выбери режим защиты профиля: мягкая уборка хвостов (чаты и вход сохраняются) или полный сброс ID для нового аккаунта.",
        "Выбрать режим...",
        () => openCleanModal(),
        "Не чистить",
        () => handleCleanChoice("skip"),
        "warn"
      );
    } else if (currentState === "cleaned_ready") {
      configureBubble(
        "Следы зачищены! Теперь всё стерильно — можно запускать.",
        "Поехали!",
        () => triggerMascotClick(),
        null,
        null,
        "ok"
      );
    } else if (currentState === "missing_claude") {
      configureBubble(
        "Claude Desktop не найден на ПК. Скачаем и установим строго через твой туннель!",
        "Скачать и установить",
        () => runInstallFlow(),
        null,
        null,
        "warn"
      );
    } else if (window.CompanionNotifications) {
      window.CompanionNotifications.renderNotificationBubble(data, {
        showBubble: configureBubble,
        hideBubble: () => configureBubble(null),
        onUpdateClaude: () => triggerUpdateClick(),
        onRefreshShield: () => runRefreshShield(),
        onWakeClaude: () => triggerMascotClick(),
        onDismissNotice: (kind) => runDismissNotice(kind),
      });
    } else {
      configureBubble(null);
    }

    // Install OR Clean segmented pixel progress bar
    if (currentState === "installing" || currentState === "cleaning") {
      progressWrap.classList.remove("is-hidden");
      const pct = Math.max(0, Math.min(100, Number(data.install_pct || 0)));
      progressBar.style.width = `${pct}%`;
      progressPct.textContent = `${pct}%`;
    } else {
      progressWrap.classList.add("is-hidden");
    }

    mascotBtn.className = `crt-bezel is-${currentState}`;

    // Tunnel status
    if (currentState === "active") {
      if (data.message && !data.message.startsWith("Работает через ")) {
        setTunnelText(data.message);
      } else {
        const protocol = data.is_vless ? "Reality" : (data.scheme || "HTTP");
        setTunnelText(`Защищённый туннель ${protocol}`, "", "Активен");
      }
    } else if (currentState === "need_proxy") {
      setTunnelText("Прямой выход заблокирован щитом", "is-warn");
    } else if (currentState === "ask_clean") {
      setTunnelText("Проверка чистоты профиля перед стартом", "");
    } else if (currentState === "cleaning") {
      setTunnelText(data.message || "Удаляю хвосты Sentry и старый сетевой кэш", "");
    } else if (currentState === "cleaned_ready") {
      setTunnelText(data.message || "Хвосты убраны — нажми на экран для запуска", "");
    } else if (currentState === "searching") {
      setTunnelText("Проверяю установку Claude Desktop на ПК...", "");
    } else if (currentState === "missing_claude") {
      if (data.error) {
        setTunnelText(data.error, "is-err");
      } else {
        setTunnelText("Готов скачать офлайн-пакет через туннель", "");
      }
    } else if (currentState === "installing") {
      setTunnelText(data.message || "Скачиваю и ставлю Claude через туннель...", "");
    } else if (currentState === "waking") {
      setTunnelText(data.message || "Рукопожатие туннеля и запуск Claude...", "");
    } else if (currentState === "claude_closed") {
      setTunnelText("Не открывай из Пуска — запускай нажатием на экран", "is-warn");
    } else {
      if (data.error) {
        setTunnelText(data.error, "is-err");
      } else if (data.message && !data.message.startsWith("Закреплён:")) {
        setTunnelText(data.message, "");
      } else {
        setTunnelText("Туннель в режиме ожидания запуска", "");
      }
    }

    setConnectionDetails(formatIpAndLatency(data, currentState));

    // Footer 4 tactile keys
    if (fwEnabled && rulesNeedRefresh) {
      fwBtn.className = "arc-key fw-link is-off";
      fwText.textContent = "ЩИТ:!";
    } else if (fwEnabled) {
      fwBtn.className = "arc-key fw-link is-on";
      fwText.textContent = "ЩИТ";
    } else {
      fwBtn.className = "arc-key fw-link is-off";
      fwText.textContent = "ЩИТ:0";
    }

    if (data.update_available) {
      updateDot.classList.remove("is-hidden");
      reinstallBtn.classList.add("has-update");
      reinstallLabel.textContent = "ОБНОВ!";
    } else {
      updateDot.classList.add("is-hidden");
      reinstallBtn.classList.remove("has-update");
      reinstallLabel.textContent = "ОБНОВ";
    }

    if (versionBadge) {
      versionBadge.textContent = data.installed_version ? `Claude ${data.installed_version}` : "";
    }
    if (window.CompanionNotifications) {
      window.CompanionNotifications.renderEventFeed(data.events, {
        tickerBtn,
        tickerDot,
        tickerText,
        popoverList: eventList,
        emptyLabel: data.installed_version
          ? `CLAUDE ${data.installed_version} · УТЕЧЕК: 0`
          : "ЗАЩИТА ГОТОВА · УТЕЧЕК: 0",
      });
    }
  }

  window.onBackendState = (data) => {
    applyState(data);
  };

  function openCleanModal() {
    if (cleanModal) {
      cleanModal.classList.remove("is-hidden");
    }
  }

  function closeCleanModal() {
    if (cleanModal) {
      cleanModal.classList.add("is-hidden");
    }
  }

  async function handleCleanChoice(mode) {
    if (busy || !window.pywebview) return;
    closeCleanModal();
    busy = true;
    try {
      const res = await window.pywebview.api.confirm_clean_choice(mode);
      applyState(res);
    } finally {
      busy = false;
    }
  }

  async function runInstallFlow() {
    if (busy || !window.pywebview) return;
    busy = true;
    try {
      const res = await window.pywebview.api.install_and_launch_claude();
      applyState(res);
    } catch (err) {
      setTunnelText(String(err), "is-err");
    } finally {
      busy = false;
    }
  }

  async function triggerMascotClick() {
    if (busy || !window.pywebview) return;
    busy = true;
    try {
      const res = await window.pywebview.api.toggle_companion();
      applyState(res);
    } catch (err) {
      setTunnelText(String(err), "is-err");
    } finally {
      busy = false;
    }
  }

  mascotBtn.addEventListener("click", triggerMascotClick);

  applyBtn.addEventListener("click", async () => {
    if (busy || !window.pywebview) return;
    const raw = proxyInput.value.trim();
    if (!raw) {
      setFeedback("Сначала вставь адрес прокси или vless:// в поле слева.", "err");
      proxyInput.focus();
      return;
    }

    busy = true;
    applyBtn.disabled = true;
    applyBtnLabel.textContent = "ПРОВЕРКА";
    setFeedback("Проверяю соединение и замеряю задержку...");

    try {
      const res = await window.pywebview.api.apply_and_lock_proxy(raw);
      if (res.ok) {
        setFeedback(`Закреплён: ${res.ip} (${res.scheme}, ${res.latency_ms} мс)`, "ok");
        if (res.snapshot) {
          applyState(res.snapshot);
        }
      } else {
        setFeedback(`Ошибка: ${res.error}`, "err");
      }
    } catch (err) {
      setFeedback(String(err), "err");
    } finally {
      busy = false;
      applyBtn.disabled = false;
      applyBtnLabel.textContent = "ПРИМЕНИТЬ";
    }
  });

  lockBtn.addEventListener("click", async () => {
    if (busy || !window.pywebview) return;
    busy = true;
    try {
      const res = await window.pywebview.api.unlock_proxy();
      applyState(res);
      setFeedback("Поле открыто — введи новый прокси и нажми «ПРИМЕНИТЬ»");
      proxyInput.focus();
      proxyInput.select();
    } finally {
      busy = false;
    }
  });

  billingBtn.addEventListener("click", async () => {
    if (busy || !window.pywebview) return;
    billingBtn.disabled = true;
    billingBtnLabel.textContent = "ЗАПУСК ПРОКСИ-БРАУЗЕРА...";
    setFeedback("Поднимаю туннель для браузера...");

    try {
      const res = await window.pywebview.api.open_billing_browser();
      if (res.ok) {
        setFeedback(`Открыт ${res.browser} через ${res.ip || "локальный туннель"}`, "ok");
      } else {
        setFeedback(res.error, "err");
      }
    } catch (err) {
      setFeedback(String(err), "err");
    } finally {
      billingBtn.disabled = false;
      billingBtnLabel.textContent = "АККАУНТ И ПОДПИСКА (ПРОКСИ-БРАУЗЕР)";
    }
  });

  async function runRefreshShield() {
    if (busy || !window.pywebview) return;
    busy = true;
    try {
      const res = await window.pywebview.api.refresh_shield();
      applyState(res);
    } finally {
      busy = false;
    }
  }

  async function runDismissNotice(kind) {
    if (!window.pywebview) return;
    try {
      const res = await window.pywebview.api.dismiss_notice(kind);
      applyState(res);
    } catch (err) {
      console.error(err);
    }
  }

  fwBtn.addEventListener("click", async () => {
    if (busy || !window.pywebview) return;
    busy = true;
    try {
      const res =
        fwEnabled && rulesNeedRefresh
          ? await window.pywebview.api.refresh_shield()
          : await window.pywebview.api.toggle_firewall();
      applyState(res);
    } finally {
      busy = false;
    }
  });

  cleanBtn.addEventListener("click", async () => {
    if (busy || !window.pywebview) return;
    busy = true;
    try {
      const res = await window.pywebview.api.ask_clean_manually();
      applyState(res);
      if (res && res.state === "ask_clean") {
        openCleanModal();
      }
    } finally {
      busy = false;
    }
  });

  if (cleanModal) {
    cleanSoftBtn.addEventListener("click", () => handleCleanChoice("soft"));
    cleanFullBtn.addEventListener("click", () => handleCleanChoice("full"));
    cleanSkipBtn.addEventListener("click", () => handleCleanChoice("skip"));
    cleanCloseBtn.addEventListener("click", closeCleanModal);
    cleanModal.addEventListener("click", (e) => {
      if (e.target === cleanModal) closeCleanModal();
    });
  }

  async function triggerUpdateClick() {
    if (busy || !window.pywebview) return;
    busy = true;
    reinstallLabel.textContent = "ПРОВЕР...";
    try {
      const res = await window.pywebview.api.update_or_install_claude();
      applyState(res);
    } catch (err) {
      setTunnelText(String(err), "is-err");
    } finally {
      busy = false;
    }
  }

  reinstallBtn.addEventListener("click", triggerUpdateClick);

  async function refreshLogModalContent() {
    if (!window.pywebview || !logOutput) return;
    try {
      const res = await window.pywebview.api.get_diagnostic_logs();
      if (res && res.ok) {
        logOutput.textContent = res.text || "Журнал пока пуст.";
        logOutput.scrollTop = logOutput.scrollHeight;
      }
    } catch (err) {
      logOutput.textContent = "Ошибка чтения журнала: " + String(err);
    }
  }

  if (logBtn && logModal) {
    logBtn.addEventListener("click", async () => {
      logStatus.className = "log-status";
      logStatus.textContent = "";
      logModal.classList.remove("is-hidden");
      await refreshLogModalContent();
    });

    logCloseBtn.addEventListener("click", () => {
      logModal.classList.add("is-hidden");
    });

    logModal.addEventListener("click", (e) => {
      if (e.target === logModal) {
        logModal.classList.add("is-hidden");
      }
    });

    logRefreshBtn.addEventListener("click", async () => {
      await refreshLogModalContent();
      logStatus.className = "log-status is-ok";
      logStatus.textContent = "Журнал обновлён";
    });

    logCopyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(logOutput.textContent || "");
        logStatus.className = "log-status is-ok";
        logStatus.textContent = "Скопировано в буфер обмена!";
      } catch (err) {
        logStatus.className = "log-status is-err";
        logStatus.textContent = "Не удалось скопировать: " + String(err);
      }
    });

    logClearBtn.addEventListener("click", async () => {
      if (!window.pywebview) return;
      try {
        const res = await window.pywebview.api.clear_diagnostic_logs();
        logOutput.textContent = (res && res.text) || "Журнал очищен.";
        logStatus.className = "log-status";
        logStatus.textContent = "Журнал очищен";
      } catch (err) {
        logStatus.className = "log-status is-err";
        logStatus.textContent = String(err);
      }
    });

    logSaveBtn.addEventListener("click", async () => {
      if (!window.pywebview) return;
      logSaveBtn.disabled = true;
      logStatus.className = "log-status";
      logStatus.textContent = "Выбери папку для сохранения диагностического файла...";
      try {
        const res = await window.pywebview.api.save_diagnostic_log_file();
        if (res && res.ok) {
          logStatus.className = "log-status is-ok";
          logStatus.textContent = `Файл сохранён: ${res.path}`;
          await refreshLogModalContent();
        } else if (res && res.cancelled) {
          logStatus.className = "log-status";
          logStatus.textContent = "Сохранение отменено";
        } else {
          logStatus.className = "log-status is-err";
          logStatus.textContent = `Ошибка: ${(res && res.error) || "не удалось сохранить"}`;
        }
      } catch (err) {
        logStatus.className = "log-status is-err";
        logStatus.textContent = String(err);
      } finally {
        logSaveBtn.disabled = false;
      }
    });
  }

  tickerBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    eventPopover.classList.toggle("is-hidden");
  });

  document.addEventListener("click", (e) => {
    if (!eventWrap.contains(e.target)) {
      eventPopover.classList.add("is-hidden");
    }
  });

  window.MascotRenderer.render(mascotStage, "sleeping");

  window.addEventListener("pywebviewready", async () => {
    try {
      const initial = await window.pywebview.api.get_initial_state();
      applyState(initial);
    } catch (err) {
      console.error(err);
    }
  });
})();
