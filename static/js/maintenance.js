// maintenance.js - shows repair jobs, lets staff schedule, start and complete them,
// and lets the Admin delete jobs that are still only Scheduled

const maintBody = document.getElementById("maint-body");
const pageMessage = document.getElementById("page-message");
const addButton = document.getElementById("add-job-button");
const statusFilter = document.getElementById("status-filter");

// Pop-up 1 (schedule a job)
const jobModal = document.getElementById("job-modal");
const jobMessage = document.getElementById("job-message");
const jobForm = document.getElementById("job-form");
const jobSaveButton = document.getElementById("job-save-button");
const jobCancelButton = document.getElementById("job-cancel-button");

const equipmentBox = document.getElementById("equipment-id");
const typeBox = document.getElementById("maint-type");
const startDateBox = document.getElementById("start-date");
const jobStatusBox = document.getElementById("job-status");
const jobCostBox = document.getElementById("job-cost");
const jobDescriptionBox = document.getElementById("job-description");

// Pop-up 2 (complete a job)
const completeModal = document.getElementById("complete-modal");
const completeMessage = document.getElementById("complete-message");
const completeForm = document.getElementById("complete-form");
const completeSaveButton = document.getElementById("complete-save-button");
const completeCancelButton = document.getElementById("complete-cancel-button");

const endDateBox = document.getElementById("end-date");
const finalCostBox = document.getElementById("final-cost");

let isAdmin = false;          // only the Admin may delete jobs
let allJobs = [];             // the jobs we last loaded
let completingId = null;      // which job the "Complete" pop-up is about


// ---------- small helpers ----------

function showPageMessage(text, kind) {
  pageMessage.textContent = text;
  pageMessage.className = "message " + kind;
}

function makeCell(text) {
  const cell = document.createElement("td");
  cell.textContent = text;
  return cell;
}

function makeButton(text, extraClass, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = text;
  button.className = "btn " + extraClass;
  button.addEventListener("click", onClick);
  return button;
}

// If something is empty (null), show a dash instead of the word "null"
function orDash(value) {
  return (value === null || value === undefined || value === "") ? "-" : value;
}

// Turns "Mon, 01 Dec 2025 00:00:00 GMT" into "2025-12-01"
function prettyDate(value) {
  if (value === null || value === undefined) return "-";
  const date = new Date(value);
  if (isNaN(date)) return "-";
  return date.toISOString().slice(0, 10);
}

// Today's date as "2026-11-07", using the clock on this computer
function todayText() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return now.getFullYear() + "-" + month + "-" + day;
}

// "1500.00" becomes "Rs. 1500.00"
function prettyCost(value) {
  if (value === null || value === undefined || value === "") return "-";
  return "Rs. " + value;
}

// A small coloured label. "In Progress" becomes the class "badge-in-progress".
function makeStatusBadge(status) {
  const badge = document.createElement("span");
  badge.className = "badge badge-" + status.toLowerCase().replace(/\s+/g, "-");
  badge.textContent = status;
  return badge;
}


// ---------- showing the table ----------

function drawTable() {
  maintBody.innerHTML = "";

  if (allJobs.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell("No maintenance jobs to show.");
    cell.colSpan = 10;
    row.appendChild(cell);
    maintBody.appendChild(row);
    return;
  }

  for (const job of allJobs) {
    const row = document.createElement("tr");

    row.appendChild(makeCell(job.maintenance_id));
    row.appendChild(makeCell(job.equipment_name));
    row.appendChild(makeCell(job.maint_type));
    row.appendChild(makeCell(orDash(job.description)));
    row.appendChild(makeCell(prettyDate(job.start_date)));
    row.appendChild(makeCell(prettyDate(job.end_date)));
    row.appendChild(makeCell(prettyCost(job.cost)));
    row.appendChild(makeCell(orDash(job.performed_by_name)));

    const statusCell = document.createElement("td");
    statusCell.appendChild(makeStatusBadge(job.status));
    row.appendChild(statusCell);

    // Which buttons does this row get? It depends on where the job is on its road.
    const actionCell = document.createElement("td");
    actionCell.className = "action-cell";

    if (job.status === "Scheduled") {
      actionCell.appendChild(makeButton("Start", "btn-secondary", function () { startJob(job.maintenance_id); }));
      if (isAdmin) {
        actionCell.appendChild(makeButton("Delete", "btn-danger", function () { deleteJob(job.maintenance_id); }));
      }
    } else if (job.status === "In Progress") {
      actionCell.appendChild(makeButton("Complete", "btn-secondary", function () { openCompleteForm(job); }));
    } else {
      actionCell.textContent = "-";
    }
    row.appendChild(actionCell);

    maintBody.appendChild(row);
  }
}

