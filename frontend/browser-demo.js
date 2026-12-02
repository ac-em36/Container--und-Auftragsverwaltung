import { clone, createStore, nextId, stamp, today } from "./demo-store.js";
export { isBrowserDemo } from "./demo-store.js";

const store = createStore("kreislauf-container-v1", "Fiktive Aufträge. Änderungen bleiben auf diesem Gerät; die Python-Version speichert in einer Datenbank.");

function findOrder(db, id) {
  const order = db.orders.find((row) => row.id === id);
  if (!order) throw new Error("Der Auftrag wurde nicht gefunden.");
  return order;
}

function due(order, mode, day) {
  if (mode === "delivery_today") return order.status === "planned" && order.delivery_date === day;
  if (mode === "pickup_today") return order.status === "delivered" && order.pickup_date === day;
  if (mode === "overdue") return (order.status === "planned" && order.delivery_date < day) || (order.status === "delivered" && order.pickup_date < day);
  return true;
}

function input(body, options) {
  const result = {};
  for (const key of ["customer", "contact", "phone", "street", "postal_code", "city", "waste_type", "delivery_date", "pickup_date", "notes"]) result[key] = String(body[key] ?? "").trim();
  result.container_size = Number(body.container_size);
  if (result.customer.length < 2 || result.street.length < 3 || result.city.length < 2 || !/^\d{5}$/.test(result.postal_code)) throw new Error("Bitte Kunde, Adresse und eine fünfstellige Postleitzahl vollständig angeben.");
  if (!options.container_sizes.includes(result.container_size) || !options.waste_types.includes(result.waste_type)) throw new Error("Bitte eine gültige Containergröße und Abfallart auswählen.");
  if (!result.delivery_date || !result.pickup_date || result.pickup_date < result.delivery_date) throw new Error("Das Abholdatum darf nicht vor dem Lieferdatum liegen.");
  return result;
}

export async function demoApi(path, { method = "GET", body } = {}) {
  const db = await store.get();
  const url = new URL(path, "https://demo.invalid");
  const route = url.pathname;
  const day = today();
  let result;
  if (method === "GET" && route === "/options") result = { ...db.options, today: day };
  else if (method === "GET" && route === "/summary") {
    const counts = Object.fromEntries(Object.keys(db.options.statuses).map((status) => [status, db.orders.filter((row) => row.status === status).length]));
    const upcoming = db.orders.filter((row) => ["planned", "delivered"].includes(row.status)).map((row) => ({ ...row, task_date: row.status === "planned" ? row.delivery_date : row.pickup_date })).filter((row) => row.task_date >= day).sort((a, b) => a.task_date.localeCompare(b.task_date) || a.id - b.id).slice(0, 4);
    result = { counts, total: db.orders.length, active: counts.planned + counts.delivered + counts.collected, today_count: db.orders.filter((row) => due(row, "delivery_today", day) || due(row, "pickup_today", day)).length, overdue: db.orders.filter((row) => due(row, "overdue", day)).length, upcoming };
  } else if (method === "GET" && route === "/orders") {
    const params = url.searchParams;
    const q = (params.get("q") || "").toLocaleLowerCase("de-DE");
    let rows = db.orders.filter((row) => (!q || `${row.number} ${row.customer} ${row.street} ${row.postal_code} ${row.city} ${row.waste_type}`.toLocaleLowerCase("de-DE").includes(q)) && (!params.get("status") || row.status === params.get("status")) && (!params.get("size") || row.container_size === Number(params.get("size"))) && due(row, params.get("due") || "all", day));
    const sort = params.get("sort") || "next_date";
    rows = [...rows].sort((a, b) => {
      if (sort === "newest") return b.id - a.id;
      if (sort === "delivery_date") return a.delivery_date.localeCompare(b.delivery_date) || a.id - b.id;
      const closed = (row) => ["completed", "cancelled"].includes(row.status) ? 1 : 0;
      const date = (row) => row.status === "planned" ? row.delivery_date : row.pickup_date;
      return closed(a) - closed(b) || date(a).localeCompare(date(b)) || a.id - b.id;
    });
    const page = Math.max(1, Number(params.get("page") || 1));
    const pageSize = Math.min(100, Math.max(1, Number(params.get("page_size") || 8)));
    result = { total: rows.length, page, page_size: pageSize, items: rows.slice((page - 1) * pageSize, page * pageSize) };
  } else if (method === "POST" && route === "/orders") {
    const id = nextId(db.orders);
    const at = stamp();
    result = { ...input(body, db.options), id, number: `AU-${String(id).padStart(5, "0")}`, status: "planned", version: 1, created_at: at, updated_at: at, history: [{ message: "Auftrag angelegt", created_at: at }] };
    db.orders.push(result);
  } else {
    const match = route.match(/^\/orders\/(\d+)(\/status)?$/);
    if (!match) throw new Error("Diese Funktion steht in der Browser-Demo nicht zur Verfügung.");
    const order = findOrder(db, Number(match[1]));
    if (method === "GET") result = order;
    else {
      if (order.version !== body.version) throw new Error("Der Auftrag wurde inzwischen geändert. Bitte neu öffnen.");
      if (method === "PATCH" && match[2]) {
        if (!db.options.transitions[order.status].includes(body.status)) throw new Error("Dieser Statuswechsel ist nicht möglich.");
        order.status = body.status;
        order.history.unshift({ message: `Status geändert: ${db.options.statuses[order.status]}`, created_at: stamp() });
      } else if (method === "PUT" && !match[2]) {
        if (["completed", "cancelled"].includes(order.status)) throw new Error("Abgeschlossene und stornierte Aufträge können nicht mehr bearbeitet werden.");
        Object.assign(order, input(body, db.options));
        order.history.unshift({ message: "Auftragsdaten bearbeitet", created_at: stamp() });
      } else throw new Error("Diese Aktion wird nicht unterstützt.");
      order.version++;
      order.updated_at = stamp();
      result = order;
    }
  }
  if (method !== "GET") store.save(db);
  return clone(result);
}
