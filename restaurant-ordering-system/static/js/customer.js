"use strict";

const state = {
  token: null,
  table: null,
  categories: [],
  menu: [],
  order: null,
  items: [],
  bill: null,
  lastOrder: null,
  category: "all",
  search: "",
  toastTimer: null,
  pollTimer: null
};

const svgFor = (categoryId, itemName) => {
  const name = itemName.toLowerCase();
  if (Number(categoryId) === 2) {
    return `<svg viewBox="0 0 120 90" aria-hidden="true"><path d="M37 24h46l-6 54H43l-6-54Z" fill="#fff8ec" stroke="#dfc7ad" stroke-width="2"/><path d="M41 43h38l-4 31H45l-4-31Z" fill="#e9a443"/><path d="m67 13 12 35" stroke="#e85d04" stroke-width="4" stroke-linecap="round"/><path d="M34 24h52" stroke="#d8b99a" stroke-width="4" stroke-linecap="round"/><circle cx="56" cy="53" r="3" fill="#fff1cc"/></svg>`;
  }
  if (Number(categoryId) === 3) {
    return `<svg viewBox="0 0 120 90" aria-hidden="true"><ellipse cx="60" cy="75" rx="40" ry="7" fill="#d8b99a" opacity=".45"/><path d="M23 51h74c-2 17-15 24-37 24S25 68 23 51Z" fill="#fbf4e5"/><path d="M31 49c5-13 18-17 29-11 13-9 27-1 30 11H31Z" fill="${name.includes("cendol") || name.includes("abc") ? "#65a58a" : "#df9a55"}"/><circle cx="49" cy="45" r="4" fill="#e85d04"/><circle cx="70" cy="42" r="4" fill="#a75235"/></svg>`;
  }
  const colors = ["#d99447", "#76a77b", "#e85d04", "#f0c46d"];
  const color = colors[(Number(itemName.length) || 0) % colors.length];
  return `<svg viewBox="0 0 120 90" aria-hidden="true"><ellipse cx="60" cy="75" rx="42" ry="7" fill="#d8b99a" opacity=".45"/><path d="M20 47c0-17 18-29 40-29s40 12 40 29H20Z" fill="${color}"/><path d="M20 50h80v8H20z" fill="#76a77b"/><path d="M24 59h72l-7 9H31z" fill="#69402c"/><path d="M25 68h70c-2 8-13 11-35 11S27 76 25 68Z" fill="#e3a34f"/><circle cx="43" cy="34" r="2" fill="#fff1d2"/><circle cx="62" cy="29" r="2" fill="#fff1d2"/></svg>`;
};

const escapeHTML = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[character]);

const photoFor = (itemName) => {
  const slug = itemName.toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `<img class="item-photo" src="/static/images/${slug}.jpg" alt="${escapeHTML(itemName)}">`;
};

const money = (value) => `RM ${Number(value || 0).toFixed(2)}`;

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

function setCustomerOrder(data) {
  state.table = data.table;
  state.order = data.order;
  state.items = data.items || [];
  state.bill = data.bill || null;
  state.lastOrder = data.last_order || null;
  renderTableBadge();
  renderMenu();
  renderOrder();
}

function renderTableBadge() {
  const badge = document.querySelector("#customer-table-badge");
  const heading = document.querySelector("#customer-table-heading");
  if (!state.table) {
    badge.hidden = true;
    return;
  }
  badge.hidden = false;
  badge.textContent = `Table ${state.table.table_number}`;
  heading.textContent = `TABLE ${state.table.table_number}`;
}

