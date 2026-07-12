const state = {
  data: null,
  status: null,
  crud: { kind: null, id: null },
  user: null,
};

const els = {
  backendState: document.querySelector("#backend-state"),
  odooStatus: document.querySelector("#odoo-status"),
  currentUser: document.querySelector("#current-user"),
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
  equipmentManage: document.querySelector("#equipment-manage"),
  requestManage: document.querySelector("#request-manage"),
  employeeManage: document.querySelector("#employee-manage"),
  locationManage: document.querySelector("#location-manage"),
  notificationList: document.querySelector("#notification-list"),
  auditList: document.querySelector("#audit-list"),
  copilotAnswer: document.querySelector("#copilot-answer"),
  requestForm: document.querySelector("#request-form"),
  requestDialog: document.querySelector("#request-dialog"),
  crudDialog: document.querySelector("#crud-dialog"),
  crudForm: document.querySelector("#crud-form"),
  crudTitle: document.querySelector("#crud-title"),
  crudFields: document.querySelector("#crud-fields"),
  copilotQuestion: document.querySelector("#copilot-question"),
  requestCancel: document.querySelector("#request-cancel"),
  crudCancel: document.querySelector("#crud-cancel"),
  logoutBtn: document.querySelector("#logout-btn"),
  qrImage: document.querySelector("#qr-image"),
  qrRefresh: document.querySelector("#qr-refresh"),
  qrDialog: document.querySelector("#qr-dialog"),
  qrDialogImage: document.querySelector("#qr-dialog-image"),
};

const CRUD_META = {
  equipment: {
    title: "Equipment",
    endpoint: "equipment",
    fields: [
      { name: "name", label: "Name", type: "text", required: true },
      { name: "category_id", label: "Category", type: "relation", source: "categories" },
      { name: "location_id", label: "Location", type: "relation", source: "locations" },
      { name: "technician_user_id", label: "Technician", type: "relation", source: "employees" },
      { name: "employee_id", label: "Employee", type: "relation", source: "employees" },
      { name: "note", label: "Note", type: "textarea" },
    ],
  },
  request: {
    title: "Maintenance Request",
    endpoint: "request",
    fields: [
      { name: "name", label: "Title", type: "text", required: true },
      { name: "equipment_id", label: "Equipment", type: "relation", source: "equipment" },
      { name: "category_id", label: "Category", type: "relation", source: "categories" },
      { name: "priority", label: "Priority", type: "select", options: [["1", "Low"], ["2", "Medium"], ["3", "High"]] },
      { name: "maintenance_type", label: "Type", type: "select", options: [["corrective", "Corrective"], ["preventive", "Preventive"]] },
      { name: "schedule_date", label: "Schedule Date", type: "date" },
      { name: "description", label: "Description", type: "textarea" },
    ],
  },
  employee: {
    title: "Employee",
    endpoint: "employee",
    fields: [
      { name: "name", label: "Name", type: "text", required: true },
      { name: "work_email", label: "Work Email", type: "text" },
      { name: "job_title", label: "Job Title", type: "text" },
      { name: "work_location", label: "Work Location", type: "text" },
    ],
  },
  location: {
    title: "Location",
    endpoint: "location",
    fields: [
      { name: "name", label: "Name", type: "text", required: true },
      { name: "complete_name", label: "Complete Name", type: "text" },
      { name: "usage", label: "Usage", type: "select", options: [["internal", "Internal"], ["customer", "Customer"], ["supplier", "Supplier"]] },
    ],
  },
};

