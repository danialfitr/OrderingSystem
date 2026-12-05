"use strict";

const state = {
  tables: [],
  categories: [],
  menu: [],
  selectedTable: null,
  order: null,
  items: [],
  bill: null,
  tableOrders: [],
  staff: null,
  category: "all",
  search: "",
  toastTimer: null
};

const isPosStaff = () => Boolean(
  state.staff && (state.staff.role === "cashier" || state.staff.role === "manager")
);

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
// Photo file name comes from the item name: "Nasi Lemak" -> nasi-lemak.jpg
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

function setCurrentOrder(data) {
  state.order = data.order;
  state.items = data.items || [];
  state.bill = data.bill || null;
  state.tableOrders = data.table_orders || [];
  renderOrder();
}

function renderTables() {
  const list = document.querySelector("#table-list");
  if (!state.staff) {
    list.innerHTML = `<div class="staff-gate-notice"><span>Sign in as <strong>cashier</strong> or <strong>manager</strong> to manage tables and payments.</span><button type="button" class="primary-button" data-open-login="1">Staff sign in</button></div>`;
    document.querySelector("#table-status-label").textContent = "Staff sign in required";
    return;
  }
  if (state.staff.role === "kitchen") {
    list.innerHTML = `<div class="staff-gate-notice"><span>Signed in as <strong>kitchen</strong> staff. Use the Kitchen Display to prepare orders.</span><a class="primary-button nav-link-cta" href="/kitchen">Open Kitchen Display</a></div>`;
    document.querySelector("#table-status-label").textContent = "Kitchen role active";
    return;
  }
  list.innerHTML = state.tables.map((table) => {
    const selected = Number(table.table_number) === Number(state.selectedTable);
    const occupied = table.status === "Occupied";
    return `<button class="table-tile${selected ? " is-selected" : ""}${occupied ? " is-occupied" : ""}" type="button" data-table="${table.table_number}" aria-pressed="${selected}" aria-label="Table ${table.table_number}, ${occupied ? "occupied" : "available"}">
      <span class="table-illustration" aria-hidden="true"><svg viewBox="0 0 48 48"><path d="M8 16h32M12 16v21m24-21v21M7 37h34M11 16V9h26v7" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="15" cy="12" r="1.5" fill="currentColor"/><circle cx="33" cy="12" r="1.5" fill="currentColor"/></svg></span>
      <strong>Table ${table.table_number}</strong><small>${occupied ? "Occupied" : "Available"}</small>
    </button>`;
  }).join("");
  const selectedTable = state.tables.find((table) => Number(table.table_number) === Number(state.selectedTable));
  document.querySelector("#table-status-label").textContent = selectedTable
    ? `Table ${selectedTable.table_number} · ${selectedTable.status}`
    : "Choose a table to begin";
}

function renderCategories() {
  const select = document.querySelector("#menu-item-form [name='category_id']");
  select.innerHTML = state.categories.map((category) =>
    `<option value="${category.category_id}">${escapeHTML(category.name)}</option>`
  ).join("");
}

function renderMenu() {
  const query = state.search.trim().toLowerCase();
  const items = state.menu.filter((item) => {
    const inCategory = state.category === "all" || String(item.category_id) === state.category;
    const matchesText = !query || item.name.toLowerCase().includes(query) ||
      String(item.item_id).includes(query) || item.category_name.toLowerCase().includes(query);
    return inCategory && matchesText;
  });
  document.querySelector("#menu-count").textContent = `(${items.length})`;
  document.querySelector("#menu-empty").hidden = items.length > 0;
  document.querySelector("#menu-grid").innerHTML = items.map((item, index) => `
    <article class="menu-card${item.is_available ? "" : " is-unavailable"}" style="--card-index:${index}">
      <div class="food-art food-art-${item.category_id}">${svgFor(item.category_id, item.name)}${photoFor(item.name)}
        ${item.is_available ? "" : '<span class="availability-ribbon">Unavailable</span>'}
      </div>
      <div class="menu-card-body">
        <div class="item-meta"><span>${escapeHTML(item.category_name)}</span><code>#${item.item_id}</code></div>
        <h3>${escapeHTML(item.name)}</h3>
        <div class="menu-card-bottom"><strong>${money(item.price)}</strong>
          <span class="add group">${(item.category_name === "Drinks" ? ["Hot", "Cold"] : [""]).map((temperature) => `
            <button class="add-button" type="button" data-add="${item.item_id}" data-temperature="${temperature}" ${!item.is_available || !state.selectedTable || !isPosStaff() ? "disabled" : ""}>
              <span aria-hidden="true">+</span> ${temperature || "Add"}
            </button>`).join("")}
          </span>
        </div>
        ${state.staff?.role === "manager" ? `<div class="manager-item-actions">
          <button type="button" data-edit-item="${item.item_id}">Edit</button>
          <button type="button" data-toggle-item="${item.item_id}" data-available="${item.is_available ? "1" : "0"}">${item.is_available ? "Mark unavailable" : "Make available"}</button>
          <button type="button" data-delete-item="${item.item_id}">Delete</button>
        </div>` : ""}
      </div>
    </article>`).join("");
}

