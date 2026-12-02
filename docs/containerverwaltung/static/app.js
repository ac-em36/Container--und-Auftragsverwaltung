import { demoApi, isBrowserDemo } from "./browser-demo.js";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));

const paths = {
  recycle: '<path d="m8 4 3-2 3 5M11 2l-4 7M20 9l2 3-3 4m3-4h-8M6 21H3l-1-5m1 5 4-7"/><path d="M16 4a8 8 0 0 1 4 3M19 18a8 8 0 0 1-8 3M3 12a8 8 0 0 1 2-5"/>',
  building: '<path d="M4 21V4h12v17M16 9h4v12M2 21h20M8 8h4M8 12h4M8 16h4"/>',
  orders: '<rect x="4" y="4" width="16" height="17" rx="2"/><path d="M8 2v4m8-4v4M8 10h8M8 14h8M8 18h4"/>',
  container: '<path d="M2 9h20l-2 10H4L2 9Zm3 0V5h14v4M7 12v4m5-4v4m5-4v4M5 21h2m10 0h2"/>',
  leaf: '<path d="M20 3C10 2 3 6 4 13s9 8 13 3c3-4 2-8 3-13ZM4 21l10-10M6 16v-5m3 5h5"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 11h18m-13 4h2m4 0h2m-8 3h2"/>',
  truck: '<path d="M2 5h12v12H2V5Zm12 5h4l4 4v3h-8M14 14h8"/><circle cx="6" cy="18" r="2"/><circle cx="18" cy="18" r="2"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
  download: '<path d="M12 3v12m-4-4 4 4 4-4M4 16v5h16v-5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v.1"/>',
  'chevron-right': '<path d="m9 5 7 7-7 7"/>',
  'chevron-left': '<path d="m15 5-7 7 7 7"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  edit: '<path d="m14 5 5 5M4 20l5-1L21 7a2 2 0 0 0-5-5L4 14v6ZM4 20h16"/>',
};
function icon(name) {
  return `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.info}</svg>`;
}
function renderIcons(root = document) {
  $$('[data-icon]', root).forEach((node) => {
    if (node.className) {
      node.innerHTML = icon(node.dataset.icon);
      delete node.dataset.icon;
    } else {
      node.replaceWith(document.createRange().createContextualFragment(icon(node.dataset.icon)));
    }
  });
}
renderIcons();

const dateFormatter = new Intl.DateTimeFormat("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
const timeFormatter = new Intl.DateTimeFormat("de-DE", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" });
const parseDate = (value) => new Date(`${value}T12:00:00`);
const formatDate = (value) => dateFormatter.format(parseDate(value));
const state = {
  options: null, summary: null, page: 1, pageSize: 8, total: 0, items: [],
  q: "", status: "", size: "", due: "all", sort: "next_date",
  editing: null, detail: null, listRequest: 0, detailRequest: 0, searchTimer: null,
};
let toastTimer;
function toast(message, error = false) {
  clearTimeout(toastTimer);
  const element = $("#toast");
  element.textContent = message;
  element.classList.toggle("error", error);
  element.hidden = false;
  toastTimer = setTimeout(() => { element.hidden = true; }, error ? 7500 : 4000);
}

async function api(path, { method = "GET", body, ...rest } = {}) {
  if (isBrowserDemo) return demoApi(path, { method, body });
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
      ...rest,
    });
  } catch {
    throw new Error("Keine Verbindung zum Server. Prüfe, ob die Anwendung noch läuft.");
  }
  let data;
  try { data = await response.json(); } catch { throw new Error("Der Server hat eine unerwartete Antwort gesendet."); }
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Die Anfrage konnte nicht verarbeitet werden.");
  return data;
}

function queryParams(page = state.page, pageSize = state.pageSize) {
  const params = new URLSearchParams({ page, page_size: pageSize, sort: state.sort, due: state.due });
  if (state.q) params.set("q", state.q);
  if (state.status) params.set("status", state.status);
  if (state.size) params.set("size", state.size);
  return params;
}
const statusBadge = (status) => `<span class="status-badge status-${escapeHtml(status)}">${escapeHtml(state.options.statuses[status])}</span>`;

function dateHint(order, type) {
  const relevant = (type === "delivery" && order.status === "planned") || (type === "pickup" && order.status === "delivered");
  if (!relevant) return "";
  const date = order[`${type}_date`];
  if (date < state.options.today) return '<span class="date-hint is-overdue">Überfällig</span>';
  if (date === state.options.today) return '<span class="date-hint is-today">Heute</span>';
  return "";
}

