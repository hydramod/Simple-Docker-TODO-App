async function getText(url) {
  try {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(String(r.status));
    return (await r.text()).trim();
  } catch {
    return null;
  }
}

async function getJSON(url) {
  try {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(String(r.status));
    return await r.json();
  } catch {
    return null;
  }
}

function setStatusPill(id, ok) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = ok ? "ok" : "error";
  el.classList.toggle("ok", !!ok);
  el.classList.toggle("error", !ok);
}

async function refreshStatus() {
  // App health
  const appTxt = await getText("/healthz");
  setStatusPill("appHealth", appTxt === "ok");

  // DB health
  const dbTxt = await getText("/db/health");
  setStatusPill("dbHealth", dbTxt === "ok");

  // Todos count
  const todos = await getJSON("/todos.json");
  const el = document.getElementById("todosCount");
  if (todos && Array.isArray(todos)) {
    const total = todos.length;
    const done = todos.filter((t) => t.done).length;
    const active = total - done;
    el.textContent = `${total} total · ${active} active · ${done} done`;
  } else {
    el.textContent = "n/a";
  }

  const stamp = document.getElementById("lastUpdated");
  if (stamp) stamp.textContent = "Updated " + new Date().toLocaleTimeString();
}

document.addEventListener("DOMContentLoaded", () => {
  refreshStatus();
  setInterval(refreshStatus, 5000);
});