function renderOrder() {
  const cart = document.querySelector("#cart-items");
  const orderId = state.order?.order_id;
  document.querySelector("#order-number").textContent = orderId ? `#${orderId}` : "—";
  document.querySelector("#cancel-order").hidden = !(orderId && state.staff?.role === "manager");
  const orderTabs = document.querySelector("#table-order-tabs");
  if (state.tableOrders.length > 1) {
    orderTabs.hidden = false;
    orderTabs.innerHTML = state.tableOrders.map((entry) => `
      <button type="button" class="table-order-tab${entry.order_id === orderId ? " is-active" : ""}" data-select-order="${entry.order_id}">
        #${entry.order_id} · ${escapeHTML(entry.status)}
      </button>
    `).join("");
  } else {
    orderTabs.hidden = true;
    orderTabs.innerHTML = "";
  }
  if (!state.selectedTable) {
    cart.innerHTML = `<div class="empty-cart"><svg viewBox="0 0 120 90" aria-hidden="true"><path d="M20 31h80l-8 48H28l-8-48Z" fill="#f3e7d8"/><path d="M36 31c0-16 10-25 24-25s24 9 24 25" fill="none" stroke="#d8b99a" stroke-width="5"/><path d="M15 81h90" stroke="#c8a88a" stroke-width="4"/></svg><strong>Select a table first</strong><span>Your order will be saved to that table.</span></div>`;
  } else if (state.items.length === 0) {
    cart.innerHTML = `<div class="empty-cart"><svg viewBox="0 0 120 90" aria-hidden="true"><path d="M20 31h80l-8 48H28l-8-48Z" fill="#f3e7d8"/><path d="M36 31c0-16 10-25 24-25s24 9 24 25" fill="none" stroke="#d8b99a" stroke-width="5"/><path d="M15 81h90" stroke="#c8a88a" stroke-width="4"/></svg><strong>No items yet</strong><span>Add something delicious from the menu.</span></div>`;
  } else {
    cart.innerHTML = state.items.map((item) => `
      <article class="cart-item">
        <div class="cart-item-art">${svgFor(state.menu.find((entry) => entry.item_id === item.item_id)?.category_id ?? 1, item.name)}${photoFor(item.name)}</div>
        <div class="cart-item-main">
          <div class="cart-item-heading"><strong>${escapeHTML(item.name)}${item.temperature ? ` (${item.temperature})` : ""}</strong><button class="remove-button" type="button" data-remove="${item.order_item_id}" aria-label="Remove ${escapeHTML(item.name)}">×</button></div>
          <small>${money(item.unit_price)} each</small>
          <div class="cart-item-bottom">
            <div class="quantity-control">
              <button type="button" data-step="-1" data-line="${item.order_item_id}" ${item.quantity <= 1 ? "disabled" : ""} aria-label="Decrease quantity">−</button>
              <span>${item.quantity}</span>
              <button type="button" data-step="1" data-line="${item.order_item_id}" ${item.quantity >= 50 ? "disabled" : ""} aria-label="Increase quantity">+</button>
            </div><strong>${money(item.line_total)}</strong>
          </div>
          <input class="item-note" type="text" maxlength="200" data-note="${item.order_item_id}" value="${escapeHTML(item.note)}" placeholder="Note: e.g. no chilli, extra egg" aria-label="Note for ${escapeHTML(item.name)}" ${state.order?.status === "Served" ? "disabled" : ""}>
        </div>
      </article>`).join("");
  }
  const bill = state.bill || {};
  document.querySelector("#subtotal-value").textContent = money(bill.subtotal);
  document.querySelector("#discount-value").textContent = `− ${money(bill.discount)}`;
  document.querySelector("#tax-value").textContent = money(bill.tax);
  document.querySelector("#total-value").textContent = money(bill.total);
  document.querySelector("#pay-total").textContent = money(bill.total);
  const canPay = Boolean(isPosStaff() && state.items.length);
  document.querySelector("#cash-paid").disabled = !canPay;
  document.querySelector("#pay-button").disabled = !canPay;
  updateChangePreview();
}

