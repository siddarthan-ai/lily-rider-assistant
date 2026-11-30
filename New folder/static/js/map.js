/**
 * Leaflet OpenStreetMap visualization with automatic list-based fallback.
 */
window.LilyMap = (() => {
  let mapInstance = null;
  let markerLayer = null;
  let userLat = null;
  let userLng = null;

  const els = {
    mapBox: () => document.getElementById("leaflet-map"),
    statusBanner: () => document.getElementById("map-status-banner"),
    list: () => document.getElementById("map-hazard-list"),
    gpsBtn: () => document.getElementById("map-gps-btn"),
    refreshBtn: () => document.getElementById("map-refresh-btn"),
    searchBtn: () => document.getElementById("map-search-btn"),
    landmarkQuery: () => document.getElementById("map-landmark-query"),
    radiusSelect: () => document.getElementById("map-radius-select"),
  };

  function showFallbackNotice(reason) {
    els.statusBanner().textContent = reason;
    if (!mapInstance) {
      els.mapBox().innerHTML = `
        <div>
          <p style="font-weight:600; color:#242321; margin-bottom:0.4rem;">List-Based Safety Fallback Active</p>
          <p class="muted small-text">${window.LilyApp.escapeHtml(reason)}</p>
        </div>
      `;
    }
  }

  function ensureMap() {
    if (mapInstance) return true;
    if (typeof window.L === "undefined") {
      showFallbackNotice(
        "Interactive map library could not load (offline mode). Using location-based hazard list instead."
      );
      return false;
    }

    try {
      // Neutral default view over India; does not fabricate user coordinates
      mapInstance = window.L.map("leaflet-map").setView([13.0827, 80.2707], 11);
      const tileLayer = window.L.tileLayer(
        "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
        {
          attribution: "&copy; OpenStreetMap contributors",
          maxZoom: 19,
        }
      );

      let tileErrorShown = false;
      tileLayer.on("tileerror", () => {
        if (!tileErrorShown) {
          tileErrorShown = true;
          els.statusBanner().textContent =
            "Map tiles unavailable (offline/network restricted). Showing hazard list fallback alongside markers.";
        }
      });

      tileLayer.addTo(mapInstance);
      markerLayer = window.L.layerGroup().addTo(mapInstance);
      els.statusBanner().textContent =
        "Interactive map ready. Only hazards with captured GPS appear as pins; all active hazards appear in the list.";
      return true;
    } catch {
      showFallbackNotice("Unable to initialize map canvas. Using location-based hazard list fallback.");
      return false;
    }
  }

  function renderMarkers(hazards) {
    if (!ensureMap() || !markerLayer) return;
    markerLayer.clearLayers();

    const bounds = [];
    const esc = window.LilyApp.escapeHtml;

    hazards.forEach((h) => {
      if (typeof h.latitude === "number" && typeof h.longitude === "number") {
        const marker = window.L.marker([h.latitude, h.longitude]);
        marker.bindPopup(
          `<strong>${esc(h.category)}</strong><br/>${esc(h.description)}<br/><small>${esc(h.verification_label)}</small>`
        );
        marker.addTo(markerLayer);
        bounds.push([h.latitude, h.longitude]);
      }
    });

    if (userLat !== null && userLng !== null) {
      bounds.push([userLat, userLng]);
    }
    if (bounds.length > 0) {
      mapInstance.fitBounds(bounds, { padding: [32, 32], maxZoom: 14 });
    }
    setTimeout(() => mapInstance.invalidateSize(), 120);
  }

  async function refresh() {
    const params = new URLSearchParams({
      radius_km: els.radiusSelect().value || "5",
    });
    if (userLat !== null && userLng !== null) {
      params.set("lat", String(userLat));
      params.set("lng", String(userLng));
    }
    const landmark = els.landmarkQuery().value.trim();
    if (landmark) {
      params.set("landmark", landmark);
    }

    try {
      const response = await fetch(`/api/hazards/nearby?${params.toString()}`);
      const data = await response.json();
      const hazards = data.hazards || [];

      renderMarkers(hazards);

      if (window.LilyNotifications && ((userLat !== null && userLng !== null) || landmark)) {
        window.LilyNotifications.syncNearbyHazards({
          lat: userLat,
          lng: userLng,
          landmark,
          radiusKm: Number(els.radiusSelect().value || 5),
        });
      }

      if (hazards.length === 0) {
        els.list().innerHTML = `<p class="muted">No active hazards match your current location/landmark filter.</p>`;
        return;
      }
      els.list().innerHTML = hazards.map(window.LilyHazards.renderHazardCard).join("");
      els.list()
        .querySelectorAll(".confirm-hazard-btn")
        .forEach((btn) => {
          btn.addEventListener("click", () => window.LilyHazards.confirmHazard(btn.dataset.id));
        });
    } catch {
      els.list().innerHTML = `<p class="muted">Failed to fetch nearby hazards.</p>`;
    }
  }

  function locateMe() {
    if (!navigator.geolocation) {
      els.statusBanner().textContent =
        "Geolocation unsupported. Filter by landmark name instead.";
      return;
    }
    els.statusBanner().textContent = "Capturing your current GPS for nearby filtering...";
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        userLat = Number(pos.coords.latitude.toFixed(6));
        userLng = Number(pos.coords.longitude.toFixed(6));
        els.statusBanner().textContent = `Filtering hazards within ${els.radiusSelect().value} km of (${userLat}, ${userLng}).`;
        refresh();
      },
      () => {
        userLat = null;
        userLng = null;
        els.statusBanner().textContent =
          "Location permission denied. Showing active hazards via landmark filter fallback.";
        refresh();
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  function init() {
    els.gpsBtn().addEventListener("click", locateMe);
    els.refreshBtn().addEventListener("click", refresh);
    els.searchBtn().addEventListener("click", refresh);
    els.radiusSelect().addEventListener("change", refresh);
  }

  return { init, refresh, ensureMap };
})();
