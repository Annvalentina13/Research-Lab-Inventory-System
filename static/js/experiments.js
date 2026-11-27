// experiments.js - STEP 4: table + Add form + View details + Delete
// Admin and Lab Staff see every diary page, a Researcher sees only their own.
// Everyone can write a new diary page (it is saved in their own name).
// Delete: the owner or an Admin (the backend checks this too).

const experimentsBody = document.getElementById("experiments-body");
const pageMessage = document.getElementById("page-message");
const pageHint = document.getElementById("page-hint");
const addButton = document.getElementById("add-experiment-button");

const modal = document.getElementById("experiment-modal");
const modalMessage = document.getElementById("modal-message");
const experimentForm = document.getElementById("experiment-form");
const saveButton = document.getElementById("save-button");
const cancelButton = document.getElementById("cancel-button");

const titleBox = document.getElementById("exp-title");
const labBox = document.getElementById("exp-lab");
const dateBox = document.getElementById("exp-date");
const objectiveBox = document.getElementById("exp-objective");
const procedureBox = document.getElementById("exp-procedure");
const observationsBox = document.getElementById("exp-observations");
const resultBox = document.getElementById("exp-result");

const chemicalRows = document.getElementById("chemical-rows");
const equipmentRows = document.getElementById("equipment-rows");
const addChemicalButton = document.getElementById("add-chemical-row");
const addEquipmentButton = document.getElementById("add-equipment-row");

const viewModal = document.getElementById("view-modal");
const viewTitle = document.getElementById("view-title");
const viewBody = document.getElementById("view-body");
const viewClose = document.getElementById("view-close");

let currentUser = null;       // who is logged in
let canSeeAll = false;        // Admin and Lab Staff see everyone's experiments
let allExperiments = [];      // the diary pages we last loaded
let chemicalChoices = [];     // every chemical, for the dropdowns
let equipmentChoices = [];    // every machine, for the dropdowns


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

// Turns "Wed, 30 Sep 2026 00:00:00 GMT" into "2026-09-30"
function prettyDate(value) {
  if (value === null || value === undefined) return "-";
  const date = new Date(value);
  if (isNaN(date)) return "-";
  return date.toISOString().slice(0, 10);
}

// Today's date as "YYYY-MM-DD" (using the computer's own clock and time zone)
function todayText() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return now.getFullYear() + "-" + month + "-" + day;
}

// An empty text box becomes null, otherwise the trimmed text
function textOrNull(box) {
  const text = box.value.trim();
  return text === "" ? null : text;
}

function findExperiment(logId) {
  return allExperiments.find(function (e) { return e.log_id === logId; });
}

// Can the logged-in person delete this diary page?
// Admin: any page. Everyone else: only their own.
function canDeleteExperiment(exp) {
  if (!currentUser) return false;
  if (currentUser.role === "Admin") return true;
  if (!canSeeAll) return true;                       // a Researcher's list holds only their own pages
  return currentUser.user_id === exp.user_id;        // Lab Staff: only their own pages
}


// ---------- showing the table ----------

function drawTable() {
  experimentsBody.innerHTML = "";

  if (allExperiments.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell("No experiments yet.");
    cell.colSpan = 8;
    row.appendChild(cell);
    experimentsBody.appendChild(row);
    return;
  }

  for (const exp of allExperiments) {
    const row = document.createElement("tr");

    row.appendChild(makeCell(exp.log_id));
    row.appendChild(makeCell(exp.title));
    row.appendChild(makeCell(orDash(exp.lab_name)));
    row.appendChild(makeCell(orDash(exp.scientist)));
    row.appendChild(makeCell(prettyDate(exp.experiment_date)));

    const chemCell = document.createElement("td");
    chemCell.appendChild(makeBadge(orDash(exp.chemical_count) + " used", "badge-count"));
    row.appendChild(chemCell);

    const equipCell = document.createElement("td");
    equipCell.appendChild(makeBadge(orDash(exp.equipment_count) + " used", "badge-count"));
    row.appendChild(equipCell);

    // Actions: everyone can View, only some can Delete
    const actionCell = document.createElement("td");
    actionCell.className = "action-cell";
    actionCell.appendChild(makeButton("View", "btn-secondary", function () { viewExperiment(exp.log_id); }));
    if (canDeleteExperiment(exp)) {
      actionCell.appendChild(makeButton("Delete", "btn-danger", function () { deleteExperiment(exp.log_id); }));
    }
    row.appendChild(actionCell);

    experimentsBody.appendChild(row);
  }
}

async function loadExperiments() {
  // Staff get the big list, a Researcher gets only their own
  const url = canSeeAll ? "/api/experiments/" : "/api/experiments/mine";
  const result = await api(url);

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  allExperiments = result.data;
  drawTable();
}