function renderRows() {
  $("#order-rows").innerHTML = state.items.map((order) => `
    <tr>
      <td><button class="order-link" data-order="${order.id}" aria-label="${escapeHtml(order.number)} · ${escapeHtml(order.customer)} öffnen"><span class="order-number">${escapeHtml(order.number)}</span><span class="customer" title="${escapeHtml(order.customer)}">${escapeHtml(order.customer)}</span><span class="order-city">${escapeHtml(order.postal_code)} ${escapeHtml(order.city)}</span></button></td>
      <td><div class="container-cell">${icon("container")}<span class="size-label">${order.container_size} m³</span></div><span class="waste-label">${escapeHtml(order.waste_type)}</span></td>
      <td class="date-cell">${formatDate(order.delivery_date)}${dateHint(order, "delivery")}</td>
      <td class="date-cell">${formatDate(order.pickup_date)}${dateHint(order, "pickup")}</td>
      <td>${statusBadge(order.status)}</td>
      <td><button class="icon-button" data-order="${order.id}" aria-label="Details für ${escapeHtml(order.number)} öffnen">${icon("chevron-right")}</button></td>
    </tr>`).join("");
  $("#table-container").hidden = state.items.length === 0;
  $(".mobile-table-hint").hidden = state.items.length === 0;
  $("#empty-state").hidden = state.items.length !== 0;
  const filtered = state.q || state.status || state.size || state.due !== "all";
  $("#empty-message").textContent = filtered
    ? "Versuche es mit einem anderen Suchbegriff oder passe deine Filter an."
    : "Lege deinen ersten Containerauftrag an. Kunde, Containergröße und Termine genügen für den Start.";
  $("#reset-filters").hidden = !filtered;
  $("#result-count").textContent = state.total;
  $("#filter-description").textContent = `${state.total} ${state.total === 1 ? "Auftrag" : "Aufträge"}${filtered ? " mit diesen Filtern" : " insgesamt"}`;
  const from = state.total ? (state.page - 1) * state.pageSize + 1 : 0;
  const to = Math.min(state.page * state.pageSize, state.total);
  $("#pagination-label").textContent = `${from}–${to} von ${state.total} Aufträgen`;
  $("#page-label").textContent = `Seite ${state.page}`;
  $("#previous-page").disabled = state.page <= 1;
  $("#next-page").disabled = state.page * state.pageSize >= state.total;
}

async function loadOrders() {
  const request = ++state.listRequest;
  $("#table-container").setAttribute("aria-busy", "true");
  try {
    const data = await api(`/orders?${queryParams()}`);
    if (request !== state.listRequest) return;
    if (data.total && !data.items.length && state.page > 1) {
      state.page = Math.ceil(data.total / state.pageSize);
      return loadOrders();
    }
    state.items = data.items;
    state.total = data.total;
    renderRows();
    $("#load-error").hidden = true;
  } catch (error) {
    if (request !== state.listRequest) return;
    $("#load-error-message").textContent = error.message;
    $("#load-error").hidden = false;
  } finally {
    if (request === state.listRequest) $("#table-container").setAttribute("aria-busy", "false");
  }
}

async function loadSummary() {
  const summary = await api("/summary");
  state.summary = summary;
  $("#stat-active").textContent = summary.active;
  $("#stat-planned").textContent = summary.counts.planned;
  $("#stat-delivered").textContent = summary.counts.delivered;
  $("#stat-today").textContent = summary.today_count;
  $("#nav-count").textContent = summary.total;
  $("#overdue-count").textContent = summary.overdue;
  $("#upcoming-list").innerHTML = summary.upcoming.length ? summary.upcoming.map((order) => {
    const date = parseDate(order.task_date);
    const today = order.task_date === state.options.today;
    return `<button class="upcoming-item" data-order="${order.id}" aria-label="${order.status === "planned" ? "Lieferung" : "Abholung"} ${formatDate(order.task_date)} · ${escapeHtml(order.customer)} öffnen">
      <span class="day-tile ${today ? "today" : ""}"><span>${today ? "Heute" : date.toLocaleDateString("de-DE", { weekday: "short" })}</span><strong>${date.getDate()}</strong></span>
      <span><span class="upcoming-customer">${escapeHtml(order.customer)}</span><span class="upcoming-action">${icon(order.status === "planned" ? "truck" : "container")}${order.status === "planned" ? "Lieferung" : "Abholung"} · ${order.container_size} m³</span></span>
    </button>`;
  }).join("") : '<p class="muted">Keine anstehenden Termine. Alle offenen Aufträge findest du in der Übersicht.</p>';
}

async function refresh() {
  const results = await Promise.allSettled([loadOrders(), loadSummary()]);
  if (results[1].status === "rejected") toast(results[1].reason.message, true);
}

