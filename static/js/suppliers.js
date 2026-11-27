// suppliers.js - shows the suppliers table and handles Add / Edit / Delete

const suppliersBody = document.getElementById("suppliers-body");
const pageMessage = document.getElementById("page-message");
const addButton = document.getElementById("add-supplier-button");
const actionsHead = document.getElementById("actions-head");

const modal = document.getElementById("supplier-modal");
const modalTitle = document.getElementById("modal-title");
const modalMessage = document.getElementById("modal-message");
const supplierForm = document.getElementById("supplier-form");
const saveButton = document.getElementById("save-button");
const cancelButton = document.getElementById("cancel-button");

const nameBox = document.getElementById("supplier-name");
const contactBox = document.getElementById("contact-person");
const emailBox = document.getElementById("email");
const phoneBox = document.getElementById("phone");
const addressBox = document.getElementById("address");

let canEdit = false;         // Admin and Lab Staff can add and edit
let canDelete = false;       // only Admin can delete
let allSuppliers = [];       // the suppliers we last loaded
let editingId = null;        // null = adding new, a number = editing that supplier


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

// For optional text boxes: empty box means "nothing" (null)
function textOrNull(box) {
  const text = box.value.trim();
  return text === "" ? null : text;
}


// ---------- showing the table ----------

function drawTable() {
  suppliersBody.innerHTML = "";

  if (allSuppliers.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell("No suppliers yet.");
    cell.colSpan = canEdit ? 7 : 6;
    row.appendChild(cell);
    suppliersBody.appendChild(row);
    return;
  }

  for (const supplier of allSuppliers) {
    const row = document.createElement("tr");

    row.appendChild(makeCell(supplier.supplier_id));
    row.appendChild(makeCell(supplier.supplier_name));
    row.appendChild(makeCell(orDash(supplier.contact_person)));
    row.appendChild(makeCell(orDash(supplier.email)));
    row.appendChild(makeCell(orDash(supplier.phone)));
    row.appendChild(makeCell(orDash(supplier.address)));

    if (canEdit) {
      const actionCell = document.createElement("td");
      actionCell.className = "action-cell";
      actionCell.appendChild(makeButton("Edit", "btn-secondary", function () { openEditForm(supplier.supplier_id); }));
      if (canDelete) {
        actionCell.appendChild(makeButton("Delete", "btn-danger", function () { deleteSupplier(supplier.supplier_id); }));
      }
      row.appendChild(actionCell);
    }

    suppliersBody.appendChild(row);
  }
}

async function loadSuppliers() {
  const result = await api("/api/suppliers/");

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  allSuppliers = result.data;
  drawTable();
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
  modalTitle.textContent = "Add supplier";
  supplierForm.reset();
  openModal();
}

function openEditForm(supplierId) {
  const supplier = allSuppliers.find(function (s) { return s.supplier_id === supplierId; });
  if (!supplier) return;

  editingId = supplierId;
  modalTitle.textContent = "Edit supplier";
  nameBox.value = supplier.supplier_name;
  contactBox.value = supplier.contact_person === null ? "" : supplier.contact_person;
  emailBox.value = supplier.email === null ? "" : supplier.email;
  phoneBox.value = supplier.phone === null ? "" : supplier.phone;
  addressBox.value = supplier.address === null ? "" : supplier.address;
  openModal();
}

supplierForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  modalMessage.className = "message";

  const body = {
    supplier_name: nameBox.value.trim(),
    contact_person: textOrNull(contactBox),
    email: textOrNull(emailBox),
    phone: textOrNull(phoneBox),
    address: textOrNull(addressBox)
  };

  saveButton.disabled = true;
  saveButton.textContent = "Saving...";

  let result;
  if (editingId === null) {
    result = await api("/api/suppliers/", { method: "POST", body: body });
  } else {
    result = await api("/api/suppliers/" + editingId, { method: "PUT", body: body });
  }

  saveButton.disabled = false;
  saveButton.textContent = "Save";

  if (!result.success) {
    modalMessage.textContent = result.error;
    modalMessage.className = "message error";
    return;
  }

  closeModal();
  showPageMessage(editingId === null ? "Supplier added." : "Supplier updated.", "success");
  loadSuppliers();
});

cancelButton.addEventListener("click", closeModal);


// ---------- deleting ----------

async function deleteSupplier(supplierId) {
  const supplier = allSuppliers.find(function (s) { return s.supplier_id === supplierId; });
  const name = supplier ? supplier.supplier_name : "this supplier";

  const warning =
    "Delete " + name + "?\n\n" +
    "Any equipment or chemicals bought from this supplier will lose their supplier.\n" +
    "This cannot be undone.";

  if (!confirm(warning)) return;

  const result = await api("/api/suppliers/" + supplierId, { method: "DELETE" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Supplier deleted.", "success");
  loadSuppliers();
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
  }

  loadSuppliers();
}

startPage();