async function loadJobs() {
  let path = "/api/maintenance/";
  if (statusFilter.value !== "") {
    path += "?status=" + encodeURIComponent(statusFilter.value);
  }

  const result = await api(path);

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  allJobs = result.data;
  drawTable();
}

statusFilter.addEventListener("change", loadJobs);


// ---------- filling the Equipment dropdown ----------

async function loadEquipmentChoices() {
  const result = await api("/api/equipment/");

  if (!result.success) {
    showPageMessage("Could not load the equipment list: " + result.error, "error");
    return;
  }

  // Retired equipment can't be maintained, so leave it out
  const usable = result.data.filter(function (item) { return item.status !== "Retired"; });

  equipmentBox.innerHTML = "";

  if (usable.length === 0) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No equipment found";
    equipmentBox.appendChild(option);
    return;
  }

  for (const item of usable) {
    const option = document.createElement("option");
    option.value = item.equipment_id;
    option.textContent = item.equipment_name + " (" + item.lab_name + ")";
    equipmentBox.appendChild(option);
  }
}


// ---------- pop-up 1: schedule a job ----------

function openJobForm() {
  jobForm.reset();
  startDateBox.value = todayText();     // a handy starting guess
  jobMessage.className = "message";
  jobModal.classList.add("open");
}

function closeJobForm() {
  jobModal.classList.remove("open");
}

jobForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  jobMessage.className = "message";

  const body = {
    equipment_id: Number(equipmentBox.value),
    maint_type: typeBox.value,
    start_date: startDateBox.value,
    status: jobStatusBox.value,
    description: jobDescriptionBox.value.trim() === "" ? null : jobDescriptionBox.value.trim(),
    cost: jobCostBox.value === "" ? null : Number(jobCostBox.value)
  };

  jobSaveButton.disabled = true;
  jobSaveButton.textContent = "Saving...";

  const result = await api("/api/maintenance/", { method: "POST", body: body });

  jobSaveButton.disabled = false;
  jobSaveButton.textContent = "Schedule";

  if (!result.success) {
    jobMessage.textContent = result.error;
    jobMessage.className = "message error";
    return;
  }

  closeJobForm();
  showPageMessage(result.data.message + ".", "success");
  loadJobs();
});

jobCancelButton.addEventListener("click", closeJobForm);


// ---------- starting, completing and deleting ----------

async function startJob(maintenanceId) {
  if (!confirm("Start this maintenance? The equipment will be marked Under Maintenance.")) return;

  const result = await api("/api/maintenance/" + maintenanceId + "/start", { method: "POST" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Maintenance started.", "success");
  loadJobs();
}

function openCompleteForm(job) {
  completingId = job.maintenance_id;
  completeForm.reset();
  endDateBox.value = todayText();
  completeMessage.className = "message";
  completeModal.classList.add("open");
}

function closeCompleteForm() {
  completeModal.classList.remove("open");
}

completeForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  completeMessage.className = "message";

  const body = { end_date: endDateBox.value };
  if (finalCostBox.value !== "") {
    body.cost = Number(finalCostBox.value);
  }

  completeSaveButton.disabled = true;
  completeSaveButton.textContent = "Saving...";

  const result = await api("/api/maintenance/" + completingId + "/complete", { method: "POST", body: body });

  completeSaveButton.disabled = false;
  completeSaveButton.textContent = "Mark completed";

  if (!result.success) {
    completeMessage.textContent = result.error;
    completeMessage.className = "message error";
    return;
  }

  closeCompleteForm();
  showPageMessage("Maintenance completed. The equipment is available again.", "success");
  loadJobs();
});

completeCancelButton.addEventListener("click", closeCompleteForm);

async function deleteJob(maintenanceId) {
  if (!confirm("Delete this scheduled job?")) return;

  const result = await api("/api/maintenance/" + maintenanceId, { method: "DELETE" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Maintenance job deleted.", "success");
  loadJobs();
}


// ---------- start ----------

async function startPage() {
  const user = await currentUserPromise;
  if (!user) return;

  isAdmin = (user.role === "Admin");
  const isStaff = (user.role === "Admin" || user.role === "Lab Staff");

  // Researchers are not allowed here (the backend says no too), so be polite and stop
  if (!isStaff) {
    addButton.style.display = "none";
    statusFilter.style.display = "none";
    showPageMessage("Only Admin and Lab Staff can use the Maintenance page.", "error");
    return;
  }

  addButton.addEventListener("click", openJobForm);
  loadEquipmentChoices();
  loadJobs();
}

startPage();