function updateChangePreview() {
  const input = document.querySelector("#cash-paid");
  const message = document.querySelector("#change-preview");
  if (input.disabled) {
    message.textContent = state.staff
      ? "Select an active order with items to accept payment."
      : "Sign in as cashier or manager to accept payment.";
    message.classList.remove("is-error");
    return;
  }
  const raw = input.value.trim();
  if (!raw) {
    message.textContent = "Leave blank for exact payment, or enter cash received for change.";
    message.classList.remove("is-error");
    return;
  }
  const amount = Number(raw);
  const total = Number(state.bill?.total || 0);
  if (!Number.isFinite(amount) || amount < 0) {
    message.textContent = "Enter a valid cash amount.";
    message.classList.add("is-error");
  } else if (amount < total) {
    message.textContent = `Short by ${money(total - amount)}.`;
    message.classList.add("is-error");
  } else {
    message.textContent = `Change due ${money(amount - total)}.`;
    message.classList.remove("is-error");
  }
}

async function loadTables() {
  const data = await api("/api/tables");
  state.tables = data.tables;
  renderTables();
}

async function loadMenu() {
  const includeUnavailable = state.staff?.role === "manager";
  const query = includeUnavailable ? "?include_unavailable=1" : "";
  const data = await api(`/api/menu${query}`);
  state.categories = data.categories;
  state.menu = data.items;
  renderCategories();
  renderMenu();
}

async function selectTable(tableNumber, orderId = null) {
  state.selectedTable = Number(tableNumber);
  renderTables();
  renderMenu();
  try {
    const query = orderId ? `&order_id=${encodeURIComponent(orderId)}` : "";
    const data = await api(`/api/order?table_number=${encodeURIComponent(tableNumber)}${query}`);
    setCurrentOrder(data);
  } catch (error) {
    toast(error.message, true);
  }
}

async function refreshSelectedOrder() {
  if (state.selectedTable === null) return;
  await loadTables();
  const orderId = state.order?.order_id;
  const query = orderId ? `&order_id=${encodeURIComponent(orderId)}` : "";
  const data = await api(`/api/order?table_number=${encodeURIComponent(state.selectedTable)}${query}`);
  setCurrentOrder(data);
}

async function refreshActiveOrders() {
  const data = await api("/api/orders/active");
  const container = document.querySelector("#active-orders");
  if (!data.orders.length) {
    container.innerHTML = '<p class="muted">No active orders.</p>';
    return;
  }
  container.innerHTML = data.orders.map((order) => {
    const next = order.status === "Pending" ? "Preparing" : order.status === "Preparing" ? "Served" : "";
    return `<article class="active-order-row">
      <div><strong>Table ${order.table_number} · Order #${order.order_id}</strong><small>${escapeHTML(order.status)} · ${money(order.total)}</small></div>
      <div class="active-order-actions">
        ${next ? `<button type="button" data-status-order="${order.order_id}" data-next-status="${next}">Mark ${next}</button>` : ""}
        <button type="button" class="cancel-order-action" data-cancel-order="${order.order_id}">Cancel</button>
      </div>
    </article>`;
  }).join("");
}

