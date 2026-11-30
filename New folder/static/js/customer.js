/**
 * Module A: Voice-First Customer Updates workflow with two message preparation modes:
 *   - auto_correct (default): grammar/spelling cleanup & polite professional formatting
 *   - original: exact immutable original transcript without rewriting
 */
window.LilyCustomer = (() => {
  const state = {
    original_transcript: "",
    corrected_message: null,
    selected_message_mode: "auto_correct",
    final_message: "",
    parsed: null,
  };

  const els = {
    micBtn: () => document.getElementById("customer-mic-btn"),
    micLabel: () => document.getElementById("customer-mic-label"),
    recIndicator: () => document.getElementById("customer-rec-indicator"),
    textInput: () => document.getElementById("customer-text-input"),
    parseBtn: () => document.getElementById("customer-parse-btn"),
    statusPanel: () => document.getElementById("customer-status-panel"),
    statProc: () => document.getElementById("customer-stat-proc"),
    statLang: () => document.getElementById("customer-stat-lang"),
    statReason: () => document.getElementById("customer-stat-reason"),
    statDelay: () => document.getElementById("customer-stat-delay"),
    procStatus: () => document.getElementById("customer-proc-status"),
    langStatus: () => document.getElementById("customer-lang-status"),
    reasonStatus: () => document.getElementById("customer-reason-status"),
    delayStatus: () => document.getElementById("customer-delay-status"),
    clarificationBox: () => document.getElementById("customer-clarification-box"),
    clarificationText: () => document.getElementById("customer-clarification-text"),
    delayChips: () => document.getElementById("customer-delay-chips"),
    modeAutoBtn: () => document.getElementById("msg-mode-auto-correct"),
    modeOriginalBtn: () => document.getElementById("msg-mode-original"),
    originalBox: () => document.getElementById("customer-original-box"),
    originalTranscriptText: () => document.getElementById("customer-original-transcript"),
    previewLabel: () => document.getElementById("customer-preview-label"),
    generatedMsg: () => document.getElementById("customer-generated-msg"),
    sendBtn: () => document.getElementById("customer-send-btn"),
    clearBtn: () => document.getElementById("customer-clear-btn"),
    receiptBox: () => document.getElementById("customer-send-receipt"),
  };

  function updateStatusChip(chipEl, valueEl, valueText) {
    const clean = (valueText || "").trim();
    const hasValue = Boolean(clean && clean !== "—");
    if (valueEl) valueEl.textContent = clean;
    if (chipEl) chipEl.classList.toggle("hidden", !hasValue);
  }

  function refreshStatusPanelVisibility() {
    const panel = els.statusPanel();
    if (!panel) return;
    const anyVisible = [
      els.statProc(),
      els.statLang(),
      els.statReason(),
      els.statDelay(),
    ].some((chip) => chip && !chip.classList.contains("hidden"));
    panel.classList.toggle("hidden", !anyVisible);
  }

  function setStatus({ proc, lang, reason, delay }) {
    if (proc !== undefined) updateStatusChip(els.statProc(), els.procStatus(), proc);
    if (lang !== undefined) updateStatusChip(els.statLang(), els.langStatus(), lang);
    if (reason !== undefined) updateStatusChip(els.statReason(), els.reasonStatus(), reason);
    if (delay !== undefined) updateStatusChip(els.statDelay(), els.delayStatus(), delay);
    refreshStatusPanelVisibility();
  }

  function syncModeButtonsUI() {
    const isOriginal = state.selected_message_mode === "original";
    const autoBtn = els.modeAutoBtn();
    const origBtn = els.modeOriginalBtn();
    if (autoBtn) {
      autoBtn.classList.toggle("active", !isOriginal);
      autoBtn.setAttribute("aria-checked", !isOriginal ? "true" : "false");
    }
    if (origBtn) {
      origBtn.classList.toggle("active", isOriginal);
      origBtn.setAttribute("aria-checked", isOriginal ? "true" : "false");
    }
    const previewLabel = els.previewLabel();
    if (previewLabel) {
      previewLabel.textContent = isOriginal
        ? "Message Preview (Exact Original Words)"
        : "Message Preview (Auto-correct & Professional)";
    }
    const msgEl = els.generatedMsg();
    if (msgEl) {
      msgEl.readOnly = isOriginal;
    }
  }

  function syncPreviewFromState() {
    syncModeButtonsUI();

    const origBox = els.originalBox();
    const origText = els.originalTranscriptText();
    if (origBox && origText) {
      const hasOrig = Boolean(state.original_transcript && state.original_transcript.trim());
      origBox.classList.toggle("hidden", !hasOrig);
      origText.textContent = state.original_transcript || "";
    }

    if (state.selected_message_mode === "original") {
      state.final_message = state.original_transcript || "";
      els.clarificationBox().classList.add("hidden");
    } else {
      state.final_message = state.corrected_message || "";
    }

    const msgEl = els.generatedMsg();
    if (msgEl) {
      msgEl.value = state.final_message;
    }
    const sendBtn = els.sendBtn();
    if (sendBtn) {
      sendBtn.disabled = !Boolean((state.final_message || "").trim());
    }
  }

  function resetState() {
    state.original_transcript = "";
    state.corrected_message = null;
    state.final_message = "";
    state.parsed = null;
    state.selected_message_mode = "auto_correct";

    els.textInput().value = "";
    setStatus({ proc: "", lang: "", reason: "", delay: "", audio: "" });
    els.clarificationBox().classList.add("hidden");
    els.receiptBox().classList.add("hidden");
    syncPreviewFromState();
  }

  async function selectMessageMode(mode) {
    if (mode !== "auto_correct" && mode !== "original") return;
    if (state.selected_message_mode === mode) return;

    state.selected_message_mode = mode;
    els.receiptBox().classList.add("hidden");

    if (mode === "original") {
      if (state.original_transcript && state.original_transcript.trim()) {
        setStatus({ proc: "Original words selected" });
      }
      syncPreviewFromState();
      return;
    }

    // Switching to auto_correct: use existing corrected_message if already computed,
    // otherwise parse the immutable original_transcript without overwriting it.
    if (state.corrected_message) {
      setStatus({ proc: "Draft ready" });
      syncPreviewFromState();
    } else if (state.original_transcript && state.original_transcript.trim()) {
      await parseCustomerText(state.original_transcript);
    } else {
      syncPreviewFromState();
    }
  }

  async function parseCustomerText(text, overrideDelayMinutes = null) {
    const rawText = typeof text === "string" ? text : "";
    if (!rawText.trim()) {
      const prompt = "I could not hear your message clearly. Please repeat your command while stationary.";
      state.original_transcript = "";
      state.corrected_message = null;
      state.final_message = "";
      state.parsed = null;
      setStatus({ proc: "Please repeat command", lang: "", reason: "", delay: "" });
      els.clarificationBox().classList.remove("hidden");
      els.clarificationText().textContent = prompt;
      if (els.delayChips()) els.delayChips().classList.add("hidden");
      syncPreviewFromState();
      return;
    }

    // Preserve exact original transcript immutably
    state.original_transcript = rawText;
    state.corrected_message = null;
    state.parsed = null;
    els.textInput().value = rawText;
    setStatus({ proc: "Understanding...", lang: "", reason: "", delay: "", audio: "" });
    els.receiptBox().classList.add("hidden");

    const platform = window.LilyApp.getPlatform();
    try {
      const response = await fetch("/api/customer/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: rawText,
          platform,
          delay_minutes: overrideDelayMinutes,
          selected_message_mode: state.selected_message_mode,
        }),
      });
      const data = await response.json();

      if (!response.ok) {
        setStatus({ proc: data.error || "Could not parse command" });
        syncPreviewFromState();
        return;
      }

      state.parsed = data;
      // Keep original_transcript strictly unchanged from backend/input
      state.original_transcript =
        typeof data.original_transcript === "string" ? data.original_transcript : rawText;

      const langMap = {
        en: "English",
        "ta-en": "Tanglish",
        ta: "Tamil",
        hi: "Hindi/Indic",
        te: "Telugu",
        kn: "Kannada",
        ml: "Malayalam",
        bn: "Bengali",
        gu: "Gujarati",
        pa: "Punjabi",
        or: "Odia",
        ur: "Urdu",
      };
      const detectedLang = langMap[data.detected_language] || data.detected_language || "";
      const extractedReason = data.reason || "";
      const extractedDelay = data.delay_minutes ? `${data.delay_minutes} min` : "";

      if (state.selected_message_mode === "original") {
        setStatus({
          proc: "Original words ready",
          lang: detectedLang,
          reason: "",
          delay: "",
          audio: "",
        });
        syncPreviewFromState();
        return;
      }

      if (data.intent === "hazard_report") {
        setStatus({ proc: "Road hazard detected", lang: detectedLang, reason: "", delay: "" });
        els.clarificationBox().classList.remove("hidden");
        if (els.delayChips()) els.delayChips().classList.add("hidden");
        els.clarificationText().textContent =
          data.spoken_prompt || "This sounds like a road hazard alert. Switch to Road Hazards to report it.";
        state.corrected_message = null;
        syncPreviewFromState();
        return;
      }

      const drafted = data.corrected_message || data.generated_message || null;
      if (data.needs_clarification || !drafted) {
        const hasSuggestedDelays =
          Array.isArray(data.suggested_delays) && data.suggested_delays.length > 0;
        const promptText =
          data.clarification_question || "How many minutes should I tell the customer?";
        setStatus({
          proc: hasSuggestedDelays ? "Clarification needed" : "Please repeat",
          lang: detectedLang,
          reason: extractedReason,
          delay: "",
        });
        els.clarificationBox().classList.remove("hidden");
        if (els.delayChips()) {
          els.delayChips().classList.toggle("hidden", !hasSuggestedDelays);
        }
        els.clarificationText().textContent = promptText;
        state.corrected_message = null;
        syncPreviewFromState();
        return;
      }

      els.clarificationBox().classList.add("hidden");
      if (els.delayChips()) els.delayChips().classList.remove("hidden");
      state.corrected_message = drafted;
      setStatus({
        proc: "Draft ready",
        lang: detectedLang,
        reason: extractedReason,
        delay: extractedDelay,
        audio: "",
      });
      syncPreviewFromState();
    } catch {
      setStatus({ proc: "Network error while parsing" });
    }
  }

  async function sendConfirmedMessage() {
    const previewValue = els.generatedMsg().value;
    const messageToSend =
      state.selected_message_mode === "original" ? state.original_transcript : previewValue.trim();
    if (!messageToSend || !messageToSend.trim()) return;

    state.final_message = messageToSend;
    els.sendBtn().disabled = true;
    setStatus({ proc: "Simulating delivery..." });

    try {
      const response = await fetch("/api/customer/send", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          raw_command: state.original_transcript || messageToSend,
          original_transcript: state.original_transcript || messageToSend,
          corrected_message: state.corrected_message,
          selected_message_mode: state.selected_message_mode,
          final_message: messageToSend,
          generated_message: messageToSend,
          delay_minutes: state.parsed?.delay_minutes || null,
          reason: state.parsed?.reason || null,
          detected_language: state.parsed?.detected_language || "en",
          rider_platform: window.LilyApp.getPlatform(),
          user_confirmed: true,
        }),
      });
      const data = await response.json();

      if (!response.ok) {
        setStatus({ proc: data.error || "Send failed" });
        els.sendBtn().disabled = false;
        return;
      }

      setStatus({ proc: "Simulated delivery recorded" });
      els.receiptBox().classList.remove("hidden");
      els.receiptBox().innerHTML = `
        <strong>Simulated Delivery Complete (${window.LilyApp.escapeHtml(data.id)} · ${window.LilyApp.escapeHtml(data.selected_message_mode)})</strong><br/>
        <span>${window.LilyApp.escapeHtml(data.provider_note)}</span>
      `;

      window.LilyApp.refreshDashboard();
      window.LilyApp.refreshHistory();
    } catch {
      setStatus({ proc: "Failed to reach backend" });
      els.sendBtn().disabled = false;
    }
  }

  function init() {
    syncModeButtonsUI();

    const autoBtn = els.modeAutoBtn();
    const origBtn = els.modeOriginalBtn();
    if (autoBtn) {
      autoBtn.addEventListener("click", () => selectMessageMode("auto_correct"));
    }
    if (origBtn) {
      origBtn.addEventListener("click", () => selectMessageMode("original"));
    }

    window.LilyVoice.bindMicButton(els.micBtn(), {
      onListeningStart: (mode) => {
        els.micLabel().textContent = mode === "hold" ? "Release to stop" : "Listening... Tap to stop";
        els.recIndicator().textContent =
          mode === "hold"
            ? "Recording... Release button when finished"
            : "Recording (speak clearly while stationary)...";
        els.recIndicator().classList.add("active");
      },
      onInterim: (interimText) => {
        if (window.LilyVoice.isListening() && interimText && els.textInput()) {
          els.textInput().value = interimText;
        }
      },
      onResult: (transcript) => {
        parseCustomerText(transcript);
      },
      onError: (msg) => {
        setStatus({ proc: msg });
        els.clarificationBox().classList.remove("hidden");
        if (els.delayChips()) els.delayChips().classList.add("hidden");
        els.clarificationText().textContent = msg;
      },
      onListeningEnd: () => {
        els.recIndicator().textContent = "Idle — Ready when stationary";
        els.recIndicator().classList.remove("active");
        window.LilyApp.syncVoiceModeLabels();
      },
    });

    els.parseBtn().addEventListener("click", () => {
      parseCustomerText(els.textInput().value);
    });

    els.textInput().addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        parseCustomerText(els.textInput().value);
      }
    });

    document.querySelectorAll(".customer-sample-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        parseCustomerText(btn.dataset.text || "");
      });
    });

    document.querySelectorAll(".delay-quick-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mins = Number(btn.dataset.minutes);
        parseCustomerText(state.original_transcript || els.textInput().value || "Customer update delayed", mins);
      });
    });

    els.generatedMsg().addEventListener("input", () => {
      if (state.selected_message_mode === "auto_correct") {
        state.corrected_message = els.generatedMsg().value;
        state.final_message = els.generatedMsg().value;
      }
      els.sendBtn().disabled = els.generatedMsg().value.trim().length === 0;
    });

    els.sendBtn().addEventListener("click", sendConfirmedMessage);
    els.clearBtn().addEventListener("click", resetState);
  }

  return {
    init,
    parseCustomerText,
    selectMessageMode,
    sendConfirmedMessage,
    getState: () => ({ ...state }),
  };
})();
