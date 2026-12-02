import { clone, createStore, downloadJson, nextId, stamp, today } from "./demo-store.js";
export { isBrowserDemo, downloadJson } from "./demo-store.js";

const store = createStore("kreislauf-automation-v1", "Prüfläufe und Übertragungen werden hier simuliert. Die tägliche Ausführung übernimmt die Python-Version.");
const uuid = () => crypto.randomUUID();

function log(db, action, message, orderId = null, level = "info") {
  db.events.unshift({ id: nextId(db.events), created_at: stamp(), action, message, order_id: orderId, level });
}
function findOrder(db, id) {
  const row = db.orders.find((order) => order.id === id);
  if (!row) throw new Error("Der Auftrag wurde nicht gefunden.");
  return row;
}
function findDraft(db, id) {
  const row = db.drafts.find((draft) => draft.id === id);
  if (!row) throw new Error("Der Rechnungsvorschlag wurde nicht gefunden.");
  return row;
}
function version(row, expected) {
  if (row.version !== expected) throw new Error("Die Daten wurden inzwischen geändert. Bitte neu öffnen und erneut versuchen.");
}
function assessment(db, order) {
  const tariff = db.tariffs.find((row) => row.container_size === order.container_size && row.waste_type === order.waste_type);
  const checks = [];
  const check = (label, ok, message) => checks.push({ label, ok: Boolean(ok), message: ok ? "In Ordnung" : message });
  check("Auftragsstatus", order.status === "completed", "Der Auftrag ist noch nicht abgeschlossen.");
  check("Kundenname", order.customer_name.trim(), "Der Kundenname fehlt.");
  check("Kundennummer", order.customer_number.trim(), "Die Kundennummer fehlt.");
  check("Leistungszeitraum", order.delivery_date && order.pickup_date && order.delivery_date <= order.pickup_date, "Liefer- und Abholdatum müssen vollständig und in richtiger Reihenfolge angegeben sein.");
  check("Passender Tarif", tariff, "Für diese Kombination aus Größe und Abfallart ist kein Tarif hinterlegt.");
  if (tariff) for (const [key, label] of [["delivery", "Containerstellung"], ["pickup", "Abholung"], ["disposal", "Entsorgung"]]) {
    check(`Preis: ${label}`, tariff[`${key}_cents`] != null, `Der Preis für ${label} fehlt.`);
    check(`Leistungsnummer: ${label}`, tariff[`${key}_code`]?.trim(), `Die Leistungsnummer für ${label} fehlt.`);
  }
  const snapshot = {
    order: Object.fromEntries(["number", "customer_name", "customer_number", "container_size", "waste_type", "delivery_date", "pickup_date", "status", "notes"].map((key) => [key, order[key]])),
    tariff: tariff ? Object.fromEntries(Object.entries(tariff).filter(([key]) => !["id", "version", "complete", "delivery_price", "pickup_price", "disposal_price"].includes(key))) : null,
  };
  const issues = checks.filter((check) => !check.ok).map((check) => check.message);
  let total = null;
  let data = null;
  if (!issues.length) {
    total = tariff.delivery_cents + tariff.pickup_cents + tariff.disposal_cents;
    data = { header: { customerNumber: order.customer_number, externalDocumentNumber: order.number, invoiceDate: today(), currencyCode: "EUR" },
      lines: [["delivery", "Containerstellung"], ["pickup", "Abholung"], ["disposal", "Entsorgung"]].map(([key, label]) => ({ lineType: "Item", lineObjectNumber: tariff[`${key}_code`], description: `${label} · ${order.container_size} m³ · ${order.waste_type}`, quantity: 1, unitPrice: tariff[`${key}_cents`] / 100 })) };
  }
  return { snapshot, source_hash: JSON.stringify(snapshot), checks, issues, package: data, total_cents: total };
}
function invalidate(db, orderId, message) {
  const draft = db.drafts.find((row) => row.order_id === orderId);
  if (draft && draft.status !== "transferred") {
    Object.assign(draft, { status: "blocked", issues: [message], checks: [], package: null, total_cents: null, source_hash: null, approved_at: null, updated_at: stamp(), version: draft.version + 1 });
    log(db, "draft_invalidated", message, orderId, "warning");
  }
}
function run(db, orderId) {
  const orders = orderId ? [findOrder(db, orderId)] : db.orders;
  const result = { id: nextId(db.runs), source: "manual", started_at: stamp(), scanned: orders.length, created: 0, changed: 0, unchanged: 0, blocked: 0, skipped: 0 };
  for (const order of orders) {
    const current = db.drafts.find((draft) => draft.order_id === order.id);
    if (current?.status === "transferred" || (order.status !== "completed" && !current)) { result.skipped++; continue; }
    const checked = assessment(db, order);
    if (checked.issues.length) result.blocked++;
    if (current?.source_hash === checked.source_hash) { result.unchanged++; continue; }
    const values = { ...checked, status: checked.issues.length ? "blocked" : "ready", approved_at: null, updated_at: stamp() };
    if (current) { Object.assign(current, values, { version: current.version + 1 }); result.changed++; }
    else {
      db.drafts.push({ ...values, id: nextId(db.drafts), order_id: order.id, idempotency_key: uuid(), version: 1, created_at: stamp(), transferred_at: null, receiver_id: null });
      result.created++;
    }
    log(db, "draft_checked", checked.issues.length ? "Prüfung abgeschlossen: Klärungsbedarf." : "Rechnungsvorschlag zur Freigabe vorbereitet.", order.id, checked.issues.length ? "warning" : "info");
  }
  result.finished_at = stamp();
  db.runs.unshift(result);
  log(db, "automation_run", `Browser-Prüflauf #${result.id}: ${result.created} neu, ${result.changed} aktualisiert, ${result.unchanged} unverändert, ${result.blocked} mit Klärungsbedarf.`);
  return result;
}
function detail(db, draftId) {
  const draft = findDraft(db, draftId);
  return { ...draft, order: findOrder(db, draft.order_id), history: db.events.filter((event) => event.order_id === draft.order_id), receipt: db.receipts.find((row) => row.id === draft.receiver_id) || null };
}
function schedule(db) {
  return { enabled: db.settings.schedule_enabled === "1", run_time: db.settings.schedule_time, timezone: "Europe/Berlin", next_run: null, last_scheduled_date: null };
}
function tariffView(row) {
  const result = { ...row, complete: ["delivery", "pickup", "disposal"].every((key) => row[`${key}_cents`] != null) };
  for (const key of ["delivery", "pickup", "disposal"]) result[`${key}_price`] = row[`${key}_cents`] == null ? null : (row[`${key}_cents`] / 100).toFixed(2);
  return result;
}
function tariffInput(body) {
  const result = {};
  for (const key of ["delivery", "pickup", "disposal"]) {
    const raw = body[`${key}_price`];
    const price = raw == null || raw === "" ? null : Number(raw);
    if (price != null && (!Number.isFinite(price) || price < 0 || price > 1000000 || Math.abs(price * 100 - Math.round(price * 100)) > .00001)) throw new Error("Bitte einen gültigen Preis mit höchstens zwei Nachkommastellen angeben.");
    result[`${key}_cents`] = price == null ? null : Math.round(price * 100);
    result[`${key}_code`] = String(body[`${key}_code`] || "").trim();
    if (!result[`${key}_code`]) throw new Error("Bitte alle Leistungsnummern angeben.");
  }
  return result;
}
function orderInput(body, options) {
  const result = Object.fromEntries(["customer_name", "customer_number", "waste_type", "status", "notes"].map((key) => [key, String(body[key] || "").trim()]));
  result.delivery_date = body.delivery_date || null;
  result.pickup_date = body.pickup_date || null;
  result.container_size = Number(body.container_size);
  if (!options.sizes.includes(result.container_size) || !options.waste_types.includes(result.waste_type) || !Object.hasOwn(options.order_statuses, result.status)) throw new Error("Bitte gültige Auftragsangaben auswählen.");
  if (result.delivery_date && result.pickup_date && result.pickup_date < result.delivery_date) throw new Error("Die Abholung darf nicht vor der Lieferung liegen.");
  return result;
}
function receive(db, data, key) {
  const existing = db.receipts.find((row) => row.idempotency_key === key);
  if (existing) {
    if (JSON.stringify(existing.package) !== JSON.stringify(data)) throw new Error("Dieser Übertragungsschlüssel gehört zu anderen Daten.");
    return existing;
  }
  if (db.receipts.some((row) => row.external_reference === data.header.externalDocumentNumber)) throw new Error("Für diesen Auftrag existiert bereits ein Demo-Beleg.");
  if (db.settings.demo_fail_next === "1") {
    db.settings.demo_fail_next = "0";
    throw new Error("Simulierter Verbindungsfehler. Der Vorschlag bleibt freigegeben und kann erneut übertragen werden.");
  }
  const result = { id: uuid(), number: `DEMO-RE-${String(db.receipts.length + 1).padStart(5, "0")}`, idempotency_key: key, external_reference: data.header.externalDocumentNumber, package: clone(data), total_cents: data.lines.reduce((sum, line) => sum + Math.round(line.unitPrice * line.quantity * 100), 0), received_at: stamp(), mode: "simulation", status: "Draft" };
  db.receipts.unshift(result);
  return result;
}

