let selectedId = null;
let pollTimer = null;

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
  document.getElementById("detail").hidden = false;
  document.getElementById("detail-title").textContent = dev.name;
  document.getElementById("config-editor").value = JSON.stringify(dev.config, null, 2);
  document.getElementById("save-msg").textContent = "";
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

async function refreshTelemetry() {
  if (!selectedId) return;
  const rows = await api("/devices/" + selectedId + "/telemetry?limit=20");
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
  try {
    const cfg = JSON.parse(document.getElementById("config-editor").value);
    await api("/devices/" + selectedId + "/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cfg),
    });
    msg.textContent = "Saved + pushed.";
  } catch (err) {
    msg.textContent = "Error: " + err.message;
  }
});

loadDevices();
