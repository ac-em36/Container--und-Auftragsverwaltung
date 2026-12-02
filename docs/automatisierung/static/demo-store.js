export const isBrowserDemo = document.documentElement.dataset.mode === "browser-demo";
export const clone = (value) => structuredClone(value);
export const stamp = () => new Date().toISOString();
export const today = () => {
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en", { timeZone: "Europe/Berlin", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date()).map((part) => [part.type, part.value]));
  return `${parts.year}-${parts.month}-${parts.day}`;
};
export const nextId = (rows) => Math.max(0, ...rows.map((row) => row.id)) + 1;

export function createStore(name, description) {
  const key = `${name}:${new URL("../", import.meta.url).pathname}`;
  let memory;
  let fixture;
  async function get() {
    fixture ||= fetch(new URL("./demo-data.json", import.meta.url)).then((response) => {
      if (!response.ok) throw new Error("Die Beispieldaten konnten nicht geladen werden. Bitte die Seite neu laden.");
      return response.json();
    });
    const seed = await fixture;
    try {
      const saved = JSON.parse(localStorage.getItem(key));
      if (saved?.schema === seed.schema && saved.kind === seed.kind) memory = saved;
    } catch {}
    memory ||= clone(seed);
    return memory;
  }
  function save(db) {
    memory = db;
    try { localStorage.setItem(key, JSON.stringify(db)); } catch {}
  }
  if (isBrowserDemo) {
    const style = document.createElement("style");
    style.textContent = `.browser-demo-bar{display:flex;align-items:center;justify-content:space-between;gap:18px;padding:15px 18px;margin:0 0 25px;border:1px solid #c7d9bb;border-radius:9px;background:#eaf3df;color:#405f32;font-size:.875rem;line-height:1.6}.browser-demo-bar strong{display:block;color:#2d4d24}.browser-demo-actions{display:flex;gap:9px;flex-shrink:0}.browser-demo-actions a,.browser-demo-actions button{font:inherit;text-decoration:none;border:1px solid #bed2af;border-radius:6px;padding:8px 11px;background:#fff;color:#405f32;cursor:pointer;white-space:nowrap}@media(max-width:900px){.browser-demo-bar{align-items:flex-start;flex-direction:column;gap:12px}.browser-demo-actions{flex-wrap:wrap}}`;
    document.head.append(style);
    const bar = document.createElement("aside");
    bar.className = "browser-demo-bar";
    const content = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = "Browser-Demo für die Vorführung";
    const text = document.createElement("span");
    text.textContent = description;
    content.append(title, text);
    const actions = document.createElement("div");
    actions.className = "browser-demo-actions";
    const home = document.createElement("a");
    home.href = "../";
    home.textContent = "Projekte";
    const reset = document.createElement("button");
    reset.type = "button";
    reset.textContent = "Demo zurücksetzen";
    reset.addEventListener("click", async () => {
      await get();
      save(clone(await fixture));
      location.reload();
    });
    actions.append(home, reset);
    bar.append(content, actions);
    document.querySelector("main").prepend(bar);
  }
  return { get, save };
}

export function downloadJson(value, filename) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value, null, 2)], { type: "application/json;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
