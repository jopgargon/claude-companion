/* Minimalist step-by-step VPN UI controller wired to pywebview Python bridge. */

(() => {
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

  const statusPill = document.getElementById("status-pill");
  const statusPillText = document.getElementById("status-pill-text");
  const heroTitle = document.getElementById("hero-title");
  const heroSubtitle = document.getElementById("hero-subtitle");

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
  const eventWrap = document.getElementById("event-wrap");
  const tickerBtn = document.getElementById("ticker-btn");
  const tickerDot = document.getElementById("ticker-dot");
  const tickerText = document.getElementById("ticker-text");
  const eventPopover = document.getElementById("event-popover");
  const eventList = document.getElementById("event-list");
  const versionBadge = document.getElementById("version-badge");

  let currentState = "need_proxy";
  let lastRenderedMascotState = "";
  let realProxyRaw = "";
  let proxyLocked = false;
  let rulesNeedRefresh = false;
  let fwEnabled = false;
  let primaryActionHandler = null;
  let secondaryActionHandler = null;
  let busy = false;

  function configureBubble(text, primaryLabel, onPrimary, secondaryLabel, onSecondary, level = "info") {
    if (!text) {
      speechBubble.className = "speech-bubble is-hidden";
      return;
    }
    bubbleText.textContent = text;
    speechBubble.className = `speech-bubble is-${level || "info"}`;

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

  function applyState(data) {
    if (!data) return;
    currentState = data.state || "sleeping";

    if (lastRenderedMascotState !== currentState) {
      window.MascotRenderer.render(mascotStage, currentState);
      lastRenderedMascotState = currentState;
    }

    syncLockUi(data);

    // Step-by-step speech bubbles + live backend alert bubbles
    if (currentState === "need_proxy") {
      configureBubble(
        "Погоди! Сначала вставь свой прокси снизу и нажми «Применить»",
        null,
        null,
        null,
        null,
        "warn"
      );
    } else if (currentState === "ask_clean") {
      configureBubble(
        "Чистая установка? Удалим старые следы и ID устройства, чтобы не спалить аккаунт? (MCP сохраню)",
        "Да, очистить следы",
        () => handleCleanChoice(true),
        "Оставить как есть",
        () => handleCleanChoice(false),
        "warn"
      );
    } else if (currentState === "cleaned_ready") {
      configureBubble(
        "Следы зачищены! Теперь всё стерильно — можно устанавливать и запускать.",
        "Поехали!",
        () => triggerMascotClick(),
        null,
        null,
        "ok"
      );
    } else if (currentState === "missing_claude") {
      configureBubble(
        "А Клода на ПК нет! Давай установим.",
        "Скачать и установить через прокси",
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

    // Install OR Clean progress bar
    if (currentState === "installing" || currentState === "cleaning") {
      progressWrap.classList.remove("is-hidden");
      const pct = Math.max(0, Math.min(100, Number(data.install_pct || 0)));
      progressBar.style.width = `${pct}%`;
      progressPct.textContent = `${pct}%`;
    } else {
      progressWrap.classList.add("is-hidden");
    }

    mascotBtn.className = `mascot-ring is-${currentState}`;
    statusPill.className = `status-pill is-${currentState}`;
    heroSubtitle.className = "hero-subtitle";

    if (currentState === "active") {
      if (data.is_vless) {
        statusPillText.textContent = data.proxy_alive ? "VLESS · онлайн" : "VLESS · пауза";
      } else {
        const conns = data.active_conns || 0;
        statusPillText.textContent = `Активен (${conns})`;
      }
      heroTitle.textContent = "Claude в сети";
      heroSubtitle.textContent =
        data.message ||
        (data.external_ip
          ? `Через ${data.external_ip} (${data.scheme || "HTTP"}). Скопируй ссылку входа — откроется в прокси-браузере.`
          : "Защищённый туннель активен. Нажми снова, чтобы усыпить.");
    } else if (currentState === "need_proxy") {
      statusPillText.textContent = "Шаг 1 · Прокси";
      heroTitle.textContent = "Закрепи прокси";
      heroSubtitle.className = "hero-subtitle is-warn";
      heroSubtitle.textContent = "После проверки прокси закроется на замочек от случайных правок.";
    } else if (currentState === "ask_clean") {
      statusPillText.textContent = "Шаг 2 · Профиль";
      heroTitle.textContent = "Чистый старт?";
      heroSubtitle.textContent = "Очистка уберёт старый ID устройства и куки перед входом в аккаунт.";
    } else if (currentState === "cleaning") {
      statusPillText.textContent = "Очистка...";
      heroTitle.textContent = "Выметаю старые следы...";
      heroSubtitle.textContent = data.message || "Удаляю старый Device ID и куки...";
    } else if (currentState === "cleaned_ready") {
      statusPillText.textContent = "Готов к старту";
      heroTitle.textContent = "Профиль чист";
      heroSubtitle.textContent = data.message || "Нажми на Антропика или кнопку выше, чтобы продолжить.";
    } else if (currentState === "searching") {
      statusPillText.textContent = "Поиск...";
      heroTitle.textContent = "Гляжу по сторонам...";
      heroSubtitle.textContent = "Проверяю, установлен ли Claude Desktop на компьютере";
    } else if (currentState === "missing_claude") {
      statusPillText.textContent = "Шаг 3 · Установка";
      heroTitle.textContent = "Claude не найден";
      if (data.error) {
        heroSubtitle.className = "hero-subtitle is-err";
        heroSubtitle.textContent = data.error;
      } else {
        heroSubtitle.textContent = "Скачаем полный офлайн-пакет строго через твой прокси.";
      }
    } else if (currentState === "installing") {
      statusPillText.textContent = "Установка...";
      heroTitle.textContent = "Устанавливаю Claude";
      heroSubtitle.textContent = data.message || "Скачиваю офлайн-пакет через прокси...";
    } else if (currentState === "waking") {
      statusPillText.textContent = "Подключение...";
      heroTitle.textContent = "Просыпаюсь...";
      heroSubtitle.textContent = data.message || "Проверяю прокси и запускаю Claude";
    } else if (currentState === "claude_closed") {
      statusPillText.textContent = "Claude закрыт";
      heroTitle.textContent = "Claude закрыт";
      heroSubtitle.className = "hero-subtitle is-warn";
      heroSubtitle.textContent =
        "Не запускай его из Пуска — нажми на Антропика, чтобы снова открыть безопасно через прокси.";
    } else {
      statusPillText.textContent = "Готов";
      heroTitle.textContent = "Claude спит";
      if (data.error) {
        heroSubtitle.className = "hero-subtitle is-err";
        heroSubtitle.textContent = data.error;
      } else if (data.message) {
        heroSubtitle.textContent = data.message;
      } else {
        heroSubtitle.textContent = "Нажми на Антропика, чтобы включить защиту и запустить Claude";
      }
    }

    fwEnabled = Boolean(data.fw_enabled);
    rulesNeedRefresh = Boolean(data.rules_need_refresh);
    if (fwEnabled && rulesNeedRefresh) {
      fwBtn.className = "fw-link is-off";
      fwText.textContent = "Щит: обновить";
    } else if (fwEnabled) {
      fwBtn.className = "fw-link is-on";
      fwText.textContent = "Щит: вкл";
    } else {
      fwBtn.className = "fw-link is-off";
      fwText.textContent = "Щит: авто";
    }

    if (data.update_available) {
      updateDot.classList.remove("is-hidden");
      reinstallBtn.classList.add("has-update");
      reinstallLabel.textContent = data.latest_version
        ? `Обновить (${data.latest_version})`
        : "Обновить Claude";
    } else {
      updateDot.classList.add("is-hidden");
      reinstallBtn.classList.remove("has-update");
      reinstallLabel.textContent = "Обновить Claude";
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
          ? `Claude ${data.installed_version} · защита готова`
          : "Защита готова",
      });
    }
  }

  window.onBackendState = (data) => {
    applyState(data);
  };

  async function handleCleanChoice(doClean) {
    if (busy || !window.pywebview) return;
    busy = true;
    try {
      const res = await window.pywebview.api.confirm_clean_choice(doClean);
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
      heroSubtitle.className = "hero-subtitle is-err";
      heroSubtitle.textContent = String(err);
    } finally {
      busy = false;
    }
  }

  async function triggerMascotClick() {
    if (busy || !window.pywebview) return;
    busy = true;
    try {
      if (currentState === "need_proxy") {
        lastRenderedMascotState = "";
      }
      const res = await window.pywebview.api.toggle_companion();
      applyState(res);
    } catch (err) {
      heroSubtitle.className = "hero-subtitle is-err";
      heroSubtitle.textContent = String(err);
    } finally {
      busy = false;
    }
  }

  mascotBtn.addEventListener("click", triggerMascotClick);

  applyBtn.addEventListener("click", async () => {
    if (busy || !window.pywebview) return;
    const raw = proxyInput.value.trim();
    if (!raw) {
      proxyFeedback.className = "proxy-feedback is-err";
      proxyFeedback.textContent = "Сначала вставь адрес прокси в поле слева.";
      proxyInput.focus();
      return;
    }

    busy = true;
    applyBtn.disabled = true;
    applyBtnLabel.textContent = "Проверяю...";
    proxyFeedback.className = "proxy-feedback";
    proxyFeedback.textContent = "Проверяю и закрепляю прокси...";

    try {
      const res = await window.pywebview.api.apply_and_lock_proxy(raw);
      if (res.ok) {
        proxyFeedback.className = "proxy-feedback is-ok";
        proxyFeedback.textContent = `Закреплён под замочком: ${res.ip} (${res.scheme}, ${res.latency_ms} мс)`;
        if (res.snapshot) {
          applyState(res.snapshot);
        }
      } else {
        proxyFeedback.className = "proxy-feedback is-err";
        proxyFeedback.textContent = `Ошибка: ${res.error}`;
      }
    } catch (err) {
      proxyFeedback.className = "proxy-feedback is-err";
      proxyFeedback.textContent = String(err);
    } finally {
      busy = false;
      applyBtn.disabled = false;
      applyBtnLabel.textContent = "Применить";
    }
  });

  lockBtn.addEventListener("click", async () => {
    if (busy || !window.pywebview) return;
    busy = true;
    try {
      const res = await window.pywebview.api.unlock_proxy();
      applyState(res);
      proxyFeedback.className = "proxy-feedback";
      proxyFeedback.textContent = "Поле открыто — введи новый прокси и нажми «Применить»";
      proxyInput.focus();
      proxyInput.select();
    } finally {
      busy = false;
    }
  });

  billingBtn.addEventListener("click", async () => {
    if (busy || !window.pywebview) return;
    billingBtn.disabled = true;
    billingBtnLabel.textContent = "Открываю защищённый браузер...";
    proxyFeedback.className = "proxy-feedback";
    proxyFeedback.textContent = "Поднимаю туннель для браузера...";

    try {
      const res = await window.pywebview.api.open_billing_browser();
      if (res.ok) {
        proxyFeedback.className = "proxy-feedback is-ok";
        proxyFeedback.textContent = `Открыт ${res.browser} через ${res.ip || "локальный прокси"}`;
      } else {
        proxyFeedback.className = "proxy-feedback is-err";
        proxyFeedback.textContent = res.error;
      }
    } catch (err) {
      proxyFeedback.className = "proxy-feedback is-err";
      proxyFeedback.textContent = String(err);
    } finally {
      billingBtn.disabled = false;
      billingBtnLabel.textContent = "Аккаунт и подписка (прокси-браузер)";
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
    } finally {
      busy = false;
    }
  });

  async function triggerUpdateClick() {
    if (busy || !window.pywebview) return;
    busy = true;
    reinstallLabel.textContent = "Проверяю...";
    try {
      const res = await window.pywebview.api.update_or_install_claude();
      applyState(res);
    } catch (err) {
      heroSubtitle.className = "hero-subtitle is-err";
      heroSubtitle.textContent = String(err);
    } finally {
      busy = false;
    }
  }

  reinstallBtn.addEventListener("click", triggerUpdateClick);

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
  lastRenderedMascotState = "sleeping";

  window.addEventListener("pywebviewready", async () => {
    try {
      const initial = await window.pywebview.api.get_initial_state();
      applyState(initial);
      if (initial.proxy_locked) {
        proxyFeedback.className = "proxy-feedback is-ok";
        proxyFeedback.textContent = "Прокси закреплён под замочком";
      }
    } catch (err) {
      console.error(err);
    }
  });
})();
