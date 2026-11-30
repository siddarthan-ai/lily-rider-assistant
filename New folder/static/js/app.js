/**
 * Main application coordinator: navigation, collapsible sidebar, settings,
 * voice interaction modes, Indian language support, demo partner telemetry & history.
 */
window.LilyApp = (() => {
  const DEFAULT_SETTINGS = {
    platform: "General",
    voiceLang: "en-IN",
    voiceMode: "tap",
    silenceTimeoutMs: 2200,
    defaultExpiryHours: 4,
    riderOnline: true,
  };

  // Explicit simulated demo telemetry (used until real delivery platform APIs are connected)
  const DEMO_SHIFT_TELEMETRY = {
    todayEarningsInr: 840,
    ordersAccepted: 14,
    ordersDelivered: 12,
    ordersCancelled: 1,
    distanceKm: 38.4,
    estimatedFuelInr: 135,
    recentOrders: [
      { id: "ORD-8941", area: "Adyar → Thiruvanmiyur", payout: "₹68", status: "Delivered" },
      { id: "ORD-8937", area: "Velachery → Taramani", payout: "₹82", status: "Delivered" },
      { id: "ORD-8932", area: "Guindy → Saidapet", payout: "₹0", status: "Cancelled (Customer)" },
    ],
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function getSettings() {
    try {
      const stored = JSON.parse(localStorage.getItem("lily_settings") || "{}");
      const parsedSilence = Number(stored.silenceTimeoutMs);
      const isLegacyUnversionedDefault =
        stored.settingsVersion === undefined &&
        stored.silenceTimeoutExplicit !== true &&
        (parsedSilence === 4000 || parsedSilence === 6000);

      let silenceTimeoutMs = DEFAULT_SETTINGS.silenceTimeoutMs;
      if (stored.silenceTimeoutMs !== undefined && Number.isFinite(parsedSilence) && parsedSilence >= 0) {
        silenceTimeoutMs = isLegacyUnversionedDefault ? DEFAULT_SETTINGS.silenceTimeoutMs : parsedSilence;
      }

      return {
        ...DEFAULT_SETTINGS,
        ...stored,
        voiceMode: stored.voiceMode === "hold" ? "hold" : "tap",
        silenceTimeoutMs,
        riderOnline: stored.riderOnline !== false,
      };
    } catch {
      return { ...DEFAULT_SETTINGS };
    }
  }

  function syncRiderDashboardDemo() {
    const settings = getSettings();
    const online = settings.riderOnline !== false;

    const availBtn = document.getElementById("rider-availability-btn");
    const availText = document.getElementById("rider-availability-text");
    if (availBtn && availText) {
      availBtn.classList.toggle("online", online);
      availBtn.classList.toggle("offline", !online);
      availBtn.setAttribute("aria-pressed", online ? "true" : "false");
      availText.textContent = online ? "ONLINE · On Duty" : "OFFLINE · Break";
    }

    const riderPlatformEl = document.getElementById("home-rider-platform");
    if (riderPlatformEl) {
      riderPlatformEl.textContent =
        settings.platform === "General" ? "Delivery Partner" : `${settings.platform} Partner`;
    }

    const net = DEMO_SHIFT_TELEMETRY.todayEarningsInr - DEMO_SHIFT_TELEMETRY.estimatedFuelInr;
    const setEl = (id, text) => {
      const el = document.getElementById(id);
      if (el) el.textContent = text;
    };
    setEl("demo-today-earnings", `₹${DEMO_SHIFT_TELEMETRY.todayEarningsInr}`);
    setEl("demo-net-earnings", `₹${net}`);
    setEl(
      "demo-net-formula",
      `₹${DEMO_SHIFT_TELEMETRY.todayEarningsInr} − ₹${DEMO_SHIFT_TELEMETRY.estimatedFuelInr} fuel`
    );
    setEl("demo-orders-accepted", String(DEMO_SHIFT_TELEMETRY.ordersAccepted));
    setEl("demo-orders-delivered", String(DEMO_SHIFT_TELEMETRY.ordersDelivered));
    setEl("demo-orders-cancelled", String(DEMO_SHIFT_TELEMETRY.ordersCancelled));
    setEl("demo-distance-km", `${DEMO_SHIFT_TELEMETRY.distanceKm} km`);
    setEl("demo-fuel-expense", `₹${DEMO_SHIFT_TELEMETRY.estimatedFuelInr}`);

    const ordersContainer = document.getElementById("demo-recent-orders");
    if (ordersContainer) {
      ordersContainer.innerHTML = DEMO_SHIFT_TELEMETRY.recentOrders
        .map(
          (ord) => `
          <div class="demo-order-row">
            <div>
              <strong>${escapeHtml(ord.id)}</strong>
              <span class="demo-order-meta"> · ${escapeHtml(ord.area)}</span>
            </div>
            <div style="text-align:right; white-space:nowrap;">
              <strong>${escapeHtml(ord.payout)}</strong>
              <span class="demo-order-meta"> · ${escapeHtml(ord.status)}</span>
            </div>
          </div>
        `
        )
        .join("");
    }
  }

  function syncVoiceModeLabels() {
    const settings = getSettings();
    const isHold = settings.voiceMode === "hold";
    document.body.classList.toggle("voice-mode-hold", isHold);
    const modeLabel = isHold ? "Hold to Speak" : "Tap to Speak";

    const modePill = document.getElementById("active-voice-mode-pill");
    if (modePill) modePill.textContent = modeLabel;

    const homeBtn = document.getElementById("home-mic-btn");
    const homeLabel = document.getElementById("home-mic-label");
    const homeCaption = document.getElementById("home-mic-caption");
    if (homeBtn && !homeBtn.classList.contains("recording")) {
      if (homeLabel) homeLabel.textContent = isHold ? "Hold to speak" : "Tap to speak";
      homeBtn.setAttribute(
        "aria-label",
        isHold ? "Press and hold to speak to Voice Assistant" : "Tap to speak to Voice Assistant"
      );
      if (homeCaption) {
        homeCaption.textContent = isHold
          ? "Press and hold microphone while stationary; release to process"
          : "Tap microphone while stationary to speak";
      }
    }

    const custBtn = document.getElementById("customer-mic-btn");
    const custLabel = document.getElementById("customer-mic-label");
    if (custBtn && !custBtn.classList.contains("recording") && custLabel) {
      custLabel.textContent = isHold ? "Hold to Speak Delay" : "Tap to Speak Delay";
      custBtn.setAttribute("aria-label", custLabel.textContent);
    }

    const hazBtn = document.getElementById("hazard-mic-btn");
    const hazLabel = document.getElementById("hazard-mic-label");
    if (hazBtn && !hazBtn.classList.contains("recording") && hazLabel) {
      hazLabel.textContent = isHold ? "Hold to Speak Hazard" : "Speak Hazard Alert";
      hazBtn.setAttribute("aria-label", hazLabel.textContent);
    }

    const silenceWrap = document.getElementById("setting-silence-wrap");
    if (silenceWrap) {
      silenceWrap.classList.toggle("hidden", isHold);
    }
  }

  function saveSettings(partial) {
    const next = { ...getSettings(), ...partial };
    localStorage.setItem("lily_settings", JSON.stringify(next));
    document.getElementById("active-platform-pill").textContent = `Platform: ${next.platform}`;
    syncVoiceModeLabels();
    syncRiderDashboardDemo();
    return next;
  }

  function getPlatform() {
    return getSettings().platform || "General";
  }

  function closeMobileSidebar() {
    const shell = document.getElementById("app-shell");
    const backdrop = document.getElementById("sidebar-backdrop");
    const toggleBtn = document.getElementById("sidebar-toggle-btn");
    if (shell) shell.classList.remove("mobile-sidebar-open");
    if (backdrop) backdrop.classList.add("hidden");
    if (toggleBtn) toggleBtn.setAttribute("aria-expanded", "false");
  }

  function initSidebarToggle() {
    const shell = document.getElementById("app-shell");
    const backdrop = document.getElementById("sidebar-backdrop");
    const toggleBtn = document.getElementById("sidebar-toggle-btn");
    if (!shell || !toggleBtn) return;

    toggleBtn.addEventListener("click", () => {
      const isMobile = window.matchMedia("(max-width: 960px)").matches;
      if (isMobile) {
        const opening = !shell.classList.contains("mobile-sidebar-open");
        shell.classList.toggle("mobile-sidebar-open", opening);
        if (backdrop) backdrop.classList.toggle("hidden", !opening);
        toggleBtn.setAttribute("aria-expanded", opening ? "true" : "false");
      } else {
        const collapsed = shell.classList.toggle("sidebar-collapsed");
        toggleBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      }
    });

    if (backdrop) {
      backdrop.addEventListener("click", closeMobileSidebar);
    }
  }

  function switchView(viewName) {
    document.querySelectorAll(".view").forEach((section) => {
      section.classList.toggle("active", section.id === `view-${viewName}`);
    });
    document.querySelectorAll(".nav-btn, .mobile-nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });

    closeMobileSidebar();

    if (viewName === "hazards") {
      window.LilyHazards.loadHazards();
    } else if (viewName === "map") {
      window.LilyMap.refresh();
    } else if (viewName === "history") {
      refreshHistory();
    } else if (viewName === "notifications") {
      window.LilyNotifications.loadNotifications();
    } else if (viewName === "home") {
      refreshDashboard();
    }
  }

  function renderActivityItems(events) {
    if (!events || events.length === 0) {
      return `<p class="muted empty-pad">No safety or customer update activity yet. Use Voice Assistant above to test a command.</p>`;
    }
    return events
      .map(
        (ev) => `
        <div class="activity-item">
          <div class="activity-top">
            <strong>${escapeHtml(ev.title)}</strong>
            <span class="muted small-text">${escapeHtml(ev.created_at)}</span>
          </div>
          <p class="muted small-text" style="margin:0;">${escapeHtml(ev.summary)}</p>
        </div>
      `
      )
      .join("");
  }

  async function refreshDashboard() {
    try {
      const response = await fetch("/api/dashboard");
      const data = await response.json();
      const simCount = data.total_messages_sent_simulated ?? 0;

      document.getElementById("kpi-active-hazards").textContent = String(
        data.active_hazard_count ?? 0
      );
      const simCountEl = document.getElementById("kpi-simulated-count");
      if (simCountEl) simCountEl.textContent = String(simCount);

      document.getElementById("kpi-simulated-updates").textContent = `${simCount} simulated customer updates`;
      if (window.LilyNotifications) {
        window.LilyNotifications.updateBadge(data.unread_notification_count ?? 0);
      }
      document.getElementById("home-recent-activity").innerHTML = renderActivityItems(
        data.recent_activity || []
      );
    } catch {
      document.getElementById("home-recent-activity").innerHTML =
        `<p class="muted empty-pad">Unable to reach backend API.</p>`;
    }
  }

  async function refreshHistory() {
    const filter = document.getElementById("history-filter").value || "all";
    try {
      const response = await fetch(`/api/history?type=${encodeURIComponent(filter)}`);
      const data = await response.json();
      document.getElementById("history-list").innerHTML = renderActivityItems(data.events || []);
    } catch {
      document.getElementById("history-list").innerHTML =
        `<p class="muted empty-pad">Unable to load activity history.</p>`;
    }
  }

  async function handleHomeVoiceCommand(text) {
    const clean = (text || "").trim();
    if (!clean) return;

    const panel = document.getElementById("home-voice-result");
    const recEl = document.getElementById("home-recognized-text");
    const statusEl = document.getElementById("home-processing-status");
    const respEl = document.getElementById("home-response-text");
    const actionsEl = document.getElementById("home-route-actions");

    document.getElementById("home-text-input").value = clean;
    panel.classList.remove("hidden");
    recEl.textContent = clean;
    statusEl.textContent = "Processing...";
    respEl.textContent = "";
    actionsEl.innerHTML = "";

    try {
      const response = await fetch("/api/voice/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: clean, platform: getPlatform() }),
      });
      const data = await response.json();

      if (!response.ok) {
        statusEl.textContent = "Error";
        respEl.textContent = data.error || "Could not understand command.";
        return;
      }

      if (data.intent === "customer_update") {
        statusEl.textContent = data.needs_clarification
          ? "Customer Update (Clarification needed)"
          : "Customer Update Ready";
        respEl.textContent = data.needs_clarification
          ? data.clarification_question
          : data.generated_message;

        const openBtn = document.createElement("button");
        openBtn.type = "button";
        openBtn.className = "btn btn-cyan btn-sm";
        openBtn.textContent = "Open in Customer Updates";
        openBtn.addEventListener("click", () => {
          switchView("customer");
          window.LilyCustomer.parseCustomerText(clean);
        });
        actionsEl.appendChild(openBtn);
      } else if (data.intent === "hazard_report") {
        statusEl.textContent = `Hazard Detected (${data.hazard_category})`;
        respEl.textContent = `Category: ${data.hazard_category}. Open Road Hazards to attach location and submit.`;

        const openBtn = document.createElement("button");
        openBtn.type = "button";
        openBtn.className = "btn btn-cyan btn-sm";
        openBtn.textContent = "Open in Road Hazards";
        openBtn.addEventListener("click", () => {
          switchView("hazards");
          window.LilyHazards.parseHazardVoice(clean);
        });
        actionsEl.appendChild(openBtn);
      } else {
        statusEl.textContent = "Clarification Needed";
        respEl.textContent = data.clarification_question || "Please repeat clearly while stationary.";
      }
    } catch {
      statusEl.textContent = "Connection error";
      respEl.textContent = "Could not reach LILY backend.";
    }
  }

  function updateLanguageSupportUI(langCode) {
    const noteEl = document.getElementById("setting-lang-support-note");
    if (!noteEl) return;
    const info = window.LilyVoice.getLanguageSupportInfo(langCode);
    noteEl.className = `lang-support-note status-${info.status}`;
    noteEl.textContent = info.message;
  }

  function initHomeAssistant() {
    document.getElementById("home-voice-status").textContent =
      window.LilyVoice.getSupportSummary();

    const availBtn = document.getElementById("rider-availability-btn");
    if (availBtn) {
      availBtn.addEventListener("click", () => {
        const current = getSettings().riderOnline !== false;
        saveSettings({ riderOnline: !current });
      });
    }

    const micBtn = document.getElementById("home-mic-btn");
    const micLabel = document.getElementById("home-mic-label");
    const caption = document.getElementById("home-mic-caption");
    const recordingBar = document.getElementById("home-recording-bar");
    const recTimer = document.getElementById("home-rec-timer");
    const recInterim = document.getElementById("home-rec-interim");
    const stopBtn = document.getElementById("home-stop-btn");

    window.LilyVoice.bindMicButton(micBtn, {
      stopBtnEl: stopBtn,
      onListeningStart: (mode) => {
        if (micLabel) {
          micLabel.textContent = mode === "hold" ? "Release to stop" : "Tap to stop";
        }
        caption.textContent =
          mode === "hold"
            ? "Listening... Keep holding while speaking, release to process"
            : "Listening... Speak naturally (pauses allowed) — tap Stop when finished";
        if (recordingBar) recordingBar.classList.remove("hidden");
        if (recTimer) recTimer.textContent = "00:00 / 00:45";
        if (recInterim) recInterim.textContent = "Listening... speak at your natural pace";
      },
      onInterim: (interimText) => {
        if (recInterim && interimText) {
          recInterim.textContent = interimText;
        }
        const homeInput = document.getElementById("home-text-input");
        if (window.LilyVoice.isListening() && interimText && homeInput) {
          homeInput.value = interimText;
        }
      },
      onTimerTick: (elapsedMs, maxMs) => {
        if (recTimer) {
          recTimer.textContent =
            `${window.LilyVoice.formatDuration(elapsedMs)} / ${window.LilyVoice.formatDuration(maxMs)}`;
        }
      },
      onResult: (transcript) => handleHomeVoiceCommand(transcript),
      onError: (msg) => {
        caption.textContent = msg;
        updateLanguageSupportUI(getSettings().voiceLang);
      },
      onListeningEnd: () => {
        if (recordingBar) recordingBar.classList.add("hidden");
        syncVoiceModeLabels();
      },
    });

    document.getElementById("home-parse-btn").addEventListener("click", () => {
      handleHomeVoiceCommand(document.getElementById("home-text-input").value);
    });

    document.getElementById("home-text-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        handleHomeVoiceCommand(e.target.value);
      }
    });

    document.querySelectorAll(".home-sample-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        handleHomeVoiceCommand(chip.dataset.text || "");
      });
    });
  }

  function initSettings() {
    const settings = getSettings();
    const platformEl = document.getElementById("setting-platform");
    const langEl = document.getElementById("setting-voice-lang");
    const expiryEl = document.getElementById("setting-expiry-hours");
    const modeTapEl = document.getElementById("setting-voice-mode-tap");
    const modeHoldEl = document.getElementById("setting-voice-mode-hold");
    const silenceEl = document.getElementById("setting-silence-timeout");

    const catalog = window.LilyVoice.getLanguageCatalog();
    langEl.innerHTML = catalog
      .map((item) => {
        const suffix = item.browserSupport === "limited" ? " [Browser support limited]" : "";
        return `<option value="${escapeHtml(item.code)}">${escapeHtml(item.label + suffix)}</option>`;
      })
      .join("");

    if (catalog.some((item) => item.code === settings.voiceLang)) {
      langEl.value = settings.voiceLang;
    } else {
      langEl.value = "en-IN";
    }
    updateLanguageSupportUI(langEl.value);

    platformEl.value = settings.platform;
    expiryEl.value = String(settings.defaultExpiryHours);
    if (silenceEl) silenceEl.value = String(settings.silenceTimeoutMs);
    if (modeTapEl && modeHoldEl) {
      modeTapEl.checked = settings.voiceMode !== "hold";
      modeHoldEl.checked = settings.voiceMode === "hold";
    }

    document.getElementById("active-platform-pill").textContent = `Platform: ${settings.platform}`;
    syncVoiceModeLabels();
    syncRiderDashboardDemo();

    platformEl.addEventListener("change", () => saveSettings({ platform: platformEl.value }));
    langEl.addEventListener("change", () => {
      saveSettings({ voiceLang: langEl.value });
      updateLanguageSupportUI(langEl.value);
    });
    expiryEl.addEventListener("change", () =>
      saveSettings({ defaultExpiryHours: Number(expiryEl.value) })
    );

    if (modeTapEl) {
      modeTapEl.addEventListener("change", () => {
        if (modeTapEl.checked) saveSettings({ voiceMode: "tap" });
      });
    }
    if (modeHoldEl) {
      modeHoldEl.addEventListener("change", () => {
        if (modeHoldEl.checked) saveSettings({ voiceMode: "hold" });
      });
    }
    if (silenceEl) {
      silenceEl.addEventListener("change", () => {
        const nextVal = Number(silenceEl.value);
        saveSettings({
          silenceTimeoutMs:
            Number.isFinite(nextVal) && nextVal >= 0 ? nextVal : DEFAULT_SETTINGS.silenceTimeoutMs,
          silenceTimeoutExplicit: true,
          settingsVersion: 2,
        });
      });
    }
  }

  function initNavigation() {
    document.querySelectorAll(".nav-btn, .mobile-nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });
    document.querySelectorAll("[data-goto]").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.goto));
    });
    document.getElementById("history-filter").addEventListener("change", refreshHistory);
    document.getElementById("history-refresh-btn").addEventListener("click", refreshHistory);
  }

  function init() {
    initSidebarToggle();
    initSettings();
    initNavigation();
    initHomeAssistant();
    if (window.LilyNotifications) {
      window.LilyNotifications.init();
    }
    window.LilyCustomer.init();
    window.LilyHazards.init();
    window.LilyMap.init();
    refreshDashboard();
  }

  document.addEventListener("DOMContentLoaded", init);

  return {
    escapeHtml,
    getSettings,
    getPlatform,
    switchView,
    refreshDashboard,
    refreshHistory,
    syncVoiceModeLabels,
  };
})();