function renderMenu() {
  const query = state.search.trim().toLowerCase();
  const items = state.menu.filter((item) => {
    const inCategory = state.category === "all" || String(item.category_id) === state.category;
    const matchesText = !query || item.name.toLowerCase().includes(query) ||
      String(item.item_id).includes(query) || item.category_name.toLowerCase().includes(query);
    return inCategory && matchesText;
  });
  const servedLocked = state.order?.status === "Served";
  document.querySelector("#menu-count").textContent = `(${items.length})`;
  document.querySelector("#menu-empty").hidden = items.length > 0;
  document.querySelector("#menu-grid").innerHTML = items.map((item, index) => `
    <article class="menu-card" style="--card-index:${index}">
      <div class="food-art food-art-${item.category_id}">${svgFor(item.category_id, item.name)}${photoFor(item.name)}</div>
      <div class="menu-card-body">
        <div class="item-meta"><span>${escapeHTML(item.category_name)}</span><code>#${item.item_id}</code></div>
        <h3>${escapeHTML(item.name)}</h3>
        <div class="menu-card-bottom"><strong>${money(item.price)}</strong>
          <span class="add group">${(item.category_name === "Drinks" ? ["Hot", "Cold"] : [""]).map((temperature) => `
            <button class="add-button" type="button" data-add="${item.item_id}" data-temperature="${temperature}" ${servedLocked ? "disabled" : ""}>
              <span aria-hidden="true">+</span> ${temperature || "Add"}
            </button>`).join("")}
          </span>
        </div>
      </div>
    </article>`).join("");
}

function renderStatusTracker() {
  const statusPill = document.querySelector("#order-status-pill");
  const tracker = document.querySelector("#status-tracker");
  const closedBanner = document.querySelector("#closed-order-banner");
  const status = state.order?.status;

  if (!status) {
    if (state.lastOrder) {
      const isPaid = state.lastOrder.status === "Paid";
      statusPill.hidden = !isPaid;
      if (isPaid) {
        statusPill.textContent = "Paid";
        statusPill.className = "status-pill status-paid";
        tracker.hidden = false;
        tracker.querySelectorAll(".status-step").forEach((stepNode) => {
          stepNode.classList.add("is-done");
          stepNode.classList.remove("is-current");
        });
      } else {
        tracker.hidden = true;
      }
      closedBanner.hidden = false;
      closedBanner.className = `closed-order-banner ${isPaid ? "is-paid" : "is-cancelled"}`;
      closedBanner.innerHTML = isPaid
        ? `<strong>Order #${state.lastOrder.order_id} Completed · Paid (${money(state.lastOrder.total)})</strong><span>Thank you! You can add items anytime for a new order.</span>`
        : `<strong>Order #${state.lastOrder.order_id} Cancelled</strong><span>Add items from the menu to place a new order.</span>`;
    } else {
      statusPill.hidden = true;
      tracker.hidden = true;
      closedBanner.hidden = true;
    }
    return;
  }

  closedBanner.hidden = true;
  statusPill.hidden = false;
  statusPill.textContent = status;
  statusPill.className = `status-pill status-${status.toLowerCase()}`;

  tracker.hidden = false;
  const orderSteps = ["Pending", "Preparing", "Served"];
  const activeIndex = orderSteps.indexOf(status);
  tracker.querySelectorAll(".status-step").forEach((stepNode) => {
    const idx = orderSteps.indexOf(stepNode.dataset.stepStatus);
    stepNode.classList.toggle("is-done", idx >= 0 && idx < activeIndex);
    stepNode.classList.toggle("is-current", idx === activeIndex);
  });
}

