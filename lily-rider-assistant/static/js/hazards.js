/**
 * Module B: Community Road Hazard Reporting, Compact Cards, Confirmation & Expiry.
 */
window.LilyHazards = (() => {
  const els = {
    micBtn: () => document.getElementById("hazard-mic-btn"),
    micLabel: () => document.getElementById("hazard-mic-label"),
    recIndicator: () => document.getElementById("hazard-rec-indicator"),
    voiceText: () => document.getElementById("hazard-voice-text"),
    parseBtn: () => document.getElementById("hazard-parse-btn"),
    form: () => document.getElementById("hazard-form"),
    category: () => document.getElementById("hazard-category"),
    description: () => document.getElementById("hazard-description"),
    gpsBtn: () => document.getElementById("hazard-gps-btn"),
    gpsStatus: () => document.getElementById("hazard-gps-status"),
    lat: () => document.getElementById("hazard-lat"),
    lng: () => document.getElementById("hazard-lng"),
    landmark: () => document.getElementById("hazard-landmark"),
    expiry: () => document.getElementById("hazard-expiry"),
    feedback: () => document.getElementById("hazard-submit-feedback"),
    list: () => document.getElementById("hazards-list"),
    filterCategory: () => document.getElementById("hazard-filter-category"),
    showExpired: () => document.getElementById("hazard-show-expired"),
    refreshBtn: () => document.getElementById("hazards-refresh-btn"),
  };

  function showFeedback(message, isError = false) {
    const box = els.feedback();
    box.className = `alert-box ${isError ? "alert-error" : "alert-success"}`;
    box.textContent = message;
    box.classList.remove("hidden");
  }

  async function parseHazardVoice(text) {
    const clean = (text || "").trim();
    if (!clean) return;
    els.voiceText().value = clean;

    try {
      const response = await fetch("/api/hazards/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: clean }),
      });
      const data = await response.json();
      if (!response.ok) return;

      if (data.hazard_category) {
        els.category().value = data.hazard_category;
      }
      els.description().value = data.description || clean;
      if (data.extracted_landmark && !els.landmark().value.trim()) {
        els.landmark().value = data.extracted_landmark;
      }
    } catch {
      els.description().value = clean;
    }
  }

  function captureGps() {
    if (!navigator.geolocation) {
      els.gpsStatus().textContent =
        "Geolocation is not supported by this browser. Enter a landmark below instead.";
      return;
    }

    els.gpsStatus().textContent = "Requesting browser location...";
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const lat = pos.coords.latitude.toFixed(6);
        const lng = pos.coords.longitude.toFixed(6);
        els.lat().value = lat;
        els.lng().value = lng;
        els.gpsStatus().textContent = `GPS captured: ${lat}, ${lng}`;
        if (window.LilyNotifications) {
          window.LilyNotifications.setLastRiderCoords(lat, lng);
          window.LilyNotifications.syncNearbyHazards({ lat, lng });
        }
      },
      (err) => {
        els.lat().value = "";
        els.lng().value = "";
        const msg =
          err.code === 1
            ? "Location permission denied. No GPS coordinates saved — please enter a landmark."
            : "Could not obtain GPS signal. Please enter a landmark manually.";
        els.gpsStatus().textContent = msg;
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  async function confirmHazard(hazardId) {
    try {
      const response = await fetch(`/api/hazards/${encodeURIComponent(hazardId)}/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          confirmed_by: `${window.LilyApp.getPlatform()} Rider`,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        alert(data.error || "Unable to confirm hazard.");
        return;
      }
      await loadHazards();
      window.LilyMap.refresh();
      window.LilyApp.refreshDashboard();
      window.LilyApp.refreshHistory();
    } catch {
      alert("Network error while confirming hazard.");
    }
  }

  function renderHazardCard(item) {
    const esc = window.LilyApp.escapeHtml;
    const isExpired = item.status === "expired";
    const badgeClass = isExpired
      ? "badge-expired"
      : item.confirmation_count > 1
      ? "badge-corroborated"
      : "badge-warn";

    const expiryText = isExpired
      ? "Expired"
      : `${item.remaining_minutes}m left`;

    const distText =
      typeof item.distance_km === "number" ? `<span>${item.distance_km} km</span>` : "";

    return `
      <article class="hazard-item">
        <div class="hazard-item-top">
          <span class="hazard-category-title">${esc(item.category)}</span>
          <span class="badge ${badgeClass}">${esc(item.verification_label)}</span>
        </div>
        <p class="hazard-desc">${esc(item.description)}</p>
        <div class="hazard-footer-row">
          <div class="hazard-meta">
            <span>${esc(item.location_summary)}</span>
            ${distText}
            <span>${esc(expiryText)}</span>
            <span>${item.confirmation_count} report${item.confirmation_count === 1 ? "" : "s"}</span>
          </div>
          ${
            !isExpired
              ? `<button class="btn btn-secondary btn-sm confirm-hazard-btn" data-id="${esc(item.id)}" type="button">
                   Confirm (${item.confirmation_count})
                 </button>`
              : ""
          }
        </div>
      </article>
    `;
  }

  async function loadHazards() {
    const category = els.filterCategory().value;
    const includeExpired = els.showExpired().checked;
    const params = new URLSearchParams({
      include_expired: includeExpired ? "true" : "false",
    });
    if (category && category !== "all") {
      params.set("category", category);
    }

    try {
      const response = await fetch(`/api/hazards?${params.toString()}`);
      const data = await response.json();
      const hazards = data.hazards || [];
      if (hazards.length === 0) {
        els.list().innerHTML = `<p class="muted small-text">No ${includeExpired ? "" : "active "}road hazards reported yet.</p>`;
        return;
      }
      els.list().innerHTML = hazards.map(renderHazardCard).join("");
      els.list()
        .querySelectorAll(".confirm-hazard-btn")
        .forEach((btn) => {
          btn.addEventListener("click", () => confirmHazard(btn.dataset.id));
        });
    } catch {
      els.list().innerHTML = `<p class="muted small-text">Could not load hazards.</p>`;
    }
  }

  async function submitHazard(event) {
    event.preventDefault();
    els.feedback().classList.add("hidden");

    const latVal = els.lat().value.trim();
    const lngVal = els.lng().value.trim();
    const landmarkVal = els.landmark().value.trim();

    if ((!latVal || !lngVal) && !landmarkVal) {
      showFeedback("Please capture GPS or enter a landmark fallback before submitting.", true);
      return;
    }

    const coords = window.LilyNotifications ? window.LilyNotifications.getLastRiderCoords() : null;
    try {
      const response = await fetch("/api/hazards", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category: els.category().value,
          description: els.description().value.trim(),
          raw_command: els.voiceText().value.trim() || els.description().value.trim(),
          latitude: latVal || null,
          longitude: lngVal || null,
          landmark: landmarkVal || null,
          expiry_hours: Number(els.expiry().value || 4),
          rider_lat: coords?.lat ?? (latVal || null),
          rider_lng: coords?.lng ?? (lngVal || null),
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        showFeedback(data.error || "Unable to save hazard report.", true);
        return;
      }

      showFeedback(
        `Saved ${data.hazard.category} (${data.hazard.id}) — marked as ${data.hazard.verification_label}.`
      );
      els.description().value = "";
      els.voiceText().value = "";
      await loadHazards();
      window.LilyMap.refresh();
      window.LilyApp.refreshDashboard();
      window.LilyApp.refreshHistory();
    } catch {
      showFeedback("Network error while submitting hazard report.", true);
    }
  }

  function init() {
    const defaultExpiry = window.LilyApp.getSettings().defaultExpiryHours || 4;
    if (els.expiry()) {
      els.expiry().value = String(defaultExpiry);
    }

    window.LilyVoice.bindMicButton(els.micBtn(), {
      onListeningStart: (mode) => {
        els.micLabel().textContent = mode === "hold" ? "Release to stop" : "Listening... Tap to stop";
        els.recIndicator().textContent =
          mode === "hold"
            ? "Recording hazard alert... Release when done"
            : "Recording hazard alert...";
        els.recIndicator().classList.add("active");
      },
      onInterim: (interimText) => {
        if (window.LilyVoice.isListening() && interimText && els.voiceText()) {
          els.voiceText().value = interimText;
        }
      },
      onResult: (transcript) => parseHazardVoice(transcript),
      onError: (msg) => showFeedback(msg, true),
      onListeningEnd: () => {
        els.recIndicator().textContent = "Idle — Ready when stationary";
        els.recIndicator().classList.remove("active");
        window.LilyApp.syncVoiceModeLabels();
      },
    });

    els.parseBtn().addEventListener("click", () => parseHazardVoice(els.voiceText().value));
    document.querySelectorAll(".hazard-sample-chip").forEach((chip) => {
      chip.addEventListener("click", () => parseHazardVoice(chip.dataset.text || ""));
    });

    els.gpsBtn().addEventListener("click", captureGps);
    els.form().addEventListener("submit", submitHazard);
    els.filterCategory().addEventListener("change", loadHazards);
    els.showExpired().addEventListener("change", loadHazards);
    els.refreshBtn().addEventListener("click", loadHazards);
  }

  return { init, loadHazards, parseHazardVoice, confirmHazard, renderHazardCard };
})();
