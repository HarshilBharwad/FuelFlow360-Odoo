const state = {
  data: null,
  status: null,
};

const els = {
  backendState: document.querySelector("#backend-state"),
  odooStatus: document.querySelector("#odoo-status"),
  statusList: document.querySelector("#status-list"),
  metricEquipment: document.querySelector("#metric-equipment"),
  metricRequests: document.querySelector("#metric-requests"),
  metricEmployees: document.querySelector("#metric-employees"),
  metricLocations: document.querySelector("#metric-locations"),
  pageTitle: document.querySelector("#page-title"),
  assetCount: document.querySelector("#asset-count"),
  requestCount: document.querySelector("#request-count"),
  employeeCount: document.querySelector("#employee-count"),
  locationCount: document.querySelector("#location-count"),
  assetsTable: document.querySelector("#assets-table"),
  requestsBoard: document.querySelector("#requests-board"),
  employeesList: document.querySelector("#employees-list"),
  locationsList: document.querySelector("#locations-list"),
  copilotAnswer: document.querySelector("#copilot-answer"),
  requestForm: document.querySelector("#request-form"),
  requestDialog: document.querySelector("#request-dialog"),
  copilotQuestion: document.querySelector("#copilot-question"),
};

function label(name) {
  return {
    ODOO_URL: "Odoo URL",
    ODOO_DB: "Odoo database",
    ODOO_USERNAME: "Odoo user",
    ODOO_API_KEY: "Odoo API key",
  }[name] || name;
}

function x2many(value) {
  return Array.isArray(value) ? value[1] : "";
}

async function loadJson(url, options) {
  const response = await fetch(url, options);
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `Request failed: ${url}`);
  return payload;
}

function renderStatus() {
  const required = state.status.required;
  els.backendState.textContent = state.status.odoo_ready ? "Connected" : "Needs credentials";
  els.odooStatus.textContent = state.status.odoo_ready ? "Ready for Odoo RPC" : "Missing credentials";
  els.odooStatus.className = state.status.odoo_ready ? "good" : "bad";
  els.statusList.innerHTML = Object.entries(required)
    .map(([key, ready]) => `
      <div class="status-row">
        <span>${label(key)}</span>
        <span class="${ready ? "good" : "bad"}">${ready ? "Set" : "Missing"}</span>
      </div>
    `)
    .join("");
  els.metricEquipment.textContent = state.data.summary.equipment;
  els.metricRequests.textContent = state.data.summary.requests;
  els.metricEmployees.textContent = state.data.summary.employees;
  els.metricLocations.textContent = state.data.summary.locations;
  els.assetCount.textContent = `${state.data.summary.equipment} records`;
  els.requestCount.textContent = `${state.data.summary.requests} requests`;
  els.employeeCount.textContent = `${state.data.summary.employees} records`;
  els.locationCount.textContent = `${state.data.summary.locations} records`;
}

function renderAssets() {
  els.assetsTable.innerHTML = state.data.equipment
    .map((item) => `
      <tr>
        <td>${item.name}</td>
        <td>${x2many(item.location_id)}</td>
        <td>${x2many(item.category_id)}</td>
        <td>${x2many(item.technician_user_id) || x2many(item.employee_id) || "Unassigned"}</td>
      </tr>
    `)
    .join("");
}

function renderRequests() {
  const groups = new Map();
  state.data.requests.forEach((request) => {
    const stage = x2many(request.stage_id) || "Unknown";
    if (!groups.has(stage)) groups.set(stage, []);
    groups.get(stage).push(request);
  });
  els.requestsBoard.innerHTML = Array.from(groups.entries())
    .map(([stage, items]) => `
      <section class="board-col">
        <h4>${stage}</h4>
        ${items.map((request) => `
          <article class="mini-card">
            <strong>${request.name}</strong>
            <span>${x2many(request.equipment_id)}</span>
            <small>${request.schedule_date || ""}</small>
          </article>
        `).join("")}
      </section>
    `)
    .join("");
}

function renderEmployees() {
  els.employeesList.innerHTML = state.data.employees
    .map((employee) => `
      <div class="stack-item">
        <strong>${employee.name}</strong>
        <span>${employee.job_title || ""}</span>
        <small>${employee.work_email || ""}</small>
      </div>
    `)
    .join("");
}

function renderLocations() {
  els.locationsList.innerHTML = state.data.locations
    .map((location) => `
      <div class="stack-item">
        <strong>${location.name}</strong>
        <span>${location.complete_name || ""}</span>
      </div>
    `)
    .join("");
}

async function refreshData() {
  state.status = await loadJson("/api/status");
  state.data = await loadJson("/api/data");
  renderStatus();
  renderAssets();
  renderRequests();
  renderEmployees();
  renderLocations();
}

function switchView(view) {
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  document.querySelectorAll(".view").forEach((panel) => {
    panel.classList.toggle("active", panel.dataset.viewPanel === view);
  });
  els.pageTitle.textContent = view.charAt(0).toUpperCase() + view.slice(1);
}

async function runCopilot() {
  els.copilotAnswer.textContent = "Thinking...";
  const answer = await loadJson(`/api/copilot?q=${encodeURIComponent(els.copilotQuestion.value)}`);
  els.copilotAnswer.textContent = answer.answer;
}

async function submitRequest(event) {
  event.preventDefault();
  const form = new FormData(els.requestForm);
  const payload = Object.fromEntries(form.entries());
  const result = await loadJson("/api/maintenance-requests", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  els.requestDialog.close();
  await refreshData();
  els.copilotAnswer.textContent = `Created request ${result.name} for ${result.equipment_name}`;
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchView(btn.dataset.view));
});

document.querySelector("#refresh-btn").addEventListener("click", refreshData);
document.querySelector("#new-request-btn").addEventListener("click", () => els.requestDialog.showModal());
document.querySelector("#copilot-btn").addEventListener("click", runCopilot);
document.querySelectorAll('[data-action="copilot"]').forEach((btn) => btn.addEventListener("click", runCopilot));
document.querySelectorAll('[data-action="open-maintenance"]').forEach((btn) => btn.addEventListener("click", () => window.open("https://fuelflow.odoo.com/odoo/maintenance", "_blank", "noreferrer")));
document.querySelectorAll('[data-action="open-employees"]').forEach((btn) => btn.addEventListener("click", () => window.open("https://fuelflow.odoo.com/odoo/employees", "_blank", "noreferrer")));
document.querySelectorAll('[data-action="open-settings"]').forEach((btn) => btn.addEventListener("click", () => window.open("https://fuelflow.odoo.com/odoo/settings", "_blank", "noreferrer")));
els.requestForm.addEventListener("submit", submitRequest);

refreshData().catch((error) => {
  document.body.innerHTML = `<main class="shell"><section class="card"><h1>FuelFlow 360</h1><p>${error.message}</p></section></main>`;
});