function renderOrder(skipCartIfEditingNote = false) {
  const orderId = state.order?.order_id;
  document.querySelector("#order-number").textContent = orderId ? `#${orderId}` : "—";
  renderStatusTracker();

  const editingNote = skipCartIfEditingNote && document.activeElement?.matches("#cart-items [data-note]");
  if (!editingNote) {
    const cart = document.querySelector("#cart-items");
    const locked = state.order?.status === "Served";
    if (state.items.length === 0) {
      cart.innerHTML = `<div class="empty-cart"><svg viewBox="0 0 120 90" aria-hidden="true"><path d="M20 31h80l-8 48H28l-8-48Z" fill="#f3e7d8"/><path d="M36 31c0-16 10-25 24-25s24 9 24 25" fill="none" stroke="#d8b99a" stroke-width="5"/><path d="M15 81h90" stroke="#c8a88a" stroke-width="4"/></svg><strong>No items yet</strong><span>Tap + Add on any dish or drink to begin.</span></div>`;
    } else {
      cart.innerHTML = state.items.map((item) => `
        <article class="cart-item">
          <div class="cart-item-art">${svgFor(state.menu.find((entry) => entry.item_id === item.item_id)?.category_id ?? 1, item.name)}${photoFor(item.name)}</div>
          <div class="cart-item-main">
            <div class="cart-item-heading"><strong>${escapeHTML(item.name)}${item.temperature ? ` (${item.temperature})` : ""}</strong>${locked ? "" : `<button class="remove-button" type="button" data-remove="${item.order_item_id}" aria-label="Remove ${escapeHTML(item.name)}">×</button>`}</div>
            <small>${money(item.unit_price)} each</small>
            <div class="cart-item-bottom">
              <div class="quantity-control">
                <button type="button" data-step="-1" data-line="${item.order_item_id}" ${locked || item.quantity <= 1 ? "disabled" : ""} aria-label="Decrease quantity">−</button>
                <span>${item.quantity}</span>
                <button type="button" data-step="1" data-line="${item.order_item_id}" ${locked || item.quantity >= 50 ? "disabled" : ""} aria-label="Increase quantity">+</button>
              </div><strong>${money(item.line_total)}</strong>
            </div>
            <input class="item-note" type="text" maxlength="200" data-note="${item.order_item_id}" value="${escapeHTML(item.note)}" placeholder="Note: e.g. no chilli, less sweet" aria-label="Note for ${escapeHTML(item.name)}" ${locked ? "disabled" : ""}>
          </div>
        </article>`).join("");
    }
  }

  const bill = state.bill || {};
  document.querySelector("#subtotal-value").textContent = money(bill.subtotal);
  document.querySelector("#discount-value").textContent = `− ${money(bill.discount)}`;
  document.querySelector("#tax-value").textContent = money(bill.tax);
  document.querySelector("#total-value").textContent = money(bill.total);

  const hint = document.querySelector("#customer-payment-hint");
  if (state.order?.status === "Served") {
    hint.textContent = "Your order is served! Show order #" + state.order.order_id + " at the cashier counter to pay.";
  } else if (state.order?.status === "Preparing") {
    hint.textContent = "Kitchen is preparing your order now. Status updates automatically.";
  } else if (state.order?.status === "Pending") {
    hint.textContent = "Order sent to kitchen. You can still adjust items or notes until served.";
  } else {
    hint.textContent = "Pay at the cashier counter when you are ready. Status refreshes automatically.";
  }
}

async function loadMenu() {
  const data = await api("/api/customer/menu");
  state.categories = data.categories;
  state.menu = data.items;
  renderMenu();
}

async function pollCustomerOrder() {
  if (!state.token || document.visibilityState === "hidden") return;
  try {
    const data = await api(`/api/customer/order?token=${encodeURIComponent(state.token)}`);
    state.table = data.table;
    state.order = data.order;
    state.items = data.items || [];
    state.bill = data.bill || null;
    state.lastOrder = data.last_order || null;
    renderTableBadge();
    renderMenu();
    renderOrder(true);
  } catch {
    // Keep UI stable on temporary network blips; next poll retries automatically.
  }
}

function startPolling() {
  clearInterval(state.pollTimer);
  state.pollTimer = setInterval(pollCustomerOrder, 5000);
}

