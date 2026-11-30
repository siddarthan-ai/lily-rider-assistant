/**
 * Notifications module: bell badge, dedicated view, category filtering,
 * read/unread state management, and nearby-only hazard alert sync.
 */
window.LilyNotifications = (() => {
  let activeCategory = "all";
  let lastRiderCoords = null;

  const els = {
    bellBtn: () => document.getElementById("notifications-bell-btn"),
    badge: () => document.getElementById("notifications-unread-badge"),
    list: () => document.getElementById("notifications-list"),
    markAllBtn: () => document.getElementById("notifications-mark-all-btn"),
    refreshBtn: () => document.getElementById("notifications-refresh-btn"),
    unreadOnly: () => document.getElementById("notifications-unread-only"),
    filterChips: () => document.querySelectorAll(".notif-filter-chip"),
  };

  function setLastRiderCoords(lat, lng) {
    if (lat !== null && lng !== null && lat !== "" && lng !== "") {
      lastRiderCoords = { lat: Number(lat), lng: Number(lng) };
    }
  }

  function getLastRiderCoords() {
    return lastRiderCoords;
  }

  function updateBadge(unreadCount) {
    const badge = els.badge();
    const bell = els.bellBtn();
    const count = Number(unreadCount) || 0;
    if (badge) {
      badge.textContent = count > 99 ? "99+" : String(count);
      badge.classList.toggle("hidden", count <= 0);
    }
    if (bell) {
      bell.setAttribute(
        "aria-label",
        count > 0 ? `Open Notifications (${count} unread)` : "Open Notifications"
      );
    }
  }

  async function markOneRead(notificationId) {
    try {
      const response = await fetch(
        `/api/notifications/${encodeURIComponent(notificationId)}/read`,
        { method: "POST" }
      );
      if (!response.ok) return;
      const data = await response.json();
      updateBadge(data.unread_count);
      await loadNotifications();
    } catch {
      // Keep UI state unchanged on transient network failure
    }
  }

  async function markAllRead() {
    try {
      const response = await fetch("/api/notifications/read-all", {
        method: "POST",
      });
      if (!response.ok) return;
      const data = await response.json();
      updateBadge(data.unread_count);
      await loadNotifications();
    } catch {
      // Ignore network error
    }
  }

  async function syncNearbyHazards({ lat = null, lng = null, landmark = null, radiusKm = 5 } = {}) {
    if ((lat === null || lng === null) && !(landmark || "").trim()) {
      return;
    }
    try {
      const response = await fetch("/api/notifications/sync-nearby", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          lat,
          lng,
          landmark,
          radius_km: radiusKm,
        }),
      });
      if (!response.ok) return;
      const data = await response.json();
      updateBadge(data.unread_count);
    } catch {
      // Non-blocking sync
    }
  }

  function renderNotificationItem(item) {
    const esc = window.LilyApp.escapeHtml;
    const stateClass = item.is_read ? "read" : "unread";
    const sourceBadge = item.is_simulated
      ? `<span class="badge badge-warn">Simulated</span>`
      : item.source_type === "local_community"
      ? `<span class="badge badge-corroborated">Nearby Alert</span>`
      : `<span class="badge badge-sim">Local</span>`;

    return `
      <article class="notif-item ${stateClass}" data-id="${esc(item.id)}">
        <div class="notif-top">
          <div class="notif-title-group">
            ${!item.is_read ? `<span class="notif-unread-dot" aria-label="Unread"></span>` : ""}
            <strong class="notif-title">${esc(item.title)}</strong>
          </div>
          <div class="notif-badges">
            <span class="badge badge-cat">${esc(item.category)}</span>
            ${sourceBadge}
          </div>
        </div>
        <p class="notif-desc">${esc(item.description)}</p>
        <div class="notif-footer">
          <span class="notif-time">${esc(item.created_at)}</span>
          ${
            !item.is_read
              ? `<button class="btn btn-ghost btn-sm mark-notif-read-btn" data-id="${esc(item.id)}" type="button">
                   Mark as Read
                 </button>`
              : `<span class="notif-read-label">Read</span>`
          }
        </div>
      </article>
    `;
  }

  async function loadNotifications() {
    const listEl = els.list();
    if (!listEl) return;

    const unreadOnly = Boolean(els.unreadOnly()?.checked);
    const params = new URLSearchParams({
      category: activeCategory,
      unread_only: unreadOnly ? "true" : "false",
    });

    try {
      const response = await fetch(`/api/notifications?${params.toString()}`);
      const data = await response.json();
      updateBadge(data.unread_count);

      const items = data.notifications || [];
      if (items.length === 0) {
        listEl.innerHTML = `<p class="muted empty-pad">No notifications match this filter.</p>`;
        return;
      }

      listEl.innerHTML = items.map(renderNotificationItem).join("");
      listEl.querySelectorAll(".mark-notif-read-btn").forEach((btn) => {
        btn.addEventListener("click", () => markOneRead(btn.dataset.id));
      });
    } catch {
      listEl.innerHTML = `<p class="muted empty-pad">Unable to load notifications.</p>`;
    }
  }

  function init() {
    const bell = els.bellBtn();
    if (bell) {
      bell.addEventListener("click", () => {
        window.LilyApp.switchView("notifications");
      });
    }

    const markAll = els.markAllBtn();
    if (markAll) markAll.addEventListener("click", markAllRead);

    const refresh = els.refreshBtn();
    if (refresh) refresh.addEventListener("click", loadNotifications);

    const unreadCheckbox = els.unreadOnly();
    if (unreadCheckbox) unreadCheckbox.addEventListener("change", loadNotifications);

    els.filterChips().forEach((chip) => {
      chip.addEventListener("click", () => {
        activeCategory = chip.dataset.category || "all";
        els.filterChips().forEach((c) => c.classList.toggle("active", c === chip));
        loadNotifications();
      });
    });
  }

  return {
    init,
    loadNotifications,
    updateBadge,
    syncNearbyHazards,
    setLastRiderCoords,
    getLastRiderCoords,
  };
})();