// ---------- filling the dropdown choices ----------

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

async function loadChemicalChoices() {
  const result = await api("/api/chemicals/");

  if (!result.success) {
    showPageMessage("Could not load the chemical list: " + result.error, "error");
    return;
  }

  chemicalChoices = result.data;
}

async function loadEquipmentChoices() {
  const result = await api("/api/equipment/");

  if (!result.success) {
    showPageMessage("Could not load the equipment list: " + result.error, "error");
    return;
  }

  equipmentChoices = result.data;
}


// ---------- the sticky checklists (rows you can add and remove) ----------

// One row on the chemicals list: [dropdown] [amount] [unit] [Remove]
function addChemicalRow() {
  const row = document.createElement("div");
  row.className = "checklist-row";

  const select = document.createElement("select");
  select.className = "chem-select";
  for (const chem of chemicalChoices) {
    const option = document.createElement("option");
    option.value = chem.chemical_id;
    option.textContent = chem.chemical_name;
    select.appendChild(option);
  }

  const amount = document.createElement("input");
  amount.type = "number";
  amount.className = "chem-amount";
  amount.min = "0";
  amount.step = "any";
  amount.placeholder = "Amount";

  // Shows the unit (like L or g) of whichever chemical is picked
  const unitLabel = document.createElement("span");
  unitLabel.className = "unit-label";
  function showUnit() {
    const chem = chemicalChoices.find(function (c) { return String(c.chemical_id) === select.value; });
    unitLabel.textContent = chem && chem.unit ? chem.unit : "";
  }
  select.addEventListener("change", showUnit);
  showUnit();

  const removeButton = makeButton("Remove", "btn-danger", function () { row.remove(); });

  row.appendChild(select);
  row.appendChild(amount);
  row.appendChild(unitLabel);
  row.appendChild(removeButton);
  chemicalRows.appendChild(row);
}

// One row on the equipment list: [dropdown] [hours] [Remove]
function addEquipmentRow() {
  const row = document.createElement("div");
  row.className = "checklist-row";

  const select = document.createElement("select");
  select.className = "equip-select";
  for (const machine of equipmentChoices) {
    const option = document.createElement("option");
    option.value = machine.equipment_id;
    option.textContent = machine.equipment_name;
    select.appendChild(option);
  }

  const hours = document.createElement("input");
  hours.type = "number";
  hours.className = "equip-hours";
  hours.min = "0";
  hours.step = "any";
  hours.placeholder = "Hours used";

  const removeButton = makeButton("Remove", "btn-danger", function () { row.remove(); });

  row.appendChild(select);
  row.appendChild(hours);
  row.appendChild(removeButton);
  equipmentRows.appendChild(row);
}

addChemicalButton.addEventListener("click", addChemicalRow);
addEquipmentButton.addEventListener("click", addEquipmentRow);

// Reads every chemical row. Returns { list, problem }.
function readChemicalRows() {
  const list = [];
  const seen = new Set();

  for (const row of chemicalRows.querySelectorAll(".checklist-row")) {
    const select = row.querySelector(".chem-select");
    const amount = row.querySelector(".chem-amount");
    const name = select.options[select.selectedIndex] ? select.options[select.selectedIndex].textContent : "a chemical";

    if (select.value === "") {
      return { list: null, problem: "Please pick a chemical in every chemical row (or remove the row)." };
    }
    if (amount.value === "" || Number(amount.value) <= 0) {
      return { list: null, problem: "Please type an amount above 0 for " + name + "." };
    }
    if (seen.has(select.value)) {
      return { list: null, problem: name + " is listed twice. Keep one row for it." };
    }
    seen.add(select.value);

    list.push({ chemical_id: Number(select.value), quantity_used: Number(amount.value) });
  }
  return { list: list, problem: null };
}

// Reads every equipment row. Returns { list, problem }.
function readEquipmentRows() {
  const list = [];
  const seen = new Set();

  for (const row of equipmentRows.querySelectorAll(".checklist-row")) {
    const select = row.querySelector(".equip-select");
    const hours = row.querySelector(".equip-hours");
    const name = select.options[select.selectedIndex] ? select.options[select.selectedIndex].textContent : "a machine";

    if (select.value === "") {
      return { list: null, problem: "Please pick a machine in every equipment row (or remove the row)." };
    }
    if (hours.value !== "" && Number(hours.value) < 0) {
      return { list: null, problem: "Hours for " + name + " cannot be below 0." };
    }
    if (seen.has(select.value)) {
      return { list: null, problem: name + " is listed twice. Keep one row for it." };
    }
    seen.add(select.value);

    list.push({
      equipment_id: Number(select.value),
      usage_hours: hours.value === "" ? null : Number(hours.value)
    });
  }
  return { list: list, problem: null };
}


