// equipment.js - shows the equipment table and handles Add / Edit / Delete

const equipmentBody = document.getElementById("equipment-body");
const pageMessage = document.getElementById("page-message");
const addButton = document.getElementById("add-equipment-button");
const actionsHead = document.getElementById("actions-head");

const modal = document.getElementById("equipment-modal");
const modalTitle = document.getElementById("modal-title");
const modalMessage = document.getElementById("modal-message");
const equipmentForm = document.getElementById("equipment-form");
const saveButton = document.getElementById("save-button");
const cancelButton = document.getElementById("cancel-button");

const nameBox = document.getElementById("equipment-name");
const categoryBox = document.getElementById("category");
const modelBox = document.getElementById("model");
const serialBox = document.getElementById("serial-no");
const labBox = document.getElementById("lab-id");
const statusBox = document.getElementById("status");
const costBox = document.getElementById("purchase-cost");
const dateBox = document.getElementById("purchase-date");
const supplierBox = document.getElementById("supplier-id");

let canEdit = false;        // Admin and Lab Staff can add and edit
let canDelete = false;      // only Admin can delete
let allEquipment = [];      // the equipment we last loaded
let editingId = null;       // null = adding new, a number = editing that equipment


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

// Turns "Fri, 15 Mar 2024 00:00:00 GMT" into "2024-03-15"
function prettyDate(value) {
  if (value === null || value === undefined) return "-";
  const date = new Date(value);
  if (isNaN(date)) return "-";
  return date.toISOString().slice(0, 10);
}

// Turns "85000.00" into "₹ 85,000"
function prettyMoney(value) {
  if (value === null || value === undefined) return "-";
  return "₹ " + Number(value).toLocaleString("en-IN");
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


// ---------- showing the table ----------

function drawTable() {
  equipmentBody.innerHTML = "";

  if (allEquipment.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell("No equipment yet.");
    cell.colSpan = canEdit ? 10 : 9;
    row.appendChild(cell);
    equipmentBody.appendChild(row);
    return;
  }

  for (const item of allEquipment) {
    const row = document.createElement("tr");

    row.appendChild(makeCell(item.equipment_id));
    row.appendChild(makeCell(item.equipment_name));
    row.appendChild(makeCell(orDash(item.category)));
    row.appendChild(makeCell(orDash(item.model)));
    row.appendChild(makeCell(item.serial_no));
    row.appendChild(makeCell(orDash(item.lab_name)));
    row.appendChild(makeCell(item.status));
    row.appendChild(makeCell(prettyMoney(item.purchase_cost)));
    row.appendChild(makeCell(prettyDate(item.purchase_date)));

    if (canEdit) {
      const actionCell = document.createElement("td");
      actionCell.className = "action-cell";
      actionCell.appendChild(makeButton("Edit", "btn-secondary", function () { openEditForm(item.equipment_id); }));
      if (canDelete) {
        actionCell.appendChild(makeButton("Delete", "btn-danger", function () { deleteEquipment(item.equipment_id); }));
      }
      row.appendChild(actionCell);
    }

    equipmentBody.appendChild(row);
  }
}

async function loadEquipment() {
  const result = await api("/api/equipment/");

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  allEquipment = result.data;
  drawTable();
}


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
  modalTitle.textContent = "Add equipment";
  equipmentForm.reset();
  openModal();
}

function openEditForm(equipmentId) {
  const item = allEquipment.find(function (e) { return e.equipment_id === equipmentId; });
  if (!item) return;

  editingId = equipmentId;
  modalTitle.textContent = "Edit equipment";
  nameBox.value = item.equipment_name;
  categoryBox.value = item.category === null ? "" : item.category;
  modelBox.value = item.model === null ? "" : item.model;
  serialBox.value = item.serial_no;
  labBox.value = item.lab_id;
  statusBox.value = item.status;
  costBox.value = item.purchase_cost === null ? "" : Number(item.purchase_cost);
  dateBox.value = item.purchase_date === null ? "" : prettyDate(item.purchase_date);
  supplierBox.value = item.supplier_id === null ? "" : item.supplier_id;
  openModal();
}

equipmentForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  modalMessage.className = "message";

  const body = {
    equipment_name: nameBox.value.trim(),
    category: textOrNull(categoryBox),
    model: textOrNull(modelBox),
    serial_no: serialBox.value.trim(),
    lab_id: Number(labBox.value),
    status: statusBox.value,
    purchase_cost: costBox.value === "" ? 0 : Number(costBox.value),
    purchase_date: dateBox.value === "" ? null : dateBox.value,
    supplier_id: supplierBox.value === "" ? null : Number(supplierBox.value)
  };

  saveButton.disabled = true;
  saveButton.textContent = "Saving...";

  let result;
  if (editingId === null) {
    result = await api("/api/equipment/", { method: "POST", body: body });
  } else {
    result = await api("/api/equipment/" + editingId, { method: "PUT", body: body });
  }

  saveButton.disabled = false;
  saveButton.textContent = "Save";

  if (!result.success) {
    modalMessage.textContent = result.error;
    modalMessage.className = "message error";
    return;
  }

  closeModal();
  showPageMessage(editingId === null ? "Equipment added." : "Equipment updated.", "success");
  loadEquipment();
});

cancelButton.addEventListener("click", closeModal);


// ---------- deleting ----------

async function deleteEquipment(equipmentId) {
  const item = allEquipment.find(function (e) { return e.equipment_id === equipmentId; });
  const name = item ? item.equipment_name : "this equipment";

  if (!confirm("Delete " + name + "? This cannot be undone.")) return;

  const result = await api("/api/equipment/" + equipmentId, { method: "DELETE" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Equipment deleted.", "success");
  loadEquipment();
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

  loadEquipment();
}

startPage();