function updateFilters() {
  clearTimeout(state.searchTimer);
  state.q = $("#search").value.trim();
  state.status = $("#status-filter").value;
  state.size = $("#size-filter").value;
  state.sort = $("#sort").value;
  state.page = 1;
  loadOrders();
}

$("#search").addEventListener("input", () => {
  ++state.listRequest;
  clearTimeout(state.searchTimer);
  state.searchTimer = setTimeout(updateFilters, 250);
});
[$("#status-filter"), $("#size-filter"), $("#sort")].forEach((element) => element.addEventListener("change", updateFilters));
$$('[data-due]').forEach((button) => button.addEventListener("click", () => {
  state.due = button.dataset.due;
  $$('[data-due]').forEach((tab) => {
    const active = tab === button;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-pressed", active);
  });
  updateFilters();
}));
$("#reset-filters").addEventListener("click", () => {
  $("#search").value = "";
  $("#status-filter").value = "";
  $("#size-filter").value = "";
  $('[data-due="all"]').click();
});
$("#previous-page").addEventListener("click", () => { if (state.page > 1) { state.page--; loadOrders(); } });
$("#next-page").addEventListener("click", () => { if (state.page * state.pageSize < state.total) { state.page++; loadOrders(); } });
$("#retry").addEventListener("click", initialize);

$$('dialog').forEach((dialog) => {
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) {
      const rect = dialog.getBoundingClientRect();
      if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
    }
  });
});
document.addEventListener("click", (event) => {
  const close = event.target.closest("[data-close]");
  if (close) document.getElementById(close.dataset.close).close();
  const orderButton = event.target.closest("[data-order]");
  if (orderButton) openDetail(Number(orderButton.dataset.order));
});
$("#detail-dialog").addEventListener("close", () => { ++state.detailRequest; });

function showForm(order = null, size = null) {
  state.editing = order;
  const form = $("#order-form");
  form.reset();
  $("#form-error").hidden = true;
  $("#dialog-title").textContent = order ? `Auftrag ${order.number} bearbeiten` : "Neuer Auftrag";
  $("#save-order").innerHTML = `${icon("check")}${order ? "Änderungen speichern" : "Auftrag anlegen"}`;
  if (order) {
    $$('input[name],select[name],textarea[name]', form).forEach((input) => { input.value = order[input.name] ?? ""; });
  } else {
    form.elements.container_size.value = size || 7;
    form.elements.delivery_date.value = state.options.today;
    const pickup = parseDate(state.options.today);
    pickup.setDate(pickup.getDate() + 7);
    form.elements.pickup_date.value = `${pickup.getFullYear()}-${String(pickup.getMonth() + 1).padStart(2, "0")}-${String(pickup.getDate()).padStart(2, "0")}`;
  }
  validateFormDates();
  $("#order-dialog").showModal();
  form.elements.customer.focus();
}
function validateFormDates() {
  const form = $("#order-form");
  const delivery = form.elements.delivery_date;
  const pickup = form.elements.pickup_date;
  pickup.min = delivery.value;
  pickup.setCustomValidity(pickup.value && delivery.value && pickup.value < delivery.value
    ? "Das Abholdatum darf nicht vor dem Lieferdatum liegen." : "");
}
$$('[name="delivery_date"],[name="pickup_date"]').forEach((input) => input.addEventListener("input", validateFormDates));
$("#new-order").addEventListener("click", () => showForm());

$("#order-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  validateFormDates();
  if (!form.reportValidity()) return;
  const editing = state.editing;
  const payload = Object.fromEntries(new FormData(form));
  payload.container_size = Number(payload.container_size);
  if (editing) payload.version = editing.version;
  $("#save-order").disabled = true;
  $("#form-error").hidden = true;
  try {
    const result = await api(editing ? `/orders/${editing.id}` : "/orders", { method: editing ? "PUT" : "POST", body: payload });
    $("#order-dialog").close();
    toast(editing ? `${result.number} wurde aktualisiert.` : `${result.number} wurde angelegt.`);
    await refresh();
    if (editing) await openDetail(result.id);
  } catch (error) {
    $("#form-error").textContent = error.message;
    $("#form-error").hidden = false;
    $("#form-error").scrollIntoView({ block: "nearest" });
  } finally {
    $("#save-order").disabled = false;
  }
});

