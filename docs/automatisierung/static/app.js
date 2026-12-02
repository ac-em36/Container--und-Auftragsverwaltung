import { demoApi, isBrowserDemo, downloadJson } from "./browser-demo.js";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
const paths = {
  cycle: '<path d="M5 8a8 8 0 0 1 14 0m0-5v5h-5M19 16a8 8 0 0 1-14 0m0 5v-5h5"/>',
  layers: '<path d="m12 3 10 5-10 5L2 8l10-5Zm-10 9 10 5 10-5M2 16l10 5 10-5"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  orders: '<rect x="4" y="4" width="16" height="17" rx="2"/><path d="M8 2v4m8-4v4M8 10h8M8 14h8M8 18h4"/>',
  tag: '<path d="M3 3h8l10 10-8 8L3 11V3Z"/><circle cx="7.5" cy="7.5" r="1"/>',
  history: '<path d="M3 11a9 9 0 1 1 3 8M3 4v7h7M12 7v5l3 2"/>',
  connection: '<rect x="8" y="2" width="8" height="6" rx="1"/><rect x="2" y="16" width="8" height="6" rx="1"/><rect x="14" y="16" width="8" height="6" rx="1"/><path d="M12 8v4M6 16v-4h12v4"/>',
  shield: '<path d="m12 2 8 3v6c0 5-8 11-8 11S4 16 4 11V5l8-3Z"/><path d="m8 11 3 3 5-6"/>',
  beaker: '<path d="M8 2h8M9 2v7l-6 10a2 2 0 0 0 2 3h14a2 2 0 0 0 2-3L15 9V2M7 14h10"/>',
  play: '<path d="m8 4 12 8-12 8V4Z"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  warning: '<path d="m12 3 10 18H2L12 3Zm0 6v5m0 3v.1"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
  document: '<path d="M14 2H5v20h14V7l-5-5Zm0 0v5h5M8 11h8M8 15h8M8 18h5"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  settings: '<path d="M4 7h16M4 17h16"/><circle cx="8" cy="7" r="3"/><circle cx="16" cy="17" r="3"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v.1"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  chevron: '<path d="m9 5 7 7-7 7"/>',
  edit: '<path d="m14 5 5 5M4 20l5-1L21 7a2 2 0 0 0-5-5L4 14v6ZM4 20h16"/>',
  download: '<path d="M12 3v12m-4-4 4 4 4-4M4 16v5h16v-5"/>',
};
const icon = (name) => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.info}</svg>`;
$$('[data-icon]').forEach((node) => { node.innerHTML = icon(node.dataset.icon); });

const state = { options: null, overview: null, orders: [], tariffs: [], events: [], runs: [], receipts: [], billing: "all", editingOrder: null, editingTariff: null, detailId: null, detailRequest: 0, loadRequest: 0, busy: false };
const euros = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" });
const formatMoney = (cents) => cents == null ? "—" : euros.format(cents / 100);
const formatDate = (value) => value ? new Intl.DateTimeFormat("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" }).format(new Date(`${value}T12:00:00`)) : "Fehlt";
const formatTime = (value) => value ? new Intl.DateTimeFormat("de-DE", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" }).format(new Date(value)) : "–";
const billBadge = (value) => `<span class="badge ${esc(value)}">${esc(state.options.draft_statuses[value] || value)}</span>`;
let toastTimer;

function toast(message, error = false) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  $("#toast").classList.toggle("error", error);
  $("#toast").hidden = false;
  toastTimer = setTimeout(() => { $("#toast").hidden = true; }, error ? 8000 : 4500);
}

async function api(path, { method = "GET", body } = {}) {
  if (isBrowserDemo) return demoApi(path, { method, body });
  let response;
  try {
    response = await fetch(`/api${path}`, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
  } catch {
    throw new Error("Keine Verbindung zum lokalen Server. Bitte prüfen, ob das Startfenster noch geöffnet ist.");
  }
  let data;
  try { data = await response.json(); } catch { throw new Error("Die Antwort des Servers konnte nicht gelesen werden."); }
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Die Anfrage konnte nicht verarbeitet werden.");
  return data;
}

function renderWorklist() {
  const query = $("#worklist-search").value.trim().toLocaleLowerCase("de-DE");
  const eligible = state.orders.filter((order) => order.status === "completed" || order.draft_id);
  const filtered = eligible.filter((order) => (state.billing === "all" || order.billing_status === state.billing) && matches(order, query));
  $("#worklist-total").textContent = eligible.length;
  $("#worklist-counter").textContent = `${filtered.length} ${filtered.length === 1 ? "Auftrag" : "Aufträge"}`;
  $("#worklist-rows").innerHTML = filtered.length ? filtered.map((order) => `<tr>
    <td>${orderLink(order)}</td><td>${order.container_size} m³ Container<span class="secondary-text">${esc(order.waste_type)}</span></td>
    <td class="money">${formatMoney(order.total_cents)}</td><td>${billBadge(order.billing_status)}${order.issues.length ? `<span class="issue-hint" title="${esc(order.issues.join(" "))}">${esc(order.issues[0])}</span>` : ""}</td>
    <td><button class="icon-button" data-open-order="${order.id}" aria-label="${esc(order.number)} öffnen">${icon("chevron")}</button></td></tr>`).join("") : `<tr><td colspan="5" class="empty-cell">Keine passenden Aufträge. Passe deine Suche oder den Prüfstatus an.</td></tr>`;
  $$('[data-billing]').forEach((button) => {
    const active = button.dataset.billing === state.billing;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active);
  });
}

function matches(order, query) {
  return `${order.number} ${order.customer_name} ${order.customer_number} ${order.waste_type}`.toLocaleLowerCase("de-DE").includes(query);
}

function orderLink(order) {
  return `<button class="order-button" data-open-order="${order.id}" aria-label="${esc(order.number)} · ${esc(order.customer_name || "Kundenname fehlt")} öffnen"><span class="order-number">${esc(order.number)}</span><span class="customer-name" title="${esc(order.customer_name)}">${esc(order.customer_name || "Kundenname fehlt")}</span></button>`;
}

function renderOrders() {
  const query = $("#orders-search").value.trim().toLocaleLowerCase("de-DE");
  const status = $("#order-status").value;
  const filtered = state.orders.filter((order) => (!status || order.status === status) && matches(order, query));
  $("#orders-rows").innerHTML = filtered.length ? filtered.map((order) => `<tr><td>${orderLink(order)}</td><td>${order.customer_number ? esc(order.customer_number) : '<span class="missing-value">Fehlt</span>'}</td><td>${order.container_size} m³<span class="secondary-text">${esc(order.waste_type)}</span></td><td>${formatDate(order.delivery_date)}<span class="secondary-text">bis ${formatDate(order.pickup_date)}</span></td><td><span class="badge neutral">${esc(state.options.order_statuses[order.status])}</span></td><td><button class="icon-button" data-open-order="${order.id}" aria-label="${esc(order.number)} öffnen">${icon("chevron")}</button></td></tr>`).join("") : '<tr><td colspan="6" class="empty-cell">Keine passenden Aufträge gefunden.</td></tr>';
}

function renderTariffs() {
  const price = (value) => value == null ? '<span class="missing-value">Preis fehlt</span>' : `<span class="money">${formatMoney(value)}</span>`;
  $("#tariff-rows").innerHTML = state.tariffs.length ? state.tariffs.map((tariff) => `<tr><td><strong>${tariff.container_size} m³ Container</strong><span class="secondary-text">${esc(tariff.waste_type)}</span></td><td>${price(tariff.delivery_cents)}<span class="secondary-text">${esc(tariff.delivery_code)}</span></td><td>${price(tariff.pickup_cents)}<span class="secondary-text">${esc(tariff.pickup_code)}</span></td><td>${price(tariff.disposal_cents)}<span class="secondary-text">${esc(tariff.disposal_code)}</span></td><td><span class="badge ${tariff.complete ? "ready" : "blocked"}">${tariff.complete ? "Vollständig" : "Preis ergänzen"}</span></td><td><button class="icon-button" data-edit-tariff="${tariff.id}" aria-label="Tarif ${tariff.container_size} m³ ${esc(tariff.waste_type)} bearbeiten">${icon("edit")}</button></td></tr>`).join("") : '<tr><td colspan="6" class="empty-cell">Noch keine Tarife hinterlegt. Ergänze einen ersten Beispieltarif.</td></tr>';
}

function renderJournal() {
  $("#run-rows").innerHTML = state.runs.length ? state.runs.map((run) => `<tr><td>${formatTime(run.started_at)}</td><td><span class="badge neutral">${run.source === "scheduled" ? "Zeitplan" : "Manuell"}</span></td>${["scanned", "created", "changed", "unchanged", "blocked"].map((key) => `<td>${run[key]}</td>`).join("")}</tr>`).join("") : '<tr><td colspan="7" class="empty-cell">Noch kein Prüflauf. Starte die Automatisierung über „Jetzt prüfen“.</td></tr>';
  const level = $("#event-level").value;
  const filtered = state.events.filter((event) => !level || event.level === level);
  $("#event-list").innerHTML = filtered.length ? filtered.map((event) => `<article class="event-item"><span class="event-symbol ${esc(event.level)}">${icon(event.level === "error" ? "close" : event.level === "warning" ? "warning" : "check")}</span><div><p>${esc(event.message)}</p><time datetime="${esc(event.created_at)}">${formatTime(event.created_at)}${event.order_number ? ` · ${esc(event.order_number)}` : ""}</time></div></article>`).join("") : '<p class="empty-cell">Keine Ereignisse für diese Auswahl.</p>';
}

function renderReceipts() {
  $("#receipt-count").textContent = state.receipts.length;
  $("#fail-next").checked = state.overview.demo_fail_next;
  $("#receipt-rows").innerHTML = state.receipts.length ? state.receipts.map((receipt) => `<tr><td><strong>${esc(receipt.number)}</strong><span class="secondary-text">Entwurf · Simulation</span></td><td>${esc(receipt.external_reference)}</td><td>${esc(receipt.package.header.customerNumber)}</td><td class="money">${formatMoney(receipt.total_cents)}</td><td>${formatTime(receipt.received_at)}</td><td><button class="icon-button" data-receipt="${esc(receipt.id)}" aria-label="${esc(receipt.number)} ansehen">${icon("chevron")}</button></td></tr>`).join("") : '<tr><td colspan="6" class="empty-cell">Noch keine Entwürfe empfangen. Prüfe einen Auftrag, gib den Vorschlag frei und übertrage ihn anschließend in die Demo.</td></tr>';
}

function renderOverview() {
  const overview = state.overview;
  for (const status of ["ready", "blocked", "approved", "transferred"]) $("#count-" + status).textContent = overview.counts[status];
  $("#nav-pending").textContent = overview.counts.ready + overview.counts.blocked + overview.counts.unprocessed;
  $("#unprocessed-count").textContent = overview.counts.unprocessed;
  $("#open-volume").textContent = formatMoney(overview.open_volume_cents);
  const schedule = overview.schedule;
  $("#schedule-time").textContent = schedule.run_time;
  $("#schedule-status").textContent = schedule.enabled ? (isBrowserDemo ? "Für Demo eingestellt" : "Aktiv") : "Pausiert";
  $("#schedule-status").className = `badge ${schedule.enabled ? "ready" : "neutral"}`;
  $("#next-run").textContent = isBrowserDemo ? `Zeitplan zur Vorführung: täglich ${schedule.run_time} Uhr. Die tatsächliche Ausführung übernimmt die Python-Version.` : schedule.enabled ? `Nächster Lauf: ${formatTime(schedule.next_run)} Uhr. Der Server muss dafür laufen.` : "Aktiviere den Zeitplan, um Aufträge täglich automatisch prüfen zu lassen.";
  const last = overview.last_run;
  $("#last-run").innerHTML = last ? `<h3>${last.source === "scheduled" ? "Automatisch geprüft" : "Manuell geprüft"}</h3><p class="muted">${formatTime(last.started_at)} Uhr</p><div class="run-numbers"><div><strong>${last.created + last.changed}</strong><span>Vorbereitet / aktualisiert</span></div><div><strong>${last.blocked}</strong><span>Klärungsfälle</span></div></div><p class="muted">${last.unchanged} unverändert · ${last.skipped} übersprungen</p>` : '<h3>Noch kein Lauf</h3><p class="muted">Mit „Jetzt prüfen“ startest du die erste Verarbeitung.</p>';
}

async function refreshData() {
  const request = ++state.loadRequest;
  try {
    const [overview, orders, tariffs, events, runs, receipts] = await Promise.all([api("/overview"), api("/orders"), api("/tariffs"), api("/events"), api("/runs"), api("/demo-business-central/invoices")]);
    if (request !== state.loadRequest) return;
    Object.assign(state, { overview, orders: orders.items, tariffs, events, runs, receipts });
    renderOverview(); renderWorklist(); renderOrders(); renderTariffs(); renderJournal(); renderReceipts();
    $("#connection-error").hidden = true;
  } catch (error) {
    if (request !== state.loadRequest) return;
    $("#connection-message").textContent = error.message;
    $("#connection-error").hidden = false;
  }
}

async function runAutomation(orderId = null) {
  if (state.busy) return;
  state.busy = true;
  $$('[data-run],[data-run-order]').forEach((button) => { button.disabled = true; });
  try {
    const result = await api("/automation/run", { method: "POST", body: { order_id: orderId } });
    $("#run-result").textContent = `Prüflauf abgeschlossen: ${result.created} neue Vorschläge, ${result.changed} aktualisiert, ${result.unchanged} unverändert. ${result.blocked} Aufträge mit Klärungsbedarf.`;
    $("#run-result").hidden = false;
    toast(result.created || result.changed ? "Prüfung abgeschlossen. Die Abrechnungsliste ist aktualisiert." : "Prüfung abgeschlossen. Es wurden keine doppelten Vorschläge angelegt.");
    await refreshData();
    if ($("#detail-dialog").open && state.detailId === orderId) await openDetail(orderId);
  } catch (error) { toast(error.message, true); }
  finally {
    state.busy = false;
    $$('[data-run],[data-run-order]').forEach((button) => { button.disabled = false; });
  }
}

async function openDetail(orderId) {
  const request = ++state.detailRequest;
  try {
    const order = await api(`/orders/${orderId}`);
    if (request !== state.detailRequest) return;
    state.detailId = orderId;
    const draft = order.draft;
    const status = draft?.status || "unprocessed";
    const locked = status === "transferred";
    const lines = draft?.package?.lines || [];
    const tariff = state.tariffs.find((item) => item.container_size === order.container_size && item.waste_type === order.waste_type);
    const tariffIssue = draft?.issues.some((issue) => /Preis|Tarif|Leistungsnummer/.test(issue));
    $("#detail-content").innerHTML = `<div class="dialog-heading"><div><p class="eyebrow">AUFTRAG & RECHNUNGSVORSCHLAG</p><div class="detail-title-row"><h2 id="detail-title">${esc(order.number)}</h2>${billBadge(status)}</div></div><button class="icon-button" data-close="detail-dialog" aria-label="Auftragsdetails schließen">${icon("close")}</button></div>
      <div class="dialog-body"><div id="detail-error" class="alert error" role="alert" hidden></div>
      <h3 class="detail-customer">${esc(order.customer_name || "Kundenname fehlt")}</h3><p class="detail-summary">Kundennummer ${esc(order.customer_number || "fehlt")} · ${order.container_size} m³ ${esc(order.waste_type)}<br>${formatDate(order.delivery_date)} bis ${formatDate(order.pickup_date)} · ${esc(state.options.order_statuses[order.status])}</p>
      ${draft?.issues.length ? `<div class="alert error detail-section"><div><strong>Vor der Freigabe bitte klären</strong><ul class="issues-list">${draft.issues.map((issue) => `<li>${esc(issue)}</li>`).join("")}</ul></div></div>` : ""}
      ${!draft ? `<div class="alert info detail-section">${order.status === "completed" ? "Dieser Auftrag wurde noch nicht geprüft. Starte die Prüfung, um fehlende Angaben und einen möglichen Rechnungsvorschlag zu sehen." : "Dieser Auftrag wird berücksichtigt, sobald er abgeschlossen ist."}</div>` : ""}
      ${lines.length ? `<section class="detail-section"><h3>Vorbereitete Leistungen</h3><div class="detail-lines table-scroll"><table><thead><tr><th>Leistung</th><th>Menge</th><th>Netto</th></tr></thead><tbody>${lines.map((line) => `<tr><td>${esc(line.description)}<span class="secondary-text">${esc(line.lineObjectNumber)}</span></td><td>${line.quantity}</td><td class="money">${formatMoney(Math.round(line.unitPrice * line.quantity * 100))}</td></tr>`).join("")}</tbody></table></div><div class="detail-total"><span>Nettosumme</span><strong>${formatMoney(draft.total_cents)}</strong></div><p class="detail-small">Fiktive Pauschalen pro Auftrag, ohne Steuerberechnung. Es wird keine Rechnung gebucht oder versendet.</p></section>` : ""}
      ${draft?.checks.length ? `<section class="detail-section"><h3>Prüfergebnis</h3><div class="checks">${draft.checks.map((check) => `<div class="check-item ${check.ok ? "" : "failed"}">${icon(check.ok ? "check" : "warning")}<span>${esc(check.label)}${check.ok ? "" : `: ${esc(check.message)}`}</span></div>`).join("")}</div></section>` : ""}
      ${order.notes ? `<section class="detail-section"><h3>Notizen zum Auftrag</h3><p class="muted notes-text">${esc(order.notes)}</p></section>` : ""}
      ${draft?.package ? `<details class="payload-box"><summary>Übergabedaten für die Schnittstelle anzeigen</summary><pre>${esc(JSON.stringify(draft.package, null, 2))}</pre></details>` : ""}
      ${locked ? `<div class="alert success detail-section"><div><strong>Im lokalen Demo-Empfänger angekommen</strong><p>${esc(draft.receipt.number)} · ${formatTime(draft.transferred_at)} Uhr</p></div></div>` : ""}
      ${draft?.history.length ? `<section class="detail-section"><h3>Verlauf</h3><ol class="detail-history">${draft.history.map((event) => `<li>${esc(event.message)}<time datetime="${esc(event.created_at)}">${formatTime(event.created_at)} Uhr</time></li>`).join("")}</ol></section>` : ""}</div>
      <div class="dialog-actions">${locked ? `<span class="detail-actions-note">Übertragene Auftragsdaten sind gesperrt.</span><button class="button primary" data-receipt="${esc(draft.receiver_id)}">Demo-Beleg ansehen</button>` : `<button class="button secondary" id="detail-edit-order">${icon("edit")}Auftrag bearbeiten</button>${tariffIssue ? `<button class="button secondary" id="detail-edit-tariff">${tariff ? "Tarif bearbeiten" : "Tarif ergänzen"}</button>` : ""}${status === "ready" ? `<button class="button primary" id="approve-draft">${icon("check")}Vorschlag freigeben</button>` : status === "approved" ? `<button class="button primary" id="transfer-draft">${icon("connection")}In Demo übertragen</button>` : order.status === "completed" || draft ? `<button class="button primary" data-run-order="${order.id}">${icon("play")}${draft ? "Erneut prüfen" : "Auftrag prüfen"}</button>` : ""}`}
      ${draft?.package ? `<a class="button secondary" href="/api/drafts/${draft.id}/package" download>${icon("download")}JSON herunterladen</a>` : ""}</div>`;
    $("#detail-edit-order")?.addEventListener("click", () => { $("#detail-dialog").close(); showOrderForm(order); });
    $("#detail-edit-tariff")?.addEventListener("click", () => { $("#detail-dialog").close(); showTariffForm(tariff || null, order); });
    $("#approve-draft")?.addEventListener("click", () => draftAction(draft, "approve"));
    $("#transfer-draft")?.addEventListener("click", () => draftAction(draft, "transfer"));
    if (!$("#detail-dialog").open) $("#detail-dialog").showModal();
  } catch (error) { if (request === state.detailRequest) toast(error.message, true); }
}

async function draftAction(draft, action) {
  $$("button", $("#detail-content")).forEach((button) => { button.disabled = true; });
  try {
    await api(`/drafts/${draft.id}/${action}`, { method: "POST", body: { version: draft.version } });
    toast(action === "approve" ? "Rechnungsvorschlag freigegeben." : "Entwurf im lokalen Demo-Empfänger angelegt.");
    await refreshData();
    if ($("#detail-dialog").open) await openDetail(draft.order_id);
  } catch (error) {
    if ($("#detail-error")) {
      $("#detail-error").textContent = error.message;
      $("#detail-error").hidden = false;
      $("#detail-error").scrollIntoView({ block: "nearest" });
    } else toast(error.message, true);
    await refreshData();
  } finally { $$("button", $("#detail-content")).forEach((button) => { button.disabled = false; }); }
}

function showOrderForm(order = null) {
  state.editingOrder = order;
  const form = $("#order-form");
  form.reset();
  $("#order-error").hidden = true;
  $("#order-form-title").textContent = order ? `${order.number} bearbeiten` : "Auftrag anlegen";
  if (order) {
    $$('[name]', form).forEach((input) => { input.value = order[input.name] ?? ""; });
  } else {
    form.elements.status.value = "completed";
    form.elements.container_size.value = "7";
    form.elements.delivery_date.value = state.options.today;
    form.elements.pickup_date.value = state.options.today;
  }
  validateDates();
  $("#order-dialog").showModal();
  form.elements.customer_name.focus();
}

function validateDates() {
  const form = $("#order-form");
  const delivery = form.elements.delivery_date.value;
  const pickup = form.elements.pickup_date;
  pickup.min = delivery;
  pickup.setCustomValidity(delivery && pickup.value && pickup.value < delivery ? "Die Abholung darf nicht vor der Lieferung liegen." : "");
}

$("#order-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  validateDates();
  if (!form.reportValidity()) return;
  const editing = state.editingOrder;
  const body = Object.fromEntries(new FormData(form));
  body.container_size = Number(body.container_size);
  body.delivery_date ||= null;
  body.pickup_date ||= null;
  if (editing) body.version = editing.version;
  $("#save-order").disabled = true;
  $("#order-error").hidden = true;
  try {
    const saved = await api(editing ? `/orders/${editing.id}` : "/orders", { method: editing ? "PUT" : "POST", body });
    $("#order-dialog").close();
    await refreshData();
    toast(editing ? "Auftrag gespeichert. Der Vorschlag muss erneut geprüft werden." : `${saved.number} angelegt.`);
    if (editing) await openDetail(saved.id);
  } catch (error) {
    $("#order-error").textContent = error.message;
    $("#order-error").hidden = false;
    $("#order-error").scrollIntoView({ block: "nearest" });
  } finally { $("#save-order").disabled = false; }
});

function showTariffForm(tariff = null, order = null) {
  state.editingTariff = tariff;
  const form = $("#tariff-form");
  form.reset();
  $("#tariff-error").hidden = true;
  $("#tariff-form-title").textContent = tariff ? `Tarif ${tariff.container_size} m³ bearbeiten` : "Tarif ergänzen";
  form.elements.container_size.disabled = Boolean(tariff);
  form.elements.waste_type.disabled = Boolean(tariff);
  if (tariff) {
    $$('[name]', form).forEach((input) => { input.value = tariff[input.name] ?? ""; });
  } else {
    form.elements.container_size.value = order?.container_size || 7;
    form.elements.waste_type.value = order?.waste_type || "Bauschutt";
    for (const key of ["delivery", "pickup", "disposal"]) form.elements[`${key}_code`].value = { delivery: "DEMO-STELLUNG", pickup: "DEMO-ABHOLUNG", disposal: "DEMO-ENTSORGUNG" }[key];
  }
  $("#tariff-dialog").showModal();
}

$("#tariff-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const editing = state.editingTariff;
  const body = Object.fromEntries(new FormData(event.currentTarget));
  for (const key of ["delivery_price", "pickup_price", "disposal_price"]) if (!body[key]) body[key] = null;
  if (editing) body.version = editing.version;
  else body.container_size = Number(body.container_size);
  $("#save-tariff").disabled = true;
  $("#tariff-error").hidden = true;
  try {
    await api(editing ? `/tariffs/${editing.id}` : "/tariffs", { method: editing ? "PUT" : "POST", body });
    $("#tariff-dialog").close();
    await refreshData();
    toast("Tarif gespeichert. Betroffene Vorschläge müssen erneut geprüft werden.");
  } catch (error) {
    $("#tariff-error").textContent = error.message;
    $("#tariff-error").hidden = false;
    $("#tariff-error").scrollIntoView({ block: "nearest" });
  } finally { $("#save-tariff").disabled = false; }
});

function showReceipt(id) {
  const receipt = state.receipts.find((item) => item.id === id);
  if (!receipt) { toast("Der Demo-Beleg konnte nicht geladen werden.", true); return; }
  if ($("#detail-dialog").open) $("#detail-dialog").close();
  $("#receipt-content").innerHTML = `<div class="dialog-heading"><div><p class="eyebrow">EMPFANGENER DEMO-ENTWURF</p><h2 id="receipt-title">${esc(receipt.number)}</h2></div><button class="icon-button" data-close="receipt-dialog" aria-label="Demo-Beleg schließen">${icon("close")}</button></div><div class="dialog-body"><div class="alert info">Dieser Datensatz liegt ausschließlich im lokalen Testempfänger.</div><dl class="receipt-summary"><div><dt>Auftragsreferenz</dt><dd>${esc(receipt.external_reference)}</dd></div><div><dt>Kundennummer</dt><dd>${esc(receipt.package.header.customerNumber)}</dd></div><div><dt>Nettobetrag</dt><dd>${formatMoney(receipt.total_cents)}</dd></div><div><dt>Empfangen</dt><dd>${formatTime(receipt.received_at)} Uhr</dd></div><div><dt>Belegstatus</dt><dd>Entwurf · Simulation</dd></div><div><dt>Schlüssel gegen doppelte Übertragung</dt><dd>${esc(receipt.idempotency_key)}</dd></div></dl><h3>Empfangene Übergabedaten</h3><pre>${esc(JSON.stringify(receipt.package, null, 2))}</pre></div><div class="dialog-actions"><button class="button secondary" data-close="receipt-dialog">Schließen</button></div>`;
  $("#receipt-dialog").showModal();
}

$("#edit-schedule").addEventListener("click", () => {
  const form = $("#schedule-form");
  form.elements.enabled.checked = state.overview.schedule.enabled;
  form.elements.run_time.value = state.overview.schedule.run_time;
  $("#schedule-error").hidden = true;
  $("#schedule-dialog").showModal();
});
$("#schedule-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  $("#save-schedule").disabled = true;
  try {
    await api("/schedule", { method: "PUT", body: { enabled: form.elements.enabled.checked, run_time: form.elements.run_time.value } });
    $("#schedule-dialog").close();
    await refreshData();
    toast("Zeitplan gespeichert.");
  } catch (error) { $("#schedule-error").textContent = error.message; $("#schedule-error").hidden = false; }
  finally { $("#save-schedule").disabled = false; }
});

$("#fail-next").addEventListener("change", async (event) => {
  const input = event.currentTarget;
  input.disabled = true;
  try {
    await api("/demo-settings", { method: "PUT", body: { fail_next: input.checked } });
    await refreshData();
    toast(input.checked ? "Die nächste neue Demo-Übertragung wird einmal fehlschlagen." : "Fehlersimulation deaktiviert.");
  } catch (error) { input.checked = !input.checked; toast(error.message, true); }
  finally { input.disabled = false; }
});

const viewNames = { dashboard: "Abrechnung", orders: "Aufträge", tariffs: "Tarife & Leistungen", journal: "Protokoll", receiver: "Demo-Empfänger" };
function navigate() {
  const view = Object.hasOwn(viewNames, location.hash.slice(1)) ? location.hash.slice(1) : "dashboard";
  $$('[data-page]').forEach((page) => { page.hidden = page.dataset.page !== view; });
  $$('[data-view]').forEach((link) => {
    const active = link.dataset.view === view;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
  });
  $("#breadcrumb").textContent = viewNames[view];
}

document.addEventListener("click", (event) => {
  const packageLink = event.target.closest('a[href^="/api/drafts/"]');
  if (isBrowserDemo && packageLink) {
    event.preventDefault();
    const path = packageLink.getAttribute("href").slice(4);
    api(path).then((data) => downloadJson(data, "rechnungsvorschlag-demo.json")).catch((error) => toast(error.message, true));
    return;
  }
  const close = event.target.closest("[data-close]");
  if (close) document.getElementById(close.dataset.close).close();
  const order = event.target.closest("[data-open-order]");
  if (order) openDetail(Number(order.dataset.openOrder));
  const tariff = event.target.closest("[data-edit-tariff]");
  if (tariff) showTariffForm(state.tariffs.find((item) => item.id === Number(tariff.dataset.editTariff)));
  const receipt = event.target.closest("[data-receipt]");
  if (receipt) showReceipt(receipt.dataset.receipt);
  const run = event.target.closest("[data-run]");
  if (run) runAutomation();
  const one = event.target.closest("[data-run-order]");
  if (one) runAutomation(Number(one.dataset.runOrder));
});
$$('dialog').forEach((dialog) => dialog.addEventListener("click", (event) => {
  if (event.target !== dialog) return;
  const rect = dialog.getBoundingClientRect();
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dialog.close();
}));
$("#detail-dialog").addEventListener("close", () => { ++state.detailRequest; });
$$('[data-billing]').forEach((button) => button.addEventListener("click", () => { state.billing = button.dataset.billing; renderWorklist(); }));
$$('[data-filter]').forEach((button) => button.addEventListener("click", () => { state.billing = button.dataset.filter; renderWorklist(); }));
$("#worklist-search").addEventListener("input", renderWorklist);
$("#orders-search").addEventListener("input", renderOrders);
$("#order-status").addEventListener("change", renderOrders);
$("#event-level").addEventListener("change", renderJournal);
$("#new-order").addEventListener("click", () => showOrderForm());
$("#new-tariff").addEventListener("click", () => showTariffForm());
$$('[name="delivery_date"],[name="pickup_date"]').forEach((input) => input.addEventListener("input", validateDates));
window.addEventListener("hashchange", navigate);

async function initialize() {
  const controls = $$('[data-run],#new-order,#new-tariff,#edit-schedule,#fail-next');
  controls.forEach((button) => { button.disabled = true; });
  try {
    state.options = await api("/options");
    $("#today").textContent = new Intl.DateTimeFormat("de-DE", { day: "2-digit", month: "long", year: "numeric" }).format(new Date(`${state.options.today}T12:00:00`));
    const orderStatuses = Object.entries(state.options.order_statuses).map(([value, label]) => `<option value="${value}">${esc(label)}</option>`).join("");
    $("#order-status").innerHTML = '<option value="">Alle Auftragsstatus</option>' + orderStatuses;
    $("#form-order-status").innerHTML = orderStatuses;
    for (const id of ["form-size", "tariff-size"]) document.getElementById(id).innerHTML = state.options.sizes.map((size) => `<option value="${size}">${size} m³</option>`).join("");
    for (const id of ["form-waste", "tariff-waste"]) document.getElementById(id).innerHTML = state.options.waste_types.map((waste) => `<option>${esc(waste)}</option>`).join("");
    await refreshData();
    controls.forEach((button) => { button.disabled = false; });
  } catch (error) { $("#connection-message").textContent = error.message; $("#connection-error").hidden = false; }
}
$("#retry-load").addEventListener("click", initialize);
navigate();
initialize();
setInterval(() => { if (state.options && !state.busy && !$("dialog[open]") && document.visibilityState === "visible") refreshData(); }, 15000);