async function openWithToken(token) {
  const orderData = await api(`/api/customer/order?token=${encodeURIComponent(token)}`);
  state.token = token;
  if (state.menu.length === 0) await loadMenu();
  document.querySelector("#qr-token-section").hidden = true;
  document.querySelector("#customer-workspace").hidden = false;
  const nextUrl = `/customer?token=${encodeURIComponent(token)}`;
  if (window.location.pathname + window.location.search !== nextUrl) {
    window.history.replaceState(null, "", nextUrl);
  }
  setCustomerOrder(orderData);
  startPolling();
}

document.addEventListener("error", (event) => {
  if (event.target.classList?.contains("item-photo")) event.target.remove();
}, true);

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") pollCustomerOrder();
});

document.querySelector("#token-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const errorBox = document.querySelector("#token-error");
  const token = document.querySelector("#token-input").value.trim();
  errorBox.hidden = true;
  try {
    await openWithToken(token);
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
    toast(error.message, true);
  }
});

document.querySelector("#category-tabs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-category]");
  if (!button) return;
  state.category = button.dataset.category;
  document.querySelectorAll(".category-tab").forEach((tab) => {
    const selected = tab === button;
    tab.classList.toggle("is-active", selected);
    tab.setAttribute("aria-pressed", String(selected));
  });
  renderMenu();
});

document.querySelector("#menu-search").addEventListener("input", (event) => {
  state.search = event.target.value;
  renderMenu();
});

document.querySelector("#menu-grid").addEventListener("click", async (event) => {
  const addButton = event.target.closest("[data-add]");
  if (!addButton) return;
  try {
    const result = await api("/api/customer/order/items", {
      method: "POST",
      body: JSON.stringify({
        token: state.token,
        item_id: Number(addButton.dataset.add),
        quantity: 1,
        temperature: addButton.dataset.temperature || null
      })
    });
    setCustomerOrder(result);
    toast("Added to your order.");
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#cart-items").addEventListener("click", async (event) => {
  const remove = event.target.closest("[data-remove]");
  const step = event.target.closest("[data-step]");
  try {
    if (remove) {
      const updated = await api(
        `/api/customer/order/items/${remove.dataset.remove}?token=${encodeURIComponent(state.token)}`,
        { method: "DELETE" }
      );
      setCustomerOrder(updated);
      toast("Item removed.");
    } else if (step) {
      const currentItem = state.items.find((item) => Number(item.order_item_id) === Number(step.dataset.line));
      if (!currentItem) return;
      const quantity = Number(currentItem.quantity) + Number(step.dataset.step);
      const updated = await api(`/api/customer/order/items/${step.dataset.line}`, {
        method: "PATCH",
        body: JSON.stringify({ token: state.token, quantity })
      });
      setCustomerOrder(updated);
    }
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#cart-items").addEventListener("change", async (event) => {
  const input = event.target.closest("[data-note]");
  if (!input) return;
  try {
    const saved = await api(`/api/customer/order/items/${input.dataset.note}/note`, {
      method: "PATCH",
      body: JSON.stringify({ token: state.token, note: input.value })
    });
    const line = state.items.find((item) => item.order_item_id === saved.order_item_id);
    if (line) line.note = saved.note;
    toast("Note saved.");
  } catch (error) {
    toast(error.message, true);
  }
});

async function initialize() {
  const params = new URLSearchParams(window.location.search);
  const urlToken = params.get("token")?.trim() || "";
  try {
    await loadMenu();
    if (urlToken) {
      await openWithToken(urlToken);
    } else {
      // Try resuming from an existing customer QR session cookie if present.
      try {
        const orderData = await api("/api/customer/order");
        document.querySelector("#qr-token-section").hidden = true;
        document.querySelector("#customer-workspace").hidden = false;
        setCustomerOrder(orderData);
        startPolling();
        return;
      } catch {
        document.querySelector("#qr-token-section").hidden = false;
      }
    }
  } catch (error) {
    document.querySelector("#qr-token-section").hidden = false;
    const errorBox = document.querySelector("#token-error");
    errorBox.textContent = error.message;
    errorBox.hidden = false;
    toast(error.message, true);
  }
}

initialize();
