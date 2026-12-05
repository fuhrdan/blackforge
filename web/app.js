const $ = (s) => document.querySelector(s);
let token = localStorage.getItem("bf_token") || "";
if (!token) { token = prompt("API token") || ""; localStorage.setItem("bf_token", token); }

const api = (p, o = {}) => fetch(p, {
  ...o, headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...(o.headers || {}) },
}).then((r) => { if (!r.ok) throw new Error(`${r.status} ${r.statusText}`); return r.json(); });

document.querySelectorAll("#nav button").forEach((b) =>
  b.onclick = () => {
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    $(`#view-${b.dataset.view}`).classList.add("active");
    ({ tasks: loadTasks, findings: loadFindings, approvals: loadApprovals,
       knowledge: loadKnowledge, system: loadSystem, plugins: loadPlugins }[b.dataset.view] || (() => {}))();
  });

const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

async function loadTasks() {
  const rows = await api("/api/tasks");
  $("#tasks").innerHTML = rows.map((t) => `
    <article class="card" data-id="${t.id}">
      <header><b>${esc(t.route)}</b><span class="state ${t.state}">${t.state}</span></header>
      <p>${esc(t.title)}</p><small>${t.created_at}</small></article>`).join("");
  document.querySelectorAll(".card").forEach((c) => c.onclick = () => openTask(c.dataset.id));
}

async function openTask(id) {
  document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
  $("#view-detail").classList.add("active");
  const d = await api(`/api/tasks/${id}`);
  $("#dt-title").textContent = `${d.task.route} — ${d.task.state}`;
  $("#steps").innerHTML = d.steps.map((s) => `
    <div class="step ${s.state}"><span>${s.seq}</span><b>${esc(s.agent)}/${esc(s.tool)}</b>
    <em>${s.state}</em><pre>${esc((s.output || s.error || "").slice(0, 400))}</pre></div>`).join("");
  $("#dt-findings").innerHTML = d.findings.map((f) =>
    `<div class="finding ${f.severity}"><b>${f.severity}</b> ${esc(f.title)}</div>`).join("");
}

async function loadFindings() {
  const rows = await api("/api/findings");
  $("#findings").innerHTML = rows.map((f) =>
    `<div class="finding ${f.severity}"><b>${f.severity}</b> ${esc(f.title)}
     <small>conf ${f.confidence}</small><pre>${esc(f.detail.slice(0, 300))}</pre></div>`).join("") || "<p>none</p>";
}

async function loadApprovals() {
  const rows = await api("/api/approvals");
  $("#approval-badge").textContent = rows.length || "";
  $("#approvals").innerHTML = rows.map((a) => `
    <div class="card"><b>${esc(a.capability)}</b> ${esc(a.target)}
      <button data-a="${a.id}" data-v="1">Approve</button>
      <button data-a="${a.id}" data-v="0">Deny</button></div>`).join("") || "<p>none pending</p>";
  document.querySelectorAll("[data-a]").forEach((b) => b.onclick = async () => {
    await api(`/api/approvals/${b.dataset.a}`, { method: "POST", body: JSON.stringify({ approved: b.dataset.v === "1" }) });
    loadApprovals();
  });
}

async function loadKnowledge() {
  const q = $("#kq").value;
  const rows = await api(`/api/knowledge${q ? `?q=${encodeURIComponent(q)}` : ""}`);
  $("#knowledge").innerHTML = rows.map((k) => `
    <div class="card"><b>${esc(k.title)}</b><pre>${esc((k.body || "").slice(0, 300))}</pre>
    <button data-k="${k.id}">delete</button></div>`).join("") || "<p>empty</p>";
  document.querySelectorAll("[data-k]").forEach((b) => b.onclick = async () => {
    await api(`/api/knowledge/${b.dataset.k}`, { method: "DELETE" }); loadKnowledge();
  });
}

async function loadSystem() { $("#system").textContent = JSON.stringify(await api("/api/system"), null, 2); }
async function loadPlugins() {
  const rows = await api("/api/plugins");
  $("#plugins").innerHTML = rows.map((p) =>
    `<div class="card"><b>${esc(p.name)}</b> v${esc(p.version)}<small>${esc(p.capabilities)}</small></div>`).join("") || "<p>none loaded</p>";
}

$("#launch").onclick = async () => {
  const proj = (await api("/api/projects", { method: "POST", body: JSON.stringify({ name: "adhoc" }) })).id;
  const r = await api("/api/tasks", { method: "POST", body: JSON.stringify({
    project_id: proj, requirement: $("#requirement").value || "analyze",
    target: $("#target").value, kind: $("#kind").value }) });
  openTask(r.id);
};
$("#ksearch").onclick = loadKnowledge;

function connect() {
  const ws = new WebSocket(`ws://${location.host}/ws?token=${encodeURIComponent(token)}`);
  ws.onopen = () => { $("#conn").textContent = "live"; $("#conn").className = "ok"; };
  ws.onclose = () => { $("#conn").textContent = "reconnecting"; setTimeout(connect, 2000); };
  ws.onmessage = (e) => {
    const ev = JSON.parse(e.data);
    if (ev.topic.startsWith("step.") && ev.task_id === $("#dt-title").dataset.id) openTask(ev.task_id);
    if (ev.topic === "finding") loadFindings();
    if (ev.topic === "task.created") loadTasks();
  };
}

loadTasks(); loadApprovals(); connect();