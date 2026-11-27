// consumables.js - shows the consumables table, warns about low stock,
// handles Add / Edit / Restock / Delete, and the request slips
// (Request, My requests, and Approve / Reject for staff)

const itemsBody = document.getElementById("items-body");
const pageMessage = document.getElementById("page-message");
const addButton = document.getElementById("add-item-button");
const filterBox = document.getElementById("filter-box");

const myRequestsBody = document.getElementById("my-requests-body");
const reviewSection = document.getElementById("review-section");
const reviewBody = document.getElementById("review-body");
const reviewFilter = document.getElementById("review-filter");

const modal = document.getElementById("item-modal");
const modalTitle = document.getElementById("modal-title");
const modalMessage = document.getElementById("modal-message");
const itemForm = document.getElementById("item-form");
const saveButton = document.getElementById("save-button");
const cancelButton = document.getElementById("cancel-button");

const nameBox = document.getElementById("item-name");
const labBox = document.getElementById("lab-id");
const unitBox = document.getElementById("unit");
const stockField = document.getElementById("stock-field");
const stockBox = document.getElementById("stock-qty");
const reorderBox = document.getElementById("reorder-level");
const supplierBox = document.getElementById("supplier-id");

let canEdit = false;        // Admin and Lab Staff can add, edit, restock and review
let canDelete = false;      // only Admin can delete
let allItems = [];          // the items we last loaded
let myRequests = [];        // my own request slips
let reviewRequests = [];    // slips staff can review
let editingId = null;       // null = adding new, a number = editing that item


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

function makeBadge(text, extraClass) {
  const badge = document.createElement("span");
  badge.className = "badge " + extraClass;
  badge.textContent = text;
  return badge;
}

// If something is empty (null), show a dash instead of the word "null"
function orDash(value) {
  return (value === null || value === undefined || value === "") ? "-" : value;
}

// Turns "Fri, 15 Mar 2024 00:00:00 GMT" into "2024-03-15"
function prettyDate(value) {
  if (value === null || value === undefined) return "-";
  const date = new Date(value);
  if (isNaN(date)) return "-";
  return date.toISOString().slice(0, 10);
}

function findItem(itemId) {
  return allItems.find(function (i) { return i.consumable_id === itemId; });
}

// A small coloured label for a slip's status
function statusBadge(status) {
  if (status === "Approved") return makeBadge("Approved", "badge-ok");
  if (status === "Rejected") return makeBadge("Rejected", "badge-expiry");
  return makeBadge(status, "badge-low");     // Pending
}


// ---------- the low stock warning ----------

// The backend sends low_stock as 1 (running low) or 0 (fine)
function isLow(item) {
  return Number(item.low_stock) === 1;
}

function visibleItems() {
  if (filterBox.value === "low") {
    return allItems.filter(isLow);
  }
  return allItems;
}


// ---------- showing the items table ----------

function drawTable() {
  itemsBody.innerHTML = "";

  const list = visibleItems();

  if (list.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell(allItems.length === 0 ? "No items yet." : "Nothing matches this filter.");
    cell.colSpan = 7;
    row.appendChild(cell);
    itemsBody.appendChild(row);
    return;
  }

  for (const item of list) {
    const row = document.createElement("tr");

    const low = isLow(item);
    if (low) row.className = "row-warning";

    row.appendChild(makeCell(item.consumable_id));
    row.appendChild(makeCell(item.item_name));
    row.appendChild(makeCell(item.lab_name));
    row.appendChild(makeCell(item.stock_qty + " " + item.unit));
    row.appendChild(makeCell(item.reorder_level + " " + item.unit));

    const alertCell = document.createElement("td");
    if (low) {
      alertCell.appendChild(makeBadge("Low stock", "badge-low"));
    } else {
      alertCell.textContent = "-";
    }
    row.appendChild(alertCell);

    // Everyone can send a request slip
    const actionCell = document.createElement("td");
    actionCell.className = "action-cell";
    actionCell.appendChild(makeButton("Request", "btn-secondary", function () { requestItem(item.consumable_id); }));

    if (canEdit) {
      actionCell.appendChild(makeButton("Restock", "btn-secondary", function () { restockItem(item.consumable_id); }));
      actionCell.appendChild(makeButton("Edit", "btn-secondary", function () { openEditForm(item.consumable_id); }));
      if (canDelete) {
        actionCell.appendChild(makeButton("Delete", "btn-danger", function () { deleteItem(item.consumable_id); }));
      }
    }
    row.appendChild(actionCell);

    itemsBody.appendChild(row);
  }
}