const nextAction = { delivered: "Als gestellt markieren", collected: "Als abgeholt markieren", completed: "Auftrag abschließen" };
async function openDetail(orderId) {
  const request = ++state.detailRequest;
  try {
    const order = await api(`/orders/${orderId}`);
    if (request !== state.detailRequest) return;
    state.detail = order;
    const terminal = ["completed", "cancelled"].includes(order.status);
    const next = state.options.transitions[order.status].find((status) => status !== "cancelled");
    $("#detail-content").innerHTML = `
      <div class="dialog-header"><div><span class="eyebrow">AUFTRAGSDETAILS</span><div class="detail-heading-row"><h2 id="detail-title">${escapeHtml(order.number)}</h2>${statusBadge(order.status)}</div></div><button class="icon-button" data-close="detail-dialog" aria-label="Auftragsdetails schließen">${icon("close")}</button></div>
      <div class="dialog-body">
        <div id="detail-error" class="form-error" role="alert" hidden></div>
        <div id="cancel-confirm" class="cancel-confirm" hidden><strong>Auftrag wirklich stornieren?</strong><p>Der Auftrag bleibt zur Dokumentation erhalten und kann anschließend nicht mehr bearbeitet werden.</p><div><button class="button danger-button" id="confirm-cancel">Ja, stornieren</button><button class="button secondary" id="keep-order">Auftrag behalten</button></div></div>
        <h3 class="detail-customer">${escapeHtml(order.customer)}</h3>
        <p class="detail-address">${escapeHtml(order.street)}<br>${escapeHtml(order.postal_code)} ${escapeHtml(order.city)}</p>
        <dl class="detail-info-grid">
          <div><dt>Containergröße</dt><dd>${order.container_size} m³</dd></div><div><dt>Abfallart</dt><dd>${escapeHtml(order.waste_type)}</dd></div>
          <div><dt>Geplante Lieferung</dt><dd>${formatDate(order.delivery_date)}</dd></div><div><dt>Geplante Abholung</dt><dd>${formatDate(order.pickup_date)}</dd></div>
          <div><dt>Ansprechperson</dt><dd>${escapeHtml(order.contact || "Nicht angegeben")}</dd></div><div><dt>Telefon</dt><dd>${escapeHtml(order.phone || "Nicht angegeben")}</dd></div>
        </dl>
        ${order.notes ? `<section class="detail-notes"><h3>Hinweise zum Auftrag</h3><p>${escapeHtml(order.notes)}</p></section>` : ""}
        <h3 class="history-heading">Auftragsverlauf</h3><ol class="history">${order.history.map((event) => `<li>${escapeHtml(event.message)}<time datetime="${escapeHtml(event.created_at)}">${timeFormatter.format(new Date(event.created_at))}</time></li>`).join("")}</ol>
      </div>
      <div class="dialog-footer"><div class="detail-actions">
        ${terminal ? `<p class="terminal-note">Dieser Auftrag ist ${order.status === "completed" ? "abgeschlossen" : "storniert"}.</p><button class="button secondary" data-close="detail-dialog">Schließen</button>` : `
          ${order.status === "planned" ? '<button id="cancel-order" class="button danger-text">Stornieren</button>' : '<span></span>'}
          <div><button class="button secondary" id="edit-order">${icon("edit")}Bearbeiten</button>${next ? `<button class="button primary" id="advance-status" data-next="${next}">${icon("check")}${nextAction[next]}</button>` : ""}</div>`}
      </div></div>`;
    if (!$("#detail-dialog").open) $("#detail-dialog").showModal();
    $("#edit-order")?.addEventListener("click", () => {
      $("#detail-dialog").close();
      showForm(order);
    });
    $("#advance-status")?.addEventListener("click", () => changeStatus(order, next));
    $("#cancel-order")?.addEventListener("click", () => {
      $("#cancel-confirm").hidden = false;
      $("#confirm-cancel").focus();
      $("#cancel-confirm").scrollIntoView({ block: "nearest" });
    });
    $("#keep-order").addEventListener("click", () => { $("#cancel-confirm").hidden = true; $("#cancel-order").focus(); });
    $("#confirm-cancel").addEventListener("click", () => changeStatus(order, "cancelled"));
  } catch (error) {
    if (request === state.detailRequest) toast(error.message, true);
  }
}

async function changeStatus(order, status) {
  $$("button", $("#detail-content")).forEach((button) => { button.disabled = true; });
  try {
    await api(`/orders/${order.id}/status`, { method: "PATCH", body: { status, version: order.version } });
    toast(`Status geändert: ${state.options.statuses[status]}.`);
    await openDetail(order.id);
    await refresh();
  } catch (error) {
    $("#detail-error").textContent = error.message;
    $("#detail-error").hidden = false;
    $("#detail-error").scrollIntoView({ block: "nearest" });
  } finally {
    $$("button", $("#detail-content")).forEach((button) => { button.disabled = false; });
  }
}