function renderQrLinks() {
  const container = document.querySelector("#qr-links-list");
  if (!container || state.staff?.role !== "manager") return;
  if (!state.tables.length) {
    container.innerHTML = '<p class="muted">No tables loaded.</p>';
    return;
  }
  container.innerHTML = state.tables.map((table) => {
    const token = table.qr_token || "";
    const url = `${window.location.origin}/customer?token=${encodeURIComponent(token)}`;
    return `<div class="qr-link-row">
      <div><strong>Table ${table.table_number}</strong><code>${escapeHTML(token)}</code></div>
      <div class="active-order-actions">
        <a href="/customer?token=${encodeURIComponent(token)}" target="_blank" rel="noopener">Open</a>
        <button type="button" data-copy-qr="${escapeHTML(url)}">Copy URL</button>
      </div>
    </div>`;
  }).join("");
}

function showStaffDialog() {
  const manager = state.staff?.role === "manager";
  document.querySelector("#login-view").hidden = Boolean(state.staff);
  document.querySelector("#manager-view").hidden = !state.staff;
  if (manager) {
    document.querySelector("#manager-welcome").textContent = `Signed in as ${state.staff.username} (manager).`;
    refreshActiveOrders().catch((error) => toast(error.message, true));
    loadMenu().catch((error) => toast(error.message, true));
    renderQrLinks();
  } else if (state.staff) {
    document.querySelector("#manager-welcome").textContent = `Signed in as ${state.staff.username} (${state.staff.role}).`;
  }
  document.querySelectorAll(".manager-block").forEach((section) => {
    section.hidden = !manager;
  });
  document.querySelector("#logout-button").hidden = !state.staff;
  if (!state.staff) {
    document.querySelector("#manager-view").hidden = true;
  }
  document.querySelector("#staff-dialog").showModal();
}

function updateStaffUi() {
  document.querySelector("#staff-label").textContent = state.staff
    ? `${state.staff.username} · ${state.staff.role}`
    : "Staff sign in";
  document.querySelector("#staff-button").classList.toggle("is-signed-in", Boolean(state.staff));
  const kitchenLink = document.querySelector("#kitchen-nav-link");
  if (kitchenLink) {
    kitchenLink.hidden = !(state.staff && (state.staff.role === "kitchen" || state.staff.role === "manager"));
  }
  renderTables();
  renderMenu();
  renderOrder();
}

function receiptMarkup(data) {
  const order = data.order;
  const bill = data.bill;
  const items = data.items.map((item) => `<div class="receipt-line"><span>${escapeHTML(item.name)}${item.temperature ? ` (${item.temperature})` : ""} × ${item.quantity}${item.note ? `<br><small>Note: ${escapeHTML(item.note)}</small>` : ""}</span><strong>${money(item.line_total)}</strong></div>`).join("");  return `<div class="receipt-meta"><span>Order number</span><strong>#${order.order_id}</strong></div>
    <div class="receipt-meta"><span>Table</span><strong>${state.selectedTable}</strong></div>
    <div class="receipt-meta"><span>Paid at</span><strong>${escapeHTML(order.paid_at || "")}</strong></div>
    <div class="receipt-divider"></div>${items}<div class="receipt-divider"></div>
    <div class="receipt-line"><span>Subtotal</span><strong>${money(bill.subtotal)}</strong></div>
    <div class="receipt-line"><span>Discount</span><strong>− ${money(bill.discount)}</strong></div>
    <div class="receipt-line"><span>Tax (6%)</span><strong>${money(bill.tax)}</strong></div>
    <div class="receipt-total"><span>Total</span><strong>${money(bill.total)}</strong></div>
    <div class="receipt-line"><span>Cash paid</span><strong>${money(data.payment.cash_paid)}</strong></div>
    <div class="receipt-line"><span>Change</span><strong>${money(data.payment.change_given)}</strong></div>
    <p class="receipt-thanks">Thank you for dining with us!</p>`;
}

// A missing photo is removed, so the drawing underneath shows instead.
document.addEventListener("error", (event) => {
  if (event.target.classList?.contains("item-photo")) event.target.remove();
}, true);

document.querySelector("#table-list").addEventListener("click", (event) => {
  const openLogin = event.target.closest("[data-open-login]");
  if (openLogin) {
    showStaffDialog();
    return;
  }
  const button = event.target.closest("[data-table]");
  if (button) selectTable(button.dataset.table);
});