async function loadItems() {
  const result = await api("/api/consumables/");

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  allItems = result.data;
  drawTable();
}

filterBox.addEventListener("change", drawTable);


// ---------- showing MY requests ----------

function drawMyRequests() {
  myRequestsBody.innerHTML = "";

  if (myRequests.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell("You have not sent any requests yet.");
    cell.colSpan = 7;
    row.appendChild(cell);
    myRequestsBody.appendChild(row);
    return;
  }

  for (const req of myRequests) {
    const row = document.createElement("tr");

    row.appendChild(makeCell(req.request_id));
    row.appendChild(makeCell(req.item_name));
    row.appendChild(makeCell(req.quantity + " " + req.unit));

    const statusCell = document.createElement("td");
    statusCell.appendChild(statusBadge(req.status));
    row.appendChild(statusCell);

    row.appendChild(makeCell(prettyDate(req.request_date)));
    row.appendChild(makeCell(orDash(req.reviewed_by_name)));
    row.appendChild(makeCell(orDash(req.remarks)));

    myRequestsBody.appendChild(row);
  }
}

async function loadMyRequests() {
  const result = await api("/api/consumables/requests/mine");

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  myRequests = result.data;
  drawMyRequests();
}


// ---------- showing the requests to review (staff only) ----------

function drawReviewTable() {
  reviewBody.innerHTML = "";

  if (reviewRequests.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell("No requests match this filter.");
    cell.colSpan = 8;
    row.appendChild(cell);
    reviewBody.appendChild(row);
    return;
  }

  for (const req of reviewRequests) {
    const row = document.createElement("tr");

    row.appendChild(makeCell(req.request_id));
    row.appendChild(makeCell(req.item_name));
    row.appendChild(makeCell(req.requested_by_name));
    row.appendChild(makeCell(req.quantity + " " + req.unit));

    const statusCell = document.createElement("td");
    statusCell.appendChild(statusBadge(req.status));
    row.appendChild(statusCell);

    row.appendChild(makeCell(prettyDate(req.request_date)));
    row.appendChild(makeCell(orDash(req.remarks)));

    const actionCell = document.createElement("td");
    actionCell.className = "action-cell";
    if (req.status === "Pending") {
      actionCell.appendChild(makeButton("Approve", "btn-secondary", function () { reviewRequest(req.request_id, "approve"); }));
      actionCell.appendChild(makeButton("Reject", "btn-danger", function () { reviewRequest(req.request_id, "reject"); }));
    } else {
      actionCell.textContent = "-";
    }
    row.appendChild(actionCell);

    reviewBody.appendChild(row);
  }
}

async function loadReviewRequests() {
  let url = "/api/consumables/requests";
  if (reviewFilter.value !== "all") {
    url += "?status=" + reviewFilter.value;
  }

  const result = await api(url);

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  reviewRequests = result.data;
  drawReviewTable();
}

reviewFilter.addEventListener("change", loadReviewRequests);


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


// ---------- filling the Supplier dropdown ----------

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
  modalTitle.textContent = "Add item";
  itemForm.reset();
  stockField.hidden = false;       // starting stock only makes sense when adding
  openModal();
}

function openEditForm(itemId) {
  const item = findItem(itemId);
  if (!item) return;

  editingId = itemId;
  modalTitle.textContent = "Edit item";
  nameBox.value = item.item_name;
  labBox.value = item.lab_id;
  unitBox.value = item.unit;
  reorderBox.value = item.reorder_level;
  supplierBox.value = item.supplier_id === null ? "" : item.supplier_id;
  stockField.hidden = true;        // stock changes only with Restock
  openModal();
}

itemForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  modalMessage.className = "message";

  const body = {
    item_name: nameBox.value.trim(),
    lab_id: Number(labBox.value),
    unit: unitBox.value.trim() === "" ? null : unitBox.value.trim(),
    reorder_level: reorderBox.value === "" ? null : Number(reorderBox.value),
    supplier_id: supplierBox.value === "" ? null : Number(supplierBox.value)
  };

  // Starting stock is only sent when adding a new item
  if (editingId === null) {
    body.stock_qty = stockBox.value === "" ? null : Number(stockBox.value);
  }

  saveButton.disabled = true;
  saveButton.textContent = "Saving...";

  let result;
  if (editingId === null) {
    result = await api("/api/consumables/", { method: "POST", body: body });
  } else {
    result = await api("/api/consumables/" + editingId, { method: "PUT", body: body });
  }

  saveButton.disabled = false;
  saveButton.textContent = "Save";

  if (!result.success) {
    modalMessage.textContent = result.error;
    modalMessage.className = "message error";
    return;
  }

  closeModal();
  showPageMessage(editingId === null ? "Item added." : "Item updated.", "success");
  loadItems();
});

cancelButton.addEventListener("click", closeModal);


// ---------- restocking ----------

async function restockItem(itemId) {
  const item = findItem(itemId);
  if (!item) return;

  const answer = prompt("How many " + item.unit + " of " + item.item_name + " are you adding?");
  if (answer === null) return;                 // pressed Cancel

  const quantity = Number(answer);
  if (answer.trim() === "" || isNaN(quantity)) {
    showPageMessage("Please type a whole number, like 20.", "error");
    return;
  }

  const result = await api("/api/consumables/" + itemId + "/restock", {
    method: "POST",
    body: { quantity: quantity }
  });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage(
    "Stock added. " + item.item_name + " now has " + result.data.stock_qty + " " + result.data.unit + ".",
    "success"
  );
  loadItems();
}


// ---------- sending a request slip ----------

async function requestItem(itemId) {
  const item = findItem(itemId);
  if (!item) return;

  const answer = prompt("How many " + item.unit + " of " + item.item_name + " do you need?");
  if (answer === null) return;                 // pressed Cancel

  const quantity = Number(answer);
  if (answer.trim() === "" || isNaN(quantity)) {
    showPageMessage("Please type a whole number, like 5.", "error");
    return;
  }

  const result = await api("/api/consumables/requests", {
    method: "POST",
    body: { consumable_id: itemId, quantity: quantity }
  });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Request sent for approval.", "success");
  loadMyRequests();
  if (canEdit) loadReviewRequests();
}


// ---------- approving or rejecting a slip (staff) ----------

async function reviewRequest(requestId, decision) {
  const word = decision === "approve" ? "Approve" : "Reject";

  const answer = prompt(word + " request " + requestId + ". Add a remark (optional), then press OK:");
  if (answer === null) return;                 // pressed Cancel

  const remarks = answer.trim() === "" ? null : answer.trim();

  const result = await api("/api/consumables/requests/" + requestId + "/" + decision, {
    method: "POST",
    body: { remarks: remarks }
  });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  let text = result.data.message + ".";
  if (result.data.remaining !== undefined) {
    text += " " + result.data.remaining + " " + result.data.unit + " left in stock.";
  }
  if (result.data.warning) {
    text += " " + result.data.warning;
  }
  showPageMessage(text, "success");

  loadItems();                 // stock may have changed
  loadReviewRequests();
  loadMyRequests();
}


// ---------- deleting ----------

async function deleteItem(itemId) {
  const item = findItem(itemId);
  const name = item ? item.item_name : "this item";

  if (!confirm("Delete " + name + "? This cannot be undone.")) return;

  const result = await api("/api/consumables/" + itemId, { method: "DELETE" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Item deleted.", "success");
  loadItems();
}


// ---------- start ----------

async function startPage() {
  const user = await currentUserPromise;
  if (!user) return;

  canEdit = (user.role === "Admin" || user.role === "Lab Staff");
  canDelete = (user.role === "Admin");

  if (canEdit) {
    addButton.hidden = false;
    reviewSection.hidden = false;
    addButton.addEventListener("click", openAddForm);
    loadLabChoices();
    loadSupplierChoices();
    loadReviewRequests();
  }

  loadItems();
  loadMyRequests();
}

startPage();