// labs.js - shows the labs table and handles Add / Edit / Delete

const labsBody = document.getElementById("labs-body");
const pageMessage = document.getElementById("page-message");
const addButton = document.getElementById("add-lab-button");
const actionsHead = document.getElementById("actions-head");

const modal = document.getElementById("lab-modal");
const modalTitle = document.getElementById("modal-title");
const modalMessage = document.getElementById("modal-message");
const labForm = document.getElementById("lab-form");
const saveButton = document.getElementById("save-button");
const cancelButton = document.getElementById("cancel-button");

const nameBox = document.getElementById("lab-name");
const roomBox = document.getElementById("room-no");
const buildingBox = document.getElementById("building");
const capacityBox = document.getElementById("capacity");
const inchargeBox = document.getElementById("incharge-id");

let isAdmin = false;     // only Admin sees the buttons
let allLabs = [];        // the labs we last loaded
let editingId = null;    // null = adding a new lab, a number = editing that lab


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


// ---------- showing the table ----------

function drawTable() {
  labsBody.innerHTML = "";

  if (allLabs.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell("No labs yet.");
    cell.colSpan = 7;
    row.appendChild(cell);
    labsBody.appendChild(row);
    return;
  }

  for (const lab of allLabs) {
    const row = document.createElement("tr");

    row.appendChild(makeCell(lab.lab_id));
    row.appendChild(makeCell(lab.lab_name));
    row.appendChild(makeCell(lab.room_no));
    row.appendChild(makeCell(lab.building));
    row.appendChild(makeCell(lab.capacity));
    row.appendChild(makeCell(lab.incharge_id === null ? "-" : lab.incharge_id));

    if (isAdmin) {
      const actionCell = document.createElement("td");
      actionCell.className = "action-cell";
      actionCell.appendChild(makeButton("Edit", "btn-secondary", function () { openEditForm(lab.lab_id); }));
      actionCell.appendChild(makeButton("Delete", "btn-danger", function () { deleteLab(lab.lab_id); }));
      row.appendChild(actionCell);
    }

    labsBody.appendChild(row);
  }
}

async function loadLabs() {
  const result = await api("/api/labs/");

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  allLabs = result.data;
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
  modalTitle.textContent = "Add lab";
  labForm.reset();
  openModal();
}

function openEditForm(labId) {
  const lab = allLabs.find(function (item) { return item.lab_id === labId; });
  if (!lab) return;

  editingId = labId;
  modalTitle.textContent = "Edit lab";
  nameBox.value = lab.lab_name;
  roomBox.value = lab.room_no;
  buildingBox.value = lab.building;
  capacityBox.value = lab.capacity;
  inchargeBox.value = lab.incharge_id === null ? "" : lab.incharge_id;
  openModal();
}

labForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  modalMessage.className = "message";

  const body = {
    lab_name: nameBox.value.trim(),
    room_no: roomBox.value.trim(),
    building: buildingBox.value.trim(),
    capacity: Number(capacityBox.value),
    incharge_id: inchargeBox.value === "" ? null : Number(inchargeBox.value)
  };

  saveButton.disabled = true;
  saveButton.textContent = "Saving...";

  let result;
  if (editingId === null) {
    result = await api("/api/labs/", { method: "POST", body: body });
  } else {
    result = await api("/api/labs/" + editingId, { method: "PUT", body: body });
  }

  saveButton.disabled = false;
  saveButton.textContent = "Save";

  if (!result.success) {
    modalMessage.textContent = result.error;
    modalMessage.className = "message error";
    return;
  }

  closeModal();
  showPageMessage(editingId === null ? "Lab added." : "Lab updated.", "success");
  loadLabs();
});

cancelButton.addEventListener("click", closeModal);


// ---------- deleting ----------

async function deleteLab(labId) {
  const lab = allLabs.find(function (item) { return item.lab_id === labId; });
  const name = lab ? lab.lab_name : "this lab";

  if (!confirm("Delete " + name + "? This cannot be undone.")) return;

  const result = await api("/api/labs/" + labId, { method: "DELETE" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Lab deleted.", "success");
  loadLabs();
}


// ---------- start ----------

async function startPage() {
  const user = await currentUserPromise;
  if (!user) return;

  isAdmin = (user.role === "Admin");

  if (isAdmin) {
    addButton.hidden = false;
    actionsHead.hidden = false;
    addButton.addEventListener("click", openAddForm);
  }

  loadLabs();
}

startPage();