export async function demoApi(path, { method = "GET", body } = {}) {
  const db = await store.get();
  const url = new URL(path, "https://demo.invalid");
  const route = url.pathname;
  let result;
  if (method === "GET" && route === "/options") result = { ...db.options, today: today() };
  else if (method === "GET" && route === "/overview") {
    const counts = Object.fromEntries(Object.keys(db.options.draft_statuses).map((status) => [status, db.drafts.filter((row) => row.status === status).length]));
    counts.unprocessed = db.orders.filter((order) => order.status === "completed" && !db.drafts.some((draft) => draft.order_id === order.id)).length;
    result = { counts, orders_total: db.orders.length, open_volume_cents: db.drafts.filter((draft) => ["ready", "approved"].includes(draft.status)).reduce((sum, draft) => sum + draft.total_cents, 0), last_run: db.runs[0] || null, schedule: schedule(db), demo_fail_next: db.settings.demo_fail_next === "1" };
  } else if (method === "GET" && route === "/orders") {
    const query = (url.searchParams.get("q") || "").toLocaleLowerCase("de-DE");
    const items = db.orders.filter((order) => `${order.number} ${order.customer_name} ${order.customer_number} ${order.waste_type}`.toLocaleLowerCase("de-DE").includes(query)).map((order) => {
      const draft = db.drafts.find((row) => row.order_id === order.id);
      return { ...order, draft_id: draft?.id || null, draft_version: draft?.version || null, billing_status: draft?.status || "unprocessed", total_cents: draft?.total_cents ?? null, issues: draft?.issues || [] };
    });
    result = { items, total: items.length };
  } else if (method === "GET" && route === "/tariffs") result = db.tariffs.map(tariffView);
  else if (method === "GET" && route === "/events") result = db.events.slice(0, 200).map((event) => ({ ...event, order_number: db.orders.find((row) => row.id === event.order_id)?.number || null }));
  else if (method === "GET" && route === "/runs") result = db.runs.slice(0, 100);
  else if (method === "GET" && route === "/demo-business-central/invoices") result = db.receipts;
  else if (route === "/schedule") {
    if (method === "PUT") {
      if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(body.run_time)) throw new Error("Bitte eine gültige Uhrzeit angeben.");
      db.settings.schedule_enabled = body.enabled ? "1" : "0";
      db.settings.schedule_time = body.run_time;
      log(db, "schedule_updated", `Zeitplan zur Vorführung eingestellt: täglich ${body.run_time} Uhr. Ausführung in der Python-Version.`);
    }
    result = schedule(db);
  } else if (method === "PUT" && route === "/demo-settings") {
    db.settings.demo_fail_next = body.fail_next ? "1" : "0";
    result = { fail_next: Boolean(body.fail_next) };
  } else if (method === "POST" && route === "/automation/run") result = run(db, body?.order_id || null);
  else if (method === "POST" && route === "/orders") {
    const id = nextId(db.orders);
    result = { ...orderInput(body, db.options), id, number: `AU-${String(id).padStart(5, "0")}`, version: 1, created_at: stamp(), updated_at: stamp() };
    db.orders.push(result);
    log(db, "order_created", "Auftrag in der Browser-Demo angelegt.", id);
  } else if (method === "POST" && route === "/tariffs") {
    const size = Number(body.container_size);
    if (db.tariffs.some((row) => row.container_size === size && row.waste_type === body.waste_type)) throw new Error("Für diese Größe und Abfallart existiert bereits ein Tarif.");
    const row = { ...tariffInput(body), id: nextId(db.tariffs), container_size: size, waste_type: body.waste_type, version: 1 };
    db.tariffs.push(row);
    for (const order of db.orders.filter((order) => order.container_size === size && order.waste_type === body.waste_type)) invalidate(db, order.id, "Ein Tarif wurde ergänzt. Bitte erneut prüfen.");
    log(db, "tariff_created", "Ein Demo-Tarif wurde ergänzt.");
    result = tariffView(row);
  } else if (/^\/orders\/\d+$/.test(route)) {
    const order = findOrder(db, Number(route.split("/")[2]));
    if (method === "GET") {
      const draft = db.drafts.find((row) => row.order_id === order.id);
      result = { ...order, draft: draft ? detail(db, draft.id) : null };
    } else if (method === "PUT") {
      version(order, body.version);
      if (db.drafts.some((draft) => draft.order_id === order.id && draft.status === "transferred")) throw new Error("Bereits übertragene Auftragsdaten bleiben gesperrt.");
      Object.assign(order, orderInput(body, db.options), { version: order.version + 1, updated_at: stamp() });
      invalidate(db, order.id, "Die Auftragsdaten wurden geändert. Bitte erneut prüfen.");
      log(db, "order_updated", "Auftragsdaten bearbeitet.", order.id);
      result = order;
    }
  } else if (method === "PUT" && /^\/tariffs\/\d+$/.test(route)) {
    const tariff = db.tariffs.find((row) => row.id === Number(route.split("/")[2]));
    if (!tariff) throw new Error("Der Tarif wurde nicht gefunden.");
    version(tariff, body.version);
    Object.assign(tariff, tariffInput(body), { version: tariff.version + 1 });
    for (const order of db.orders.filter((order) => order.container_size === tariff.container_size && order.waste_type === tariff.waste_type)) invalidate(db, order.id, "Der Tarif wurde geändert. Bitte erneut prüfen und freigeben.");
    log(db, "tariff_updated", "Demo-Tarif bearbeitet.");
    result = tariffView(tariff);
  } else if (/^\/drafts\/\d+(\/(approve|transfer|package))?$/.test(route)) {
    const draft = findDraft(db, Number(route.split("/")[2]));
    const action = route.split("/")[3];
    if (method === "GET") {
      if (action === "package" && !draft.package) throw new Error("Es gibt noch kein gültiges Übergabepaket.");
      result = action === "package" ? draft.package : detail(db, draft.id);
    } else if (method === "POST") {
      if (action === "transfer" && draft.status === "transferred") return clone({ ok: true, receiver_id: draft.receiver_id, already_transferred: true, draft: detail(db, draft.id) });
      version(draft, body.version);
      const live = assessment(db, findOrder(db, draft.order_id));
      if (live.issues.length || live.source_hash !== draft.source_hash) throw new Error("Die Angaben wurden geändert. Bitte erneut prüfen und freigeben.");
      if (action === "approve") {
        if (draft.status !== "ready") throw new Error("Nur vollständig geprüfte Vorschläge können freigegeben werden.");
        Object.assign(draft, { status: "approved", approved_at: stamp(), updated_at: stamp(), version: draft.version + 1 });
        log(db, "draft_approved", "Rechnungsvorschlag manuell freigegeben.", draft.order_id);
        result = detail(db, draft.id);
      } else if (action === "transfer") {
        if (draft.status !== "approved") throw new Error("Der Vorschlag muss zuerst freigegeben werden.");
        let received;
        try { received = receive(db, draft.package, draft.idempotency_key); }
        catch (error) { log(db, "transfer_failed", error.message, draft.order_id, "error"); store.save(db); throw error; }
        Object.assign(draft, { status: "transferred", receiver_id: received.id, transferred_at: stamp(), updated_at: stamp(), version: draft.version + 1 });
        log(db, "draft_transferred", `Im Browser-Demo-Empfänger als ${received.number} angelegt. Keine echte Buchung.`, draft.order_id);
        result = { ok: true, receiver_id: received.id, number: received.number, already_transferred: false, draft: detail(db, draft.id) };
      }
    }
  }
  if (result === undefined) throw new Error("Diese Funktion steht in der Browser-Demo nicht zur Verfügung.");
  if (method !== "GET") store.save(db);
  return clone(result);
}
