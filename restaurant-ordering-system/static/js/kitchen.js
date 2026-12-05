"use strict";

const state = {
  staff: null,
  orders: [],
  filter: "all",
  toastTimer: null,
  pollTimer: null
};

const escapeHTML = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[character]);

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {})
    }
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request could not be completed.");
  return data;
}

function toast(message, error = false) {
  const node = document.querySelector("#toast");
  clearTimeout(state.toastTimer);
  node.textContent = message;
  node.className = `toast is-visible${error ? " is-error shake" : ""}`;
  if (error) {
    node.classList.remove("shake");
    void node.offsetWidth;
    node.classList.add("shake");
  }
  state.toastTimer = setTimeout(() => node.classList.remove("is-visible", "is-error", "shake"), 3000);
}

function formatTime(isoString) {
  if (!isoString) return "";
  const parts = String(isoString).split(" ");
  return parts[1] || isoString;
}

function renderKitchenOrders() {
  const filtered = state.orders.filter(
    (order) => state.filter === "all" || order.status === state.filter
  );
  const grid = document.querySelector("#kitchen-grid");
  document.querySelector("#kitchen-empty").hidden = filtered.length > 0;
  grid.innerHTML = filtered.map((order) => {
    const next = order.status === "Pending" ? "Preparing" : order.status === "Preparing" ? "Served" : "";
    const actionLabel = order.status === "Pending" ? "Start Preparing" : order.status === "Preparing" ? "Mark Served" : "";
    const itemsMarkup = (order.items || []).map((item) => `
      <li class="kitchen-item">
        <div class="kitchen-item-top">
          <span class="kitchen-qty">${item.quantity}×</span>
          <strong class="kitchen-item-name">${escapeHTML(item.name)}</strong>
          ${item.temperature ? `<span class="temp-tag temp-${item.temperature.toLowerCase()}">${escapeHTML(item.temperature)}</span>` : ""}
        </div>
        ${item.note ? `<p class="kitchen-note">Note: ${escapeHTML(item.note)}</p>` : ""}
      </li>
    `).join("");

    return `
      <article class="kitchen-card status-border-${order.status.toLowerCase()}">
        <header class="kitchen-card-head">
          <div>
            <strong>Table ${order.table_number}</strong>
            <small>Order #${order.order_id} · ${escapeHTML(formatTime(order.created_at))}</small>
          </div>
          <span class="status-pill status-${order.status.toLowerCase()}">${escapeHTML(order.status)}</span>
        </header>
        <ul class="kitchen-item-list">${itemsMarkup}</ul>
        <footer class="kitchen-card-foot">
          ${next
            ? `<button class="primary-button full-button" type="button" data-order-id="${order.order_id}" data-next-status="${next}">${actionLabel}</button>`
            : `<span class="kitchen-done-label">Served · Awaiting cashier payment</span>`}
        </footer>
      </article>
    `;
  }).join("");
}

async function loadKitchenOrders() {
  const data = await api("/api/kitchen/orders");
  state.orders = data.orders || [];
  document.querySelector("#kitchen-sync-label").textContent = `Updated ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`;
  renderKitchenOrders();
}

function showKitchenView() {
  const authorized = state.staff && (state.staff.role === "kitchen" || state.staff.role === "manager");
  document.querySelector("#kitchen-login-section").hidden = Boolean(authorized);
  document.querySelector("#kitchen-board-section").hidden = !authorized;
  const logoutBtn = document.querySelector("#kitchen-logout");
  logoutBtn.hidden = !state.staff;
  if (state.staff) {
    document.querySelector("#kitchen-user-label").textContent = `${state.staff.username} · Sign out`;
  }
  const errorBox = document.querySelector("#kitchen-login-error");
  if (state.staff && !authorized) {
    errorBox.textContent = `Signed in as ${state.staff.role}. Please sign in with a kitchen or manager account.`;
    errorBox.hidden = false;
  } else {
    errorBox.hidden = true;
  }
}

function startPolling() {
  clearInterval(state.pollTimer);
  state.pollTimer = setInterval(() => {
    if (document.visibilityState === "visible" && state.staff && (state.staff.role === "kitchen" || state.staff.role === "manager")) {
      loadKitchenOrders().catch(() => {});
    }
  }, 5000);
}

document.querySelector("#kitchen-filter-tabs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-filter]");
  if (!button) return;
  state.filter = button.dataset.filter;
  document.querySelectorAll("#kitchen-filter-tabs .category-tab").forEach((tab) => {
    const selected = tab === button;
    tab.classList.toggle("is-active", selected);
    tab.setAttribute("aria-pressed", String(selected));
  });
  renderKitchenOrders();
});

document.querySelector("#kitchen-refresh").addEventListener("click", () => {
  loadKitchenOrders().catch((error) => toast(error.message, true));
});

document.querySelector("#kitchen-grid").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-order-id]");
  if (!button) return;
  try {
    await api(`/api/kitchen/orders/${button.dataset.orderId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status: button.dataset.nextStatus })
    });
    await loadKitchenOrders();
    toast(`Order #${button.dataset.orderId} marked ${button.dataset.nextStatus}.`);
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#kitchen-login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formElement = event.currentTarget;
  const form = new FormData(formElement);
  try {
    const data = await api("/api/login", {
      method: "POST",
      body: JSON.stringify({ username: form.get("username"), password: form.get("password") })
    });
    state.staff = data.staff;
    formElement.reset();
    showKitchenView();
    if (state.staff.role === "kitchen" || state.staff.role === "manager") {
      await loadKitchenOrders();
      startPolling();
      toast(`Signed in as ${state.staff.username}.`);
    }
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#kitchen-logout").addEventListener("click", async () => {
  try {
    await api("/api/logout", { method: "POST" });
    state.staff = null;
    state.orders = [];
    clearInterval(state.pollTimer);
    showKitchenView();
    toast("Signed out.");
  } catch (error) {
    toast(error.message, true);
  }
});

async function initialize() {
  try {
    const me = await api("/api/me");
    state.staff = me.staff;
    showKitchenView();
    if (state.staff && (state.staff.role === "kitchen" || state.staff.role === "manager")) {
      await loadKitchenOrders();
      startPolling();
    }
  } catch (error) {
    toast(error.message, true);
  }
}

initialize();