// ---------- the Add pop-up form ----------

function openAddForm() {
  experimentForm.reset();
  chemicalRows.innerHTML = "";        // start with empty checklists
  equipmentRows.innerHTML = "";
  dateBox.max = todayText();          // no dates in the future
  dateBox.value = todayText();        // today is the usual choice
  modalMessage.className = "message";
  modal.classList.add("open");
}

function closeModal() {
  modal.classList.remove("open");
}

experimentForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  modalMessage.className = "message";

  const chem = readChemicalRows();
  if (chem.problem) {
    modalMessage.textContent = chem.problem;
    modalMessage.className = "message error";
    return;
  }

  const equip = readEquipmentRows();
  if (equip.problem) {
    modalMessage.textContent = equip.problem;
    modalMessage.className = "message error";
    return;
  }

  // The parcel: the main page plus both checklists
  const body = {
    title: titleBox.value.trim(),
    lab_id: Number(labBox.value),
    experiment_date: dateBox.value,
    objective: textOrNull(objectiveBox),
    procedure_notes: textOrNull(procedureBox),
    observations: textOrNull(observationsBox),
    result_summary: textOrNull(resultBox),
    chemicals: chem.list,
    equipment: equip.list
  };

  saveButton.disabled = true;
  saveButton.textContent = "Saving...";

  const result = await api("/api/experiments/", { method: "POST", body: body });

  saveButton.disabled = false;
  saveButton.textContent = "Save";

  if (!result.success) {
    modalMessage.textContent = result.error;
    modalMessage.className = "message error";
    return;
  }

  closeModal();
  showPageMessage(
    "Experiment logged with " + result.data.chemicals_saved + " chemical(s) and " +
    result.data.equipment_saved + " machine(s).",
    "success"
  );
  loadExperiments();
});

cancelButton.addEventListener("click", closeModal);
addButton.addEventListener("click", openAddForm);


// ---------- viewing one diary page ----------

// Adds a small "Label / text" block to the view pop-up
function addDetail(label, text) {
  const block = document.createElement("p");
  block.className = "detail-block";

  const labelTag = document.createElement("strong");
  labelTag.textContent = label;
  block.appendChild(labelTag);

  block.appendChild(document.createTextNode(orDash(text)));
  viewBody.appendChild(block);
}

// Adds a heading and a bullet list (used for chemicals and equipment)
function addList(label, lines) {
  const heading = document.createElement("strong");
  heading.textContent = label;
  viewBody.appendChild(heading);

  if (lines.length === 0) {
    const none = document.createElement("p");
    none.className = "detail-block";
    none.textContent = "None";
    viewBody.appendChild(none);
    return;
  }

  const list = document.createElement("ul");
  list.className = "detail-list";
  for (const line of lines) {
    const item = document.createElement("li");
    item.textContent = line;
    list.appendChild(item);
  }
  viewBody.appendChild(list);
}

async function viewExperiment(logId) {
  const result = await api("/api/experiments/" + logId);

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  const exp = result.data;

  viewTitle.textContent = exp.title;
  viewBody.innerHTML = "";

  addDetail("Lab", exp.lab_name);
  addDetail("Scientist", exp.scientist);
  addDetail("Date", prettyDate(exp.experiment_date));
  addDetail("Objective", exp.objective);
  addDetail("Procedure notes", exp.procedure_notes);
  addDetail("Observations", exp.observations);
  addDetail("Result summary", exp.result_summary);

  addList("Chemicals used", exp.chemicals.map(function (c) {
    return c.chemical_name + ": " + c.quantity_used + " " + orDash(c.unit);
  }));

  addList("Equipment used", exp.equipment.map(function (m) {
    return m.equipment_name + ": " + m.usage_hours + " hours";
  }));

  viewModal.classList.add("open");
}

viewClose.addEventListener("click", function () {
  viewModal.classList.remove("open");
});


// ---------- deleting ----------

async function deleteExperiment(logId) {
  const exp = findExperiment(logId);
  const name = exp ? exp.title : "this experiment";

  if (!confirm("Delete " + name + "? Its chemical and equipment lists go with it. This cannot be undone.")) return;

  const result = await api("/api/experiments/" + logId, { method: "DELETE" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Experiment deleted.", "success");
  loadExperiments();
}


// ---------- start ----------

async function startPage() {
  const user = await currentUserPromise;
  if (!user) return;

  currentUser = user;
  canSeeAll = (user.role === "Admin" || user.role === "Lab Staff");

  if (!canSeeAll) {
    pageHint.textContent = "Your lab diary: the experiments you have written.";
  }

  loadLabChoices();
  loadChemicalChoices();
  loadEquipmentChoices();
  loadExperiments();
}

startPage();