// chemicals.js - shows the chemicals table, warns about low stock and expiry,
// and handles Add / Edit / Delete

const chemicalsBody = document.getElementById("chemicals-body");
const pageMessage = document.getElementById("page-message");
const addButton = document.getElementById("add-chemical-button");
const actionsHead = document.getElementById("actions-head");
const filterBox = document.getElementById("filter-box");

const modal = document.getElementById("chemical-modal");
const modalTitle = document.getElementById("modal-title");
const modalMessage = document.getElementById("modal-message");
const chemicalForm = document.getElementById("chemical-form");
const saveButton = document.getElementById("save-button");
const cancelButton = document.getElementById("cancel-button");

const nameBox = document.getElementById("chemical-name");
const casBox = document.getElementById("cas-number");
const formulaBox = document.getElementById("formula");
const hazardBox = document.getElementById("hazard-class");
const quantityBox = document.getElementById("quantity");
const unitBox = document.getElementById("unit");
const reorderBox = document.getElementById("reorder-level");
const expiryBox = document.getElementById("expiry-date");
const locationBox = document.getElementById("storage-location");
const labBox = document.getElementById("lab-id");
const supplierBox = document.getElementById("supplier-id");

const EXPIRY_WARNING_DAYS = 30;   // warn when a bottle expires within this many days

let canEdit = false;         // Admin and Lab Staff can add and edit
let canDelete = false;       // only Admin can delete
let allChemicals = [];       // the chemicals we last loaded
let editingId = null;        // null = adding new, a number = editing that chemical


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

// Turns "Sun, 30 May 2027 00:00:00 GMT" into "2027-05-30"
function prettyDate(value) {
  if (value === null || value === undefined) return "-";
  const date = new Date(value);
  if (isNaN(date)) return "-";
  return date.toISOString().slice(0, 10);
}

// If something is empty (null), show a dash instead of the word "null"
function orDash(value) {
  return (value === null || value === undefined || value === "") ? "-" : value;
}

// For optional text boxes: empty box means "nothing" (null)
function textOrNull(box) {
  const text = box.value.trim();
  return text === "" ? null : text;
}


// ---------- the warnings ----------

// Is this bottle running low?
function isLow(item) {
  return Number(item.quantity) <= Number(item.reorder_level);
}

// How many days until this bottle expires? (negative = already expired)
function daysUntilExpiry(item) {
  if (item.expiry_date === null || item.expiry_date === undefined) return null;
  const expiry = new Date(item.expiry_date);
  if (isNaN(expiry)) return null;

  const now = new Date();
  const todayUtc = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const expiryUtc = Date.UTC(expiry.getUTCFullYear(), expiry.getUTCMonth(), expiry.getUTCDate());
  return Math.round((expiryUtc - todayUtc) / 86400000);
}

// Returns a short sentence like "Expired" or "Expires in 20 days", or null if fine
function expiryText(item) {
  const days = daysUntilExpiry(item);
  if (days === null) return null;
  if (days < 0) return "Expired";
  if (days === 0) return "Expires today";
  if (days <= EXPIRY_WARNING_DAYS) return "Expires in " + days + (days === 1 ? " day" : " days");
  return null;
}

function makeBadge(text, extraClass) {
  const badge = document.createElement("span");
  badge.className = "badge " + extraClass;
  badge.textContent = text;
  return badge;
}

// Which bottles should the current "Show:" choice display?
function visibleChemicals() {
  const choice = filterBox.value;
  return allChemicals.filter(function (item) {
    if (choice === "low") return isLow(item);
    if (choice === "expiry") return expiryText(item) !== null;
    return true;
  });
}


// ---------- showing the table ----------

function drawTable() {
  chemicalsBody.innerHTML = "";

  const list = visibleChemicals();

  if (list.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell(allChemicals.length === 0 ? "No chemicals yet." : "Nothing matches this filter.");
    cell.colSpan = canEdit ? 10 : 9;
    row.appendChild(cell);
    chemicalsBody.appendChild(row);
    return;
  }

  for (const item of list) {
    const row = document.createElement("tr");

    const low = isLow(item);
    const expiry = expiryText(item);
    if (low || expiry !== null) row.className = "row-warning";

    row.appendChild(makeCell(item.chemical_id));
    row.appendChild(makeCell(item.chemical_name));
    row.appendChild(makeCell(item.cas_number));
    row.appendChild(makeCell(orDash(item.hazard_class)));
    row.appendChild(makeCell(Number(item.quantity) + " " + item.unit));
    row.appendChild(makeCell(Number(item.reorder_level) + " " + item.unit));
    row.appendChild(makeCell(prettyDate(item.expiry_date)));
    row.appendChild(makeCell(orDash(item.lab_name)));

    const alertCell = document.createElement("td");
    if (low) alertCell.appendChild(makeBadge("Low stock", "badge-low"));
    if (expiry !== null) alertCell.appendChild(makeBadge(expiry, "badge-expiry"));
    if (!low && expiry === null) alertCell.textContent = "-";
    row.appendChild(alertCell);

    if (canEdit) {
      const actionCell = document.createElement("td");
      actionCell.className = "action-cell";
      actionCell.appendChild(makeButton("Edit", "btn-secondary", function () { openEditForm(item.chemical_id); }));
      if (canDelete) {
        actionCell.appendChild(makeButton("Delete", "btn-danger", function () { deleteChemical(item.chemical_id); }));
      }
      row.appendChild(actionCell);
    }

    chemicalsBody.appendChild(row);
  }
}

