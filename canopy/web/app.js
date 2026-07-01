let selectedId = null;
let selectedDevice = null;
let pollTimer = null;
let chartMetric = null;

async function api(path, opts) {
  const res = await fetch("/api" + path, opts);
  if (!res.ok) throw new Error((await res.text()) || res.status);
  return res.status === 204 ? null : res.json();
}

async function loadDevices() {
  const devices = await api("/devices");
  const ul = document.getElementById("device-list");
  ul.innerHTML = "";
  devices.forEach((d) => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.textContent = d.name + "  (" + d.device_id.slice(0, 8) + ")";
    btn.onclick = () => selectDevice(d.device_id);
    li.appendChild(btn);
    ul.appendChild(li);
  });
}

async function selectDevice(id) {
  selectedId = id;
  const dev = await api("/devices/" + id);
  selectedDevice = dev;
  document.getElementById("detail").hidden = false;
  document.getElementById("detail-title").textContent = dev.name;
  document.getElementById("rename-input").value = dev.name;
  document.getElementById("config-editor").value = JSON.stringify(dev.config, null, 2);
  document.getElementById("save-msg").textContent = "";
  chartMetric = null;
  renderOverrides(dev);
  if (pollTimer) clearInterval(pollTimer);
  refreshTelemetry();
  refreshStatus();
  pollTimer = setInterval(() => { refreshTelemetry(); refreshStatus(); }, 3000);
}

async function refreshStatus() {
  if (!selectedId) return;
  try {
    const s = await api("/devices/" + selectedId + "/status");
    document.getElementById("status-badge").textContent = s.status;
  } catch (err) {
    // leave the badge unchanged on error
  }
}

// ---- Presets ----
async function loadPresets() {
  const presets = await api("/presets");
  const box = document.getElementById("presets");
  box.innerHTML = "";
  presets.forEach((p) => {
    const btn = document.createElement("button");
    btn.textContent = "Apply: " + p.name;
    btn.title = p.description;
    btn.onclick = () => applyPreset(p);
    box.appendChild(btn);
  });
}

function applyPreset(p) {
  const cfg = JSON.parse(JSON.stringify(p.config));
  if (selectedDevice) {
    cfg.device_id = selectedDevice.device_id;
    cfg.name = selectedDevice.name;
  }
  document.getElementById("config-editor").value = JSON.stringify(cfg, null, 2);
  document.getElementById("save-msg").textContent =
    "Loaded '" + p.name + "' preset — review and Save to apply.";
}

// ---- Manual override ----
function renderOverrides(dev) {
  const box = document.getElementById("overrides");
  box.innerHTML = "";
  const actuators = dev.config.actuators || [];
  if (!actuators.length) {
    box.textContent = "No actuators configured.";
    return;
  }
  actuators.forEach((a) => {
    const row = document.createElement("div");
    row.className = "override-row";
    const label = document.createElement("span");
    label.textContent = a.id;
    row.appendChild(label);
    ["on", "off", "auto"].forEach((mode) => {
      const btn = document.createElement("button");
      btn.textContent = mode;
      btn.onclick = () => sendCommand(a.id, mode);
      row.appendChild(btn);
    });
    box.appendChild(row);
  });
  refreshOverrideNote();
}

function showOverrides(ov) {
  const keys = Object.keys(ov || {});
  document.getElementById("override-note").textContent =
    keys.length ? "Active overrides: " + JSON.stringify(ov) : "No active overrides (all on auto).";
}

async function refreshOverrideNote() {
  if (!selectedId) return;
  try {
    showOverrides(await api("/devices/" + selectedId + "/command"));
  } catch (err) {
    // ignore
  }
}

async function sendCommand(actuator, mode) {
  try {
    const ov = await api("/devices/" + selectedId + "/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ actuator, mode }),
    });
    showOverrides(ov);
  } catch (err) {
    alert("Command failed: " + err.message);
  }
}

// ---- Telemetry + chart ----
async function refreshTelemetry() {
  if (!selectedId) return;
  const rows = await api("/devices/" + selectedId + "/telemetry?limit=50"); // oldest-first
  renderTelemetryTable(rows);
  updateChart(rows);
}

function renderTelemetryTable(rows) {
  const tbody = document.querySelector("#telemetry tbody");
  tbody.innerHTML = "";
  rows.slice().reverse().forEach((r) => {
    const tr = document.createElement("tr");
    const cells = [
      r.ts || "",
      JSON.stringify(r.payload.readings || {}),
      JSON.stringify(r.payload.actuators || {}),
    ];
    cells.forEach((value) => {
      const td = document.createElement("td");
      td.textContent = value;
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
}

function updateChart(rows) {
  const sel = document.getElementById("chart-metric");
  const keys = new Set();
  rows.forEach((r) => {
    const readings = (r.payload && r.payload.readings) || {};
    Object.keys(readings).forEach((k) => {
      if (typeof readings[k] === "number") keys.add(k);
    });
  });
  const keyList = Array.from(keys).sort();
  const current = Array.from(sel.options).map((o) => o.value);
  if (current.join(",") !== keyList.join(",")) {
    sel.innerHTML = "";
    keyList.forEach((k) => {
      const opt = document.createElement("option");
      opt.value = k;
      opt.textContent = k;
      sel.appendChild(opt);
    });
  }
  if (!chartMetric || !keyList.includes(chartMetric)) {
    chartMetric = keyList[0] || null;
  }
  if (chartMetric) sel.value = chartMetric;
  const series = rows
    .map((r) => (r.payload && r.payload.readings ? r.payload.readings[chartMetric] : undefined))
    .filter((v) => typeof v === "number");
  drawChart(series);
}

function drawChart(values) {
  const canvas = document.getElementById("chart");
  const ctx = canvas.getContext("2d");
  const W = canvas.width, H = canvas.height, pad = 28;
  ctx.clearRect(0, 0, W, H);
  ctx.strokeStyle = "#d7e0d7";
  ctx.strokeRect(0.5, 0.5, W - 1, H - 1);
  ctx.font = "11px sans-serif";
  if (values.length < 2) {
    ctx.fillStyle = "#888";
    ctx.fillText("Not enough data yet…", pad, H / 2);
    return;
  }
  const min = Math.min(...values), max = Math.max(...values);
  const range = max - min || 1;
  const x = (i) => pad + (i * (W - 2 * pad)) / (values.length - 1);
  const y = (v) => H - pad - ((v - min) * (H - 2 * pad)) / range;
  ctx.fillStyle = "#555";
  ctx.fillText(max.toFixed(1), 4, pad);
  ctx.fillText(min.toFixed(1), 4, H - pad);
  ctx.beginPath();
  ctx.strokeStyle = "#2e7d32";
  ctx.lineWidth = 2;
  values.forEach((v, i) => {
    const px = x(i), py = y(v);
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  });
  ctx.stroke();
}

// ---- Event wiring ----
document.getElementById("chart-metric").addEventListener("change", (e) => {
  chartMetric = e.target.value;
});

document.getElementById("create-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("device-name").value;
  try {
    await api("/devices", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    document.getElementById("device-name").value = "";
    await loadDevices();
  } catch (err) {
    alert("Could not create device: " + err.message);
  }
});

document.getElementById("save-config").addEventListener("click", async () => {
  const msg = document.getElementById("save-msg");
  if (!selectedId) {
    msg.textContent = "Select a device first.";
    return;
  }
  try {
    const cfg = JSON.parse(document.getElementById("config-editor").value);
    await api("/devices/" + selectedId + "/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cfg),
    });
    msg.textContent = "Saved + pushed.";
    await selectDevice(selectedId); // refresh override controls from new actuators
  } catch (err) {
    msg.textContent = "Error: " + err.message;
  }
});

document.getElementById("rename-btn").addEventListener("click", async () => {
  const name = document.getElementById("rename-input").value.trim();
  if (!name || !selectedId) return;
  try {
    await api("/devices/" + selectedId, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    await loadDevices();
    await selectDevice(selectedId);
  } catch (err) {
    alert("Rename failed: " + err.message);
  }
});

document.getElementById("delete-btn").addEventListener("click", async () => {
  if (!selectedId) return;
  if (!confirm("Delete this device and all its telemetry?")) return;
  try {
    await api("/devices/" + selectedId, { method: "DELETE" });
    if (pollTimer) clearInterval(pollTimer);
    selectedId = null;
    selectedDevice = null;
    document.getElementById("detail").hidden = true;
    await loadDevices();
  } catch (err) {
    alert("Delete failed: " + err.message);
  }
});

loadDevices();
loadPresets();