document.querySelector("#table-order-tabs").addEventListener("click", (event) => {
  const button = event.target.closest("[data-select-order]");
  if (button && state.selectedTable) {
    selectTable(state.selectedTable, button.dataset.selectOrder);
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
  const editButton = event.target.closest("[data-edit-item]");
  const availabilityButton = event.target.closest("[data-toggle-item]");
  const deleteButton = event.target.closest("[data-delete-item]");
  try {
    if (addButton) {
      if (!state.selectedTable) throw new Error("Select a table before adding menu items.");
      const result = await api("/api/order/items", {
        method: "POST",
        body: JSON.stringify({ table_number: state.selectedTable, item_id: Number(addButton.dataset.add), quantity: 1, temperature: addButton.dataset.temperature || null })
      });
      setCurrentOrder(result);
      await loadTables();
      toast("Item added to the table order.");
    } else if (editButton) {
      const item = state.menu.find((entry) => Number(entry.item_id) === Number(editButton.dataset.editItem));
      if (!item) return;
      const form = document.querySelector("#menu-item-form");
      form.elements.item_id.value = item.item_id;
      form.elements.name.value = item.name;
      form.elements.category_id.value = item.category_id;
      form.elements.price.value = Number(item.price).toFixed(2);
      document.querySelector("#staff-dialog").showModal();
      document.querySelector("#manager-view").hidden = false;
      document.querySelector("#login-view").hidden = true;
    } else if (availabilityButton) {
      await api(`/api/menu/items/${availabilityButton.dataset.toggleItem}/availability`, {
        method: "PATCH",
        body: JSON.stringify({ is_available: availabilityButton.dataset.available !== "1" })
      });
      await loadMenu();
      toast("Menu availability updated.");
    } else if (deleteButton) {
      if (!window.confirm("Delete this menu item? Items used by previous orders cannot be deleted.")) return;
      await api(`/api/menu/items/${deleteButton.dataset.deleteItem}`, { method: "DELETE" });
      await loadMenu();
      toast("Menu item deleted.");
    }
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#cart-items").addEventListener("click", async (event) => {
  const remove = event.target.closest("[data-remove]");
  const step = event.target.closest("[data-step]");
  try {
    if (remove) {
      await api(`/api/order/items/${remove.dataset.remove}`, { method: "DELETE" });
      await refreshSelectedOrder();
      toast("Order item removed.");
    } else if (step) {
      const currentItem = state.items.find((item) => Number(item.order_item_id) === Number(step.dataset.line));
      if (!currentItem) return;
      const quantity = Number(currentItem.quantity) + Number(step.dataset.step);
      const updated = await api(`/api/order/items/${step.dataset.line}`, {
        method: "PATCH",
        body: JSON.stringify({ quantity })
      });
      setCurrentOrder(updated);
    }
  } catch (error) {
    toast(error.message, true);
  }
});

// Saved when the staff presses Enter or clicks elsewhere. The cart is not redrawn,
// so the next button click is not lost.
document.querySelector("#cart-items").addEventListener("change", async (event) => {
  const input = event.target.closest("[data-note]");
  if (!input) return;
  try {
    const saved = await api(`/api/order/items/${input.dataset.note}/note`, {
      method: "PATCH",
      body: JSON.stringify({ note: input.value })
    });
    const line = state.items.find((item) => item.order_item_id === saved.order_item_id);
    if (line) line.note = saved.note;
    toast("Note saved.");
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#cash-paid").addEventListener("input", updateChangePreview);
document.querySelector("#pay-button").addEventListener("click", async () => {
  const raw = document.querySelector("#cash-paid").value.trim();
  const value = raw || Number(state.bill?.total || 0).toFixed(2);
  if (!Number.isFinite(Number(value)) || Number(value) <= 0) {
    toast("Enter a valid cash amount.", true);
    return;
  }
  try {
    const data = await api(`/api/orders/${state.order.order_id}/pay`, {
      method: "POST",
      body: JSON.stringify({ cash_paid: value })
    });
    document.querySelector("#receipt-content").innerHTML = receiptMarkup(data);
    document.querySelector("#receipt-dialog").showModal();
    document.querySelector("#cash-paid").value = "";
    await refreshSelectedOrder();
    toast("Payment complete! Order finished and table released.");
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#cancel-order").addEventListener("click", async () => {
  if (!state.order?.order_id) return;
  try {
    await api(`/api/orders/${state.order.order_id}`, { method: "DELETE" });
    await refreshSelectedOrder();
    toast("Order cancelled and table status updated.");
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#staff-button").addEventListener("click", showStaffDialog);
document.querySelector("#login-form").addEventListener("submit", async (event) => {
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
    document.querySelector("#staff-dialog").close();
    if (state.staff.role === "kitchen") {
      window.location.href = "/kitchen";
      return;
    }
    updateStaffUi();
    toast(`Signed in as ${state.staff.role}.`);
    if (isPosStaff()) await loadTables();
    if (state.staff.role === "manager") {
      await loadMenu();
      renderQrLinks();
    }
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#logout-button").addEventListener("click", async () => {
  try {
    await api("/api/logout", { method: "POST" });
    state.staff = null;
    state.tables = [];
    state.selectedTable = null;
    state.order = null;
    state.items = [];
    state.bill = null;
    state.tableOrders = [];
    updateStaffUi();
    await loadMenu();
    document.querySelector("#staff-dialog").close();
    toast("Signed out.");
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#qr-links-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy-qr]");
  if (!button) return;
  try {
    await navigator.clipboard.writeText(button.dataset.copyQr);
    toast("Table QR URL copied.");
  } catch {
    toast("Copy failed. Use the Open link instead.", true);
  }
});

document.querySelector("#menu-item-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const payload = {
    name: form.elements.name.value.trim(),
    category_id: Number(form.elements.category_id.value),
    price: form.elements.price.value
  };
  const itemId = form.elements.item_id.value;
  try {
    await api(itemId ? `/api/menu/items/${itemId}` : "/api/menu/items", {
      method: itemId ? "PATCH" : "POST",
      body: JSON.stringify(payload)
    });
    form.reset();
    form.elements.item_id.value = "";
    await loadMenu();
    toast(itemId ? "Menu item updated." : "Menu item added.");
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector("#reset-item-form").addEventListener("click", () => {
  const form = document.querySelector("#menu-item-form");
  form.reset();
  form.elements.item_id.value = "";
});
document.querySelector("#refresh-orders").addEventListener("click", () => {
  refreshActiveOrders().catch((error) => toast(error.message, true));
});
document.querySelector("#active-orders").addEventListener("click", async (event) => {
  const statusButton = event.target.closest("[data-status-order]");
  const cancelButton = event.target.closest("[data-cancel-order]");
  try {
    if (statusButton) {
      await api(`/api/orders/${statusButton.dataset.statusOrder}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: statusButton.dataset.nextStatus })
      });
      await refreshActiveOrders();
      if (state.selectedTable) await refreshSelectedOrder();
      toast(`Order marked ${statusButton.dataset.nextStatus}.`);
    } else if (cancelButton) {
      await api(`/api/orders/${cancelButton.dataset.cancelOrder}`, { method: "DELETE" });
      await refreshActiveOrders();
      await loadTables();
      if (state.selectedTable) await refreshSelectedOrder();
      toast("Order cancelled.");
    }
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelectorAll("[data-close]").forEach((button) => {
  button.addEventListener("click", () => document.getElementById(button.dataset.close).close());
});
document.querySelector("#print-receipt").addEventListener("click", () => window.print());
document.querySelectorAll("dialog.modal").forEach((dialog) => {
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
});

async function initialize() {
  try {
    const [menuData, staffData] = await Promise.all([
      api("/api/menu"), api("/api/me")
    ]);
    state.categories = menuData.categories;
    state.menu = menuData.items;
    state.staff = staffData.staff;
    renderCategories();
    updateStaffUi();
    if (isPosStaff()) {
      await loadTables();
      if (state.staff.role === "manager") renderQrLinks();
    }
  } catch (error) {
    document.querySelector("#table-list").innerHTML = `<p class="load-error">${escapeHTML(error.message)} Start MariaDB and check DB settings.</p>`;
    document.querySelector("#menu-grid").innerHTML = '<p class="load-error">Could not load menu data.</p>';
    toast(error.message, true);
  }
}

initialize();