async function loadChemicals() {
  const result = await api("/api/chemicals/");

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  allChemicals = result.data;
  drawTable();
}

filterBox.addEventListener("change", drawTable);


// ---------- filling the Lab dropdown ----------

async function loadLabChoices() {
  const result = await api("/api/labs/");

  if (!result.success) {
    showPageMessage("Could not load the lab list: " + result.error, "error");
    return;
  }

  labBox.innerHTML = "";
  for (const lab of result.data) {
    const option = document.createElement("option");
    option.value = lab.lab_id;
    option.textContent = lab.lab_name;
    labBox.appendChild(option);
  }
}


// ---------- NEW: filling the Supplier dropdown ----------

async function loadSupplierChoices() {
  const result = await api("/api/suppliers/");

  if (!result.success) {
    showPageMessage("Could not load the supplier list: " + result.error, "error");
    return;
  }

  supplierBox.innerHTML = "";

  // The first choice means "no supplier" (the form sends nothing for it)
  const none = document.createElement("option");
  none.value = "";
  none.textContent = "No supplier";
  supplierBox.appendChild(none);

  for (const supplier of result.data) {
    const option = document.createElement("option");
    option.value = supplier.supplier_id;
    option.textContent = supplier.supplier_name;
    supplierBox.appendChild(option);
  }
}


// ---------- the pop-up form ----------

function openModal() {
  modalMessage.className = "message";
  modal.classList.add("open");
}

function closeModal() {
  modal.classList.remove("open");
}

function openAddForm() {
  editingId = null;
  modalTitle.textContent = "Add chemical";
  chemicalForm.reset();
  openModal();
}

function openEditForm(chemicalId) {
  const item = allChemicals.find(function (c) { return c.chemical_id === chemicalId; });
  if (!item) return;

  editingId = chemicalId;
  modalTitle.textContent = "Edit chemical";
  nameBox.value = item.chemical_name;
  casBox.value = item.cas_number;
  formulaBox.value = item.formula === null ? "" : item.formula;
  hazardBox.value = item.hazard_class;
  quantityBox.value = Number(item.quantity);
  unitBox.value = item.unit;
  reorderBox.value = Number(item.reorder_level);
  expiryBox.value = item.expiry_date === null ? "" : prettyDate(item.expiry_date);
  locationBox.value = item.storage_location === null ? "" : item.storage_location;
  labBox.value = item.lab_id;
  supplierBox.value = item.supplier_id === null ? "" : item.supplier_id;
  openModal();
}

chemicalForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  modalMessage.className = "message";

  const body = {
    chemical_name: nameBox.value.trim(),
    cas_number: casBox.value.trim(),
    formula: textOrNull(formulaBox),
    hazard_class: hazardBox.value,
    quantity: Number(quantityBox.value),
    unit: unitBox.value,
    reorder_level: reorderBox.value === "" ? null : Number(reorderBox.value),
    expiry_date: expiryBox.value === "" ? null : expiryBox.value,
    storage_location: textOrNull(locationBox),
    lab_id: Number(labBox.value),
    supplier_id: supplierBox.value === "" ? null : Number(supplierBox.value)
  };

  saveButton.disabled = true;
  saveButton.textContent = "Saving...";

  let result;
  if (editingId === null) {
    result = await api("/api/chemicals/", { method: "POST", body: body });
  } else {
    result = await api("/api/chemicals/" + editingId, { method: "PUT", body: body });
  }

  saveButton.disabled = false;
  saveButton.textContent = "Save";

  if (!result.success) {
    modalMessage.textContent = result.error;
    modalMessage.className = "message error";
    return;
  }

  closeModal();
  showPageMessage(editingId === null ? "Chemical added." : "Chemical updated.", "success");
  loadChemicals();
});

cancelButton.addEventListener("click", closeModal);


// ---------- deleting ----------

async function deleteChemical(chemicalId) {
  const item = allChemicals.find(function (c) { return c.chemical_id === chemicalId; });
  const name = item ? item.chemical_name : "this chemical";

  if (!confirm("Delete " + name + "? This cannot be undone.")) return;

  const result = await api("/api/chemicals/" + chemicalId, { method: "DELETE" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Chemical deleted.", "success");
  loadChemicals();
}


// ---------- start ----------

async function startPage() {
  const user = await currentUserPromise;
  if (!user) return;

  canEdit = (user.role === "Admin" || user.role === "Lab Staff");
  canDelete = (user.role === "Admin");

  if (canEdit) {
    addButton.hidden = false;
    actionsHead.hidden = false;
    addButton.addEventListener("click", openAddForm);
    loadLabChoices();
    loadSupplierChoices();   // NEW
  }

  loadChemicals();
}

startPage();