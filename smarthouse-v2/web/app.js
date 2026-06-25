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
  pollTimer = setInterval(refreshTelemetry, 3000);
}

async function refreshTelemetry() {
  if (!selectedId) return;
  const rows = await api("/devices/" + selectedId + "/telemetry?limit=20");
  const tbody = document.querySelector("#telemetry tbody");
  tbody.innerHTML = "";
  rows.slice().reverse().forEach((r) => {
    const tr = document.createElement("tr");
    tr.innerHTML =
      "<td>" + (r.ts || "") + "</td>" +
      "<td>" + JSON.stringify(r.payload.readings || {}) + "</td>" +
      "<td>" + JSON.stringify(r.payload.actuators || {}) + "</td>";
    tbody.appendChild(tr);
  });
}

document.getElementById("create-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = document.getElementById("device-name").value;
  await api("/devices", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  document.getElementById("device-name").value = "";
  loadDevices();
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
