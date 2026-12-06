// 前端逻辑：登录轮询 + 爬取任务轮询 + 下载。原生 JS，无构建。
const $ = (id) => document.getElementById(id);
const show = (el) => el.classList.remove("hidden");
const hide = (el) => el.classList.add("hidden");

let loginTimer = null, taskTimer = null, lastQr = 0;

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
function showLogin() {
  show($("loginCard")); hide($("mainCard")); hide($("logoutBtn"));
  startLogin();
}
function showMain() {
  hide($("loginCard")); show($("mainCard")); show($("logoutBtn"));
  if (loginTimer) { clearInterval(loginTimer); loginTimer = null; }
}

async function startLogin() {
  setError("");
  $("loginStatus").textContent = "正在获取二维码…";
  hide($("retryLogin"));
  await api("/api/login/start", { method: "POST" });
  if (loginTimer) clearInterval(loginTimer);
  loginTimer = setInterval(pollLogin, 1000);
  pollLogin();
}

async function pollLogin() {
  const { data } = await api("/api/login/status");
  if (!data) return;
  $("loginStatus").textContent = data.message || "";
  const st = data.state;
  if (st === "success") {
    if (loginTimer) { clearInterval(loginTimer); loginTimer = null; }
    await refreshState();
    showMain();
    return;
  }
  if (st === "waiting" || st === "expired" || st === "scanned") {
    hide($("retryLogin"));
    const now = Date.now();
    if (now - lastQr > 2500) {
      lastQr = now;
      const img = $("qrImg");
      img.onload = () => { img.style.display = "block"; hide($("qrPlaceholder")); };
      img.src = "/api/login/qrcode?t=" + now;
    }
  } else if (st === "error") {
    $("loginStatus").textContent = data.message || "登录失败";
    show($("retryLogin"));
  }
}

// ---------- 状态 ----------
async function refreshState() {
  const { data } = await api("/api/state");
  if (data) $("hostBadge").textContent = data.host.replace(/^https?:\/\//, "");
  return data ? data.logged_in : false;
}

// ---------- 爬取 ----------
async function startCrawl() {
  setError("");
  const url = $("urlInput").value.trim();
  if (!url) { setError("请先粘贴课程链接"); return; }
  const formats = [];
  if ($("fmtPdf").checked) formats.push("pdf");
  if ($("fmtPptx").checked) formats.push("pptx");
  if (!formats.length) formats.push("pdf");

  $("crawlBtn").disabled = true;
  hide($("resultCard"));
  show($("progressCard"));
  $("stageText").textContent = "准备"; $("progCount").textContent = "";
  $("barFill").style.width = "0"; $("progMsg").textContent = "提交任务…";

  const { ok, status, data } = await api("/api/crawl", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url, formats }),
  });
  if (!ok) {
    $("crawlBtn").disabled = false;
    hide($("progressCard"));
    if (status === 401) { setError("登录态已失效，请重新扫码"); showLogin(); }
    else setError((data && data.detail) || "提交失败");
    return;
  }
  const taskId = data.task_id;
  if (taskTimer) clearInterval(taskTimer);
  taskTimer = setInterval(() => pollTask(taskId), 800);
  pollTask(taskId);
}

async function pollTask(taskId) {
  const { data } = await api("/api/task/" + taskId);
  if (!data) return;
  $("stageText").textContent = data.stage || "";
  $("progMsg").textContent = data.message || "";
  if (data.total > 0) {
    $("progCount").textContent = data.done + " / " + data.total;
    $("barFill").style.width = Math.round((data.done / data.total) * 100) + "%";
  }
  if (data.state === "done") {
    clearInterval(taskTimer); taskTimer = null;
    $("crawlBtn").disabled = false;
    $("barFill").style.width = "100%";
    renderResult(data);
  } else if (data.state === "error") {
    clearInterval(taskTimer); taskTimer = null;
    $("crawlBtn").disabled = false;
    hide($("progressCard"));
    setError(data.error || "爬取失败");
  }
}

function fmtSize(n) {
  if (n > 1048576) return (n / 1048576).toFixed(1) + " MB";
  if (n > 1024) return (n / 1024).toFixed(0) + " KB";
  return n + " B";
}

function renderResult(data) {
  show($("resultCard"));
  let s = "《" + (data.lesson_title || "课件") + "》 共 " + data.total + " 页";
  if (data.removed) s += "，去重 " + data.removed + " 页";
  if (data.failed) s += "，" + data.failed + " 页失败已跳过";
  $("resultSummary").textContent = s;
  const box = $("downloads"); box.innerHTML = "";
  (data.results || []).forEach((r) => {
    const row = document.createElement("div"); row.className = "dl";
    const meta = document.createElement("div"); meta.className = "meta";
    meta.innerHTML = '<span class="fmt">' + r.format.toUpperCase() + '</span>' + r.name + ' · ' + fmtSize(r.size);
    const a = document.createElement("a"); a.href = r.url; a.textContent = "下载"; a.download = r.name;
    row.appendChild(meta); row.appendChild(a); box.appendChild(row);
  });
}

// ---------- 事件 ----------
$("crawlBtn").addEventListener("click", startCrawl);
$("retryLogin").addEventListener("click", startLogin);
$("logoutBtn").addEventListener("click", async () => {
  await api("/api/login/logout", { method: "POST" });
  hide($("resultCard")); hide($("progressCard")); setError("");
  showLogin();
});

// ---------- 启动 ----------
(async function init() {
  const logged = await refreshState();
  if (logged) showMain(); else showLogin();
})();