function navigate() {
  const containers = location.hash === "#containers";
  $("#orders-view").hidden = containers;
  $("#containers-view").hidden = !containers;
  $("#nav-orders").classList.toggle("active", !containers);
  $("#nav-containers").classList.toggle("active", containers);
  $("#nav-orders").setAttribute("aria-current", containers ? "false" : "page");
  $("#nav-containers").setAttribute("aria-current", containers ? "page" : "false");
  $("#breadcrumb-current").textContent = containers ? "Containergrößen" : "Aufträge";
}
window.addEventListener("hashchange", navigate);
navigate();

function renderContainers() {
  const descriptions = {
    3: "Kompakt für kleinere Renovierungen und überschaubare Mengen.",
    5: "Für Gartenprojekte und kleinere Arbeiten rund ums Haus.",
    7: "Die vielseitige Größe für Renovierung und Innenausbau.",
    10: "Mehr Platz für umfangreichere Bau- und Sanierungsarbeiten.",
    20: "Großes Volumen für Baustellen und gewerbliche Aufträge.",
    30: "Für größere Materialmengen und umfangreiche Projekte.",
    40: "Maximales Beispielvolumen für große Entsorgungsaufgaben.",
  };
  $("#container-cards").innerHTML = state.options.container_sizes.map((size) => `<article class="container-card"><div class="container-illustration">${icon("container")}</div><h2>${size} m³ Container</h2><p>${descriptions[size]}</p><button class="button secondary" data-create-size="${size}">${icon("plus")}Auftrag anlegen</button></article>`).join("");
  $$('[data-create-size]').forEach((button) => button.addEventListener("click", () => showForm(null, Number(button.dataset.createSize))));
}

$("#export").addEventListener("click", async () => {
  const button = $("#export");
  button.disabled = true;
  try {
    const params = queryParams(1, 100);
    const first = await api(`/orders?${params}`);
    const orders = [...first.items];
    for (let page = 2; page <= Math.ceil(first.total / 100); page++) {
      params.set("page", page);
      const data = await api(`/orders?${params}`);
      orders.push(...data.items);
    }
    const csvCell = (value) => {
      let text = String(value ?? "");
      if (/^[\s]*[=+@-]/.test(text)) text = `'${text}`;
      return `"${text.replaceAll('"', '""')}"`;
    };
    const rows = [["Auftragsnummer", "Kunde", "Ansprechperson", "Telefon", "Straße", "PLZ", "Ort", "Container (m³)", "Abfallart", "Lieferdatum", "Abholdatum", "Status", "Notizen"],
      ...orders.map((o) => [o.number, o.customer, o.contact, o.phone, o.street, o.postal_code, o.city, o.container_size, o.waste_type, o.delivery_date, o.pickup_date, state.options.statuses[o.status], o.notes])];
    const blob = new Blob(["\uFEFF" + rows.map((row) => row.map(csvCell).join(";")).join("\r\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `containerauftraege-${state.options.today}.csv`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(`${orders.length} ${orders.length === 1 ? "Auftrag exportiert" : "Aufträge exportiert"}.`);
  } catch (error) { toast(error.message, true); }
  finally { button.disabled = false; }
});

async function initialize() {
  $("#new-order").disabled = true;
  $("#export").disabled = true;
  try {
    state.options = await api("/options");
    $("#header-date").textContent = parseDate(state.options.today).toLocaleDateString("de-DE", { weekday: "short", day: "2-digit", month: "long", year: "numeric" });
    const selectedStatus = $("#status-filter").value;
    const selectedSize = $("#size-filter").value;
    $("#status-filter").innerHTML = '<option value="">Alle Status</option>' + Object.entries(state.options.statuses).map(([value, label]) => `<option value="${value}">${label}</option>`).join("");
    $("#size-filter").innerHTML = '<option value="">Alle Größen</option>' + state.options.container_sizes.map((size) => `<option value="${size}">${size} m³</option>`).join("");
    $("#status-filter").value = selectedStatus;
    $("#size-filter").value = selectedSize;
    $("#form-size").innerHTML = state.options.container_sizes.map((size) => `<option value="${size}">${size} m³</option>`).join("");
    $("#form-waste").innerHTML = state.options.waste_types.map((waste) => `<option>${escapeHtml(waste)}</option>`).join("");
    renderContainers();
    await refresh();
    $("#new-order").disabled = false;
    $("#export").disabled = false;
  } catch (error) {
    $("#load-error-message").textContent = error.message;
    $("#load-error").hidden = false;
    $("#filter-description").textContent = "Keine Verbindung zur Anwendung";
  }
}

initialize();