const CRUD_COLLECTION = {
  equipment: "equipment",
  request: "requests",
  employee: "employees",
  location: "locations",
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

function relationOptions(kind) {
  const rows = state.data?.[kind] || [];
  return rows.map((row) => ({ value: String(row.id), label: row.name || row.complete_name || `#${row.id}` }));
}

function loadJson(url, options) {
  const token = localStorage.getItem("fuelflow_token");
  const mergedOptions = {
    ...options,
    headers: {
      ...(options?.headers || {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  };
  return fetch(url, mergedOptions).then(async (response) => {
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || `Request failed: ${url}`);
    return payload;
  });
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
  els.currentUser.textContent = state.user ? `${state.user.username} (${state.user.role})` : "";
}

function renderAssets() {
  if (!state.data.equipment.length) {
    els.assetsTable.innerHTML = `<tr><td colspan="4" class="empty-state">No equipment yet. Add your first asset.</td></tr>`;
    return;
  }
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
  if (!state.data.requests.length) {
    els.requestsBoard.innerHTML = `<div class="empty-state">No maintenance requests yet. Create one to begin.</div>`;
    return;
  }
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
  if (!state.data.employees.length) {
    els.employeesList.innerHTML = `<div class="empty-state">No employees yet. Add the first one.</div>`;
    return;
  }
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
  if (!state.data.locations.length) {
    els.locationsList.innerHTML = `<div class="empty-state">No locations yet. Add the first branch.</div>`;
    return;
  }
  els.locationsList.innerHTML = state.data.locations
    .map((location) => `
      <div class="stack-item">
        <strong>${location.name}</strong>
        <span>${location.complete_name || ""}</span>
      </div>
    `)
    .join("");
}

function recordText(kind, record) {
  if (kind === "equipment") return [record.name, x2many(record.category_id), x2many(record.location_id)].filter(Boolean).join(" · ");
  if (kind === "request") return [record.name, x2many(record.equipment_id), x2many(record.stage_id)].filter(Boolean).join(" · ");
  if (kind === "employee") return [record.name, record.job_title, record.work_email].filter(Boolean).join(" · ");
  return [record.name, record.complete_name, record.usage].filter(Boolean).join(" · ");
}

function renderManage() {
  const blocks = [
    ["equipment", els.equipmentManage],
    ["request", els.requestManage],
    ["employee", els.employeeManage],
    ["location", els.locationManage],
  ];
  for (const [kind, target] of blocks) {
    const items = state.data[CRUD_COLLECTION[kind]];
    if (!items.length) {
      target.innerHTML = `<div class="empty-state">No ${CRUD_META[kind].title.toLowerCase()} records yet.</div>`;
      continue;
    }
    target.innerHTML = items
      .map((record) => `
        <div class="manage-row">
          <strong>${recordText(kind, record)}</strong>
          <div class="row-actions">
            <button class="icon-btn" type="button" data-edit-kind="${kind}" data-edit-id="${record.id}" aria-label="Edit ${kind}">✎</button>
            <button class="icon-btn" type="button" data-delete-kind="${kind}" data-delete-id="${record.id}" aria-label="Delete ${kind}">🗑</button>
            <button class="icon-btn" type="button" data-action="qr" data-qr-kind="${kind}" data-qr-id="${record.id}" aria-label="QR ${kind}">QR</button>
          </div>
        </div>
      `)
      .join("");
  }
}

function renderActivity() {
  const notifications = state.data.notifications || [];
  const audit = state.data.audit || [];
  els.notificationList.innerHTML = notifications.length
    ? notifications.map((item) => `<div class="stack-item"><strong>${item.title}</strong><small>${item.body}</small></div>`).join("")
    : `<div class="empty-state">No notifications yet.</div>`;
  els.auditList.innerHTML = audit.length
    ? audit.map((item) => `<div class="stack-item"><strong>${item.action} ${item.kind}</strong><small>${item.note}</small></div>`).join("")
    : `<div class="empty-state">No audit events yet.</div>`;
}

async function loadQr(kind = "equipment", id = 1) {
  const result = await loadJson(`/api/qr?kind=${encodeURIComponent(kind)}&id=${encodeURIComponent(id)}`);
  els.qrImage.src = result.url;
}

async function refreshData() {
  const me = await loadJson("/api/me");
  state.user = me.user;
  state.status = await loadJson("/api/status");
  state.data = await loadJson("/api/data");
  renderStatus();
  renderAssets();
  renderRequests();
  renderEmployees();
  renderLocations();
  renderManage();
  renderActivity();
  if (state.user?.role === "admin") {
    loadQr("equipment", 1).catch(() => {});
  }
}

function switchView(view) {
  document.querySelectorAll(".nav-btn").forEach((btn) => btn.classList.toggle("active", btn.dataset.view === view));
  document.querySelectorAll(".view").forEach((panel) => panel.classList.toggle("active", panel.dataset.viewPanel === view));
  els.pageTitle.textContent = view.charAt(0).toUpperCase() + view.slice(1);
}

function isAdmin() {
  return state.user?.role === "admin";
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

function fieldValue(kind, record, field) {
  const value = record[field];
  if (field.endsWith("_id")) return Array.isArray(value) ? String(value[0]) : "";
  return value ?? "";
}

function renderCrudFields(kind, record = {}) {
  const meta = CRUD_META[kind];
  els.crudTitle.textContent = `${record.id ? "Edit" : "Add"} ${meta.title}`;
  els.crudFields.innerHTML = meta.fields.map((field) => {
    const value = fieldValue(kind, record, field.name);
    if (field.type === "textarea") {
      return `<label>${field.label}<textarea name="${field.name}">${value}</textarea></label>`;
    }
    if (field.type === "select") {
      return `
        <label>${field.label}
          <select name="${field.name}">
            ${field.options.map(([optionValue, optionLabel]) => `<option value="${optionValue}" ${String(value) === optionValue ? "selected" : ""}>${optionLabel}</option>`).join("")}
          </select>
        </label>`;
    }
    if (field.type === "relation") {
      const options = relationOptions(field.source);
      return `
        <label>${field.label}
          <select name="${field.name}">
            <option value="">--</option>
            ${options.map((option) => `<option value="${option.value}" ${String(value) === option.value ? "selected" : ""}>${option.label}</option>`).join("")}
          </select>
        </label>`;
    }
    return `<label>${field.label}<input name="${field.name}" type="${field.type}" value="${value}" ${field.required ? "required" : ""} /></label>`;
  }).join("");
}

function openCrud(kind, record) {
  state.crud = { kind, id: record?.id ?? null };
  renderCrudFields(kind, record);
  els.crudDialog.showModal();
}

async function submitCrud(event) {
  event.preventDefault();
  const { kind, id } = state.crud;
  const form = new FormData(els.crudForm);
  const payload = Object.fromEntries(form.entries());
  const endpoint = `/api/${CRUD_META[kind].endpoint}${id ? `/${id}` : ""}`;
  await loadJson(endpoint, {
    method: id ? "PATCH" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  els.crudDialog.close();
  await refreshData();
}

async function deleteCrud(kind, id) {
  if (!confirm(`Delete this ${CRUD_META[kind].title.toLowerCase()}?`)) return;
  await loadJson(`/api/${CRUD_META[kind].endpoint}/${id}`, { method: "DELETE" });
  await refreshData();
}

document.querySelectorAll(".nav-btn").forEach((btn) => btn.addEventListener("click", () => switchView(btn.dataset.view)));
document.querySelector("#refresh-btn").addEventListener("click", refreshData);
document.querySelector("#new-request-btn").addEventListener("click", () => els.requestDialog.showModal());
els.requestCancel.addEventListener("click", () => els.requestDialog.close());
els.crudCancel.addEventListener("click", () => els.crudDialog.close());
els.qrRefresh?.addEventListener("click", () => loadQr("equipment", 1));
document.querySelector("#copilot-btn").addEventListener("click", runCopilot);
document.querySelectorAll('[data-action="copilot"]').forEach((btn) => btn.addEventListener("click", runCopilot));
document.querySelectorAll('[data-action="open-maintenance"]').forEach((btn) => btn.addEventListener("click", () => window.open("https://fuelflow.odoo.com/odoo/maintenance", "_blank", "noreferrer")));
document.querySelectorAll('[data-action="open-employees"]').forEach((btn) => btn.addEventListener("click", () => window.open("https://fuelflow.odoo.com/odoo/employees", "_blank", "noreferrer")));
document.querySelectorAll('[data-action="open-settings"]').forEach((btn) => btn.addEventListener("click", () => window.open("https://fuelflow.odoo.com/odoo/settings", "_blank", "noreferrer")));
document.querySelectorAll("[data-crud-add]").forEach((btn) => btn.addEventListener("click", () => openCrud(btn.dataset.crudAdd)));
document.querySelector(".nav-btn[data-view='admin']").addEventListener("click", () => {
  if (!isAdmin()) {
    els.copilotAnswer.textContent = "Admin access only.";
  }
});
document.addEventListener("click", (event) => {
  const edit = event.target.closest("[data-edit-kind]");
  const del = event.target.closest("[data-delete-kind]");
  if (edit) {
    const kind = edit.dataset.editKind;
    const id = Number(edit.dataset.editId);
    const collection = CRUD_COLLECTION[kind];
    openCrud(kind, state.data[collection].find((item) => item.id === id));
  }
  if (del) {
    deleteCrud(del.dataset.deleteKind, Number(del.dataset.deleteId));
  }
});
els.requestForm.addEventListener("submit", submitRequest);
els.crudForm.addEventListener("submit", submitCrud);
document.querySelector("#logout-btn")?.addEventListener("click", () => {
  localStorage.removeItem("fuelflow_token");
  localStorage.removeItem("fuelflow_user");
  location.href = "/login";
});

refreshData().catch((error) => {
  if (error.message.includes("Not authenticated")) {
    location.href = "/login";
    return;
  }
  document.body.innerHTML = `<main class="shell"><section class="card"><h1>FuelFlow 360</h1><p>${error.message}</p></section></main>`;
});

document.addEventListener("click", async (event) => {
  const qrButton = event.target.closest("[data-action='qr']");
  if (!qrButton) return;
  const kind = qrButton.dataset.qrKind || "equipment";
  const id = qrButton.dataset.qrId || "1";
  const result = await loadJson(`/api/qr?kind=${encodeURIComponent(kind)}&id=${encodeURIComponent(id)}`);
  els.qrDialogImage.src = result.url;
  els.qrDialog.showModal();
});
