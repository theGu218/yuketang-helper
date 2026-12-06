// 前端逻辑：登录轮询 + 多任务批次轮询 + 下载。原生 JS，无构建。
const $ = (id) => document.getElementById(id);
const show = (el) => el.classList.remove("hidden");
const hide = (el) => el.classList.add("hidden");

let loginTimer = null, batchTimer = null, lastQr = 0;

async function api(path, opts) {
  const r = await fetch(path, opts);
  let data = null;
  try { data = await r.json(); } catch (e) {}
  return { ok: r.ok, status: r.status, data };
}
function setError(msg) {
  const box = $("errorBox");
  if (!msg) { hide(box); box.textContent = ""; return; }
  box.textContent = "⚠️ " + msg; show(box);
}

// ---------- 登录 ----------
function showLogin() { show($("loginCard")); hide($("mainCard")); hide($("logoutBtn")); startLogin(); }
function showMain() { hide($("loginCard")); show($("mainCard")); show($("logoutBtn")); if (loginTimer) { clearInterval(loginTimer); loginTimer = null; } }

async function startLogin() {
  setError(""); $("loginStatus").textContent = "正在获取二维码…"; hide($("retryLogin"));
  await api("/api/login/start", { method: "POST" });
  if (loginTimer) clearInterval(loginTimer);
  loginTimer = setInterval(pollLogin, 1000); pollLogin();
}
async function pollLogin() {
  const { data } = await api("/api/login/status");
  if (!data) return;
  $("loginStatus").textContent = data.message || "";
  const st = data.state;
  if (st === "success") { if (loginTimer) { clearInterval(loginTimer); loginTimer = null; } await refreshState(); showMain(); return; }
  if (st === "waiting" || st === "expired" || st === "scanned") {
    hide($("retryLogin"));
    const now = Date.now();
    if (now - lastQr > 2500) {
      lastQr = now; const img = $("qrImg");
      img.onload = () => { img.style.display = "block"; hide($("qrPlaceholder")); };
      img.src = "/api/login/qrcode?t=" + now;
    }
  } else if (st === "error") { $("loginStatus").textContent = data.message || "登录失败"; show($("retryLogin")); }
}
async function refreshState() {
  const { data } = await api("/api/state");
  if (data) $("hostBadge").textContent = data.host.replace(/^https?:\/\//, "");
  return data ? data.logged_in : false;
}

// ---------- 爬取（多任务） ----------
async function startCrawl() {
  setError("");
  const urls = $("urlInput").value.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
  if (!urls.length) { setError("请先粘贴至少一个课程链接"); return; }
  const mode = (document.querySelector('input[name="mode"]:checked') || {}).value || "merge";
  const formats = [];
  if ($("fmtPdf").checked) formats.push("pdf");
  if ($("fmtPptx").checked) formats.push("pptx");
  if (!formats.length) formats.push("pdf");

  $("crawlBtn").disabled = true;
  hide($("resultCard")); show($("progressCard")); $("tasksBox").innerHTML = "";

  const { ok, status, data } = await api("/api/crawl", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ urls, mode, formats }),
  });
  if (!ok) {
    $("crawlBtn").disabled = false; hide($("progressCard"));
    if (status === 401) { setError("登录态已失效，请重新扫码"); showLogin(); }
    else setError((data && data.detail) || "提交失败");
    return;
  }
  const batchId = data.batch_id;
  if (batchTimer) clearInterval(batchTimer);
  batchTimer = setInterval(() => pollBatch(batchId), 800);
  pollBatch(batchId);
}

const STATE_LABEL = { queued: "排队中", running: "运行中", done: "完成", error: "失败" };

async function pollBatch(batchId) {
  const { data } = await api("/api/batch/" + batchId);
  if (!data) return;
  renderTasks(data.tasks);
  const allDone = data.tasks.every(t => t.state === "done" || t.state === "error");
  if (allDone) {
    clearInterval(batchTimer); batchTimer = null;
    $("crawlBtn").disabled = false;
    renderResult(data.tasks);
  }
}

function renderTasks(tasks) {
  const box = $("tasksBox"); box.innerHTML = "";
  tasks.forEach((t, i) => {
    const pct = t.total > 0 ? Math.round((t.done / t.total) * 100) : (t.state === "done" ? 100 : 0);
    const name = t.lesson_title || ("任务 " + (i + 1));
    const row = document.createElement("div"); row.className = "task";
    row.innerHTML =
      '<div class="task-head"><span class="task-name">' + escapeHtml(name) + '</span>' +
      '<span class="state state-' + t.state + '">' + (STATE_LABEL[t.state] || t.state) + '</span></div>' +
      '<div class="bar"><div class="bar-fill" style="width:' + pct + '%"></div></div>' +
      '<div class="task-msg">' + escapeHtml(t.message || "") + (t.total > 0 ? '（' + t.done + '/' + t.total + '）' : '') + '</div>';
    box.appendChild(row);
  });
}

function escapeHtml(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function fmtSize(n) { if (n > 1048576) return (n / 1048576).toFixed(1) + " MB"; if (n > 1024) return (n / 1024).toFixed(0) + " KB"; return n + " B"; }

function renderResult(tasks) {
  const okTasks = tasks.filter(t => t.state === "done");
  const files = [];
  okTasks.forEach(t => (t.results || []).forEach(r => files.push(r)));
  if (!files.length) {
    const errs = tasks.filter(t => t.state === "error").map(t => t.error).join("；");
    setError(errs || "没有生成任何文件"); hide($("progressCard")); return;
  }
  show($("resultCard"));
  $("resultSummary").textContent = "完成 " + okTasks.length + " 个任务，共 " + files.length + " 个文件。";
  const box = $("downloads"); box.innerHTML = "";
  files.forEach(r => {
    const row = document.createElement("div"); row.className = "dl";
    const meta = document.createElement("div"); meta.className = "meta";
    meta.innerHTML = '<span class="fmt">' + r.format.toUpperCase() + '</span>' + escapeHtml(r.name) + ' · ' + fmtSize(r.size);
    const a = document.createElement("a"); a.href = r.url; a.textContent = "下载"; a.download = r.name;
    row.appendChild(meta); row.appendChild(a); box.appendChild(row);
  });
}

// ---------- 事件 ----------
$("crawlBtn").addEventListener("click", startCrawl);
$("retryLogin").addEventListener("click", startLogin);
$("logoutBtn").addEventListener("click", async () => {
  await api("/api/login/logout", { method: "POST" });
  hide($("resultCard")); hide($("progressCard")); setError(""); showLogin();
});

(async function init() { const logged = await refreshState(); if (logged) showMain(); else showLogin(); })();
