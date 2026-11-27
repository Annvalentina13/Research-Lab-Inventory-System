// chemical_issues.js - shows the chemical sign-out sheet and lets people take a chemical

const issuesBody = document.getElementById("issues-body");
const pageMessage = document.getElementById("page-message");
const addButton = document.getElementById("add-issue-button");
const filterRow = document.getElementById("filter-row");
const viewBox = document.getElementById("view-box");

const modal = document.getElementById("issue-modal");
const modalMessage = document.getElementById("modal-message");
const issueForm = document.getElementById("issue-form");
const saveButton = document.getElementById("save-button");
const cancelButton = document.getElementById("cancel-button");

const chemicalBox = document.getElementById("chemical-id");
const quantityBox = document.getElementById("quantity-issued");
const purposeBox = document.getElementById("purpose");

let allIssues = [];         // the issues we last loaded
let viewing = "mine";       // which list is on screen: "mine" or "all"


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

// If something is empty (null), show a dash instead of the word "null"
function orDash(value) {
  return (value === null || value === undefined || value === "") ? "-" : value;
}

// Turns "Fri, 02 Oct 2026 23:28:27 GMT" into "2026-10-02 23:28".
// The time is shown exactly as it was stored, with no timezone shifting.
function prettyDateTime(value) {
  if (value === null || value === undefined) return "-";
  const date = new Date(value);
  if (isNaN(date)) return "-";
  const text = date.toISOString();
  return text.slice(0, 10) + " " + text.slice(11, 16);
}

// Turns a date into "2026-11-10" (no time)
function prettyDate(value) {
  if (value === null || value === undefined) return null;
  const date = new Date(value);
  if (isNaN(date)) return null;
  return date.toISOString().slice(0, 10);
}

// Today's date as "2026-11-07", using the clock on this computer
function todayText() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return now.getFullYear() + "-" + month + "-" + day;
}

// "0.50" becomes "0.5" so numbers look tidy
function tidyNumber(value) {
  return String(Number(value));
}


// ---------- showing the table ----------

function drawTable() {
  issuesBody.innerHTML = "";

  if (allIssues.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell(viewing === "mine" ? "You have not taken any chemicals yet." : "No chemicals have been issued yet.");
    cell.colSpan = 6;
    row.appendChild(cell);
    issuesBody.appendChild(row);
    return;
  }

  for (const issue of allIssues) {
    const row = document.createElement("tr");

    row.appendChild(makeCell(issue.issue_id));
    row.appendChild(makeCell(issue.chemical_name));
    row.appendChild(makeCell(tidyNumber(issue.quantity_issued) + " " + issue.unit));
    row.appendChild(makeCell(issue.issued_to));
    row.appendChild(makeCell(prettyDateTime(issue.issue_date)));
    row.appendChild(makeCell(orDash(issue.purpose)));

    issuesBody.appendChild(row);
  }
}

async function loadIssues() {
  const wanted = viewBox.value;   // "mine" or "all"
  const path = (wanted === "all") ? "/api/chemical-issues/" : "/api/chemical-issues/mine";
  const result = await api(path);

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  viewing = wanted;
  allIssues = result.data;
  drawTable();
}

viewBox.addEventListener("change", loadIssues);


// ---------- filling the Chemical dropdown ----------

async function loadChemicalChoices() {
  const result = await api("/api/chemicals/");

  if (!result.success) {
    showPageMessage("Could not load the chemical list: " + result.error, "error");
    return;
  }

  // Only chemicals that are not expired and still have some stock can be taken
  const today = todayText();
  const usable = result.data.filter(function (item) {
    const expiry = prettyDate(item.expiry_date);
    const expired = (expiry !== null && expiry < today);
    return !expired && Number(item.quantity) > 0;
  });

  chemicalBox.innerHTML = "";

  if (usable.length === 0) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No chemicals are available right now";
    chemicalBox.appendChild(option);
    return;
  }

  for (const item of usable) {
    const option = document.createElement("option");
    option.value = item.chemical_id;
    option.textContent = item.chemical_name + " (" + tidyNumber(item.quantity) + " " + item.unit + " left)";
    chemicalBox.appendChild(option);
  }
}


// ---------- the pop-up form ----------

function openIssueForm() {
  issueForm.reset();
  modalMessage.className = "message";
  modal.classList.add("open");
}

function closeModal() {
  modal.classList.remove("open");
}

issueForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  modalMessage.className = "message";

  const body = {
    chemical_id: Number(chemicalBox.value),
    quantity_issued: Number(quantityBox.value),
    purpose: purposeBox.value.trim() === "" ? null : purposeBox.value.trim()
  };

  saveButton.disabled = true;
  saveButton.textContent = "Saving...";

  const result = await api("/api/chemical-issues/", { method: "POST", body: body });

  saveButton.disabled = false;
  saveButton.textContent = "Take";

  if (!result.success) {
    modalMessage.textContent = result.error;
    modalMessage.className = "message error";
    return;
  }

  closeModal();

  let text = "Chemical issued. " + tidyNumber(result.data.remaining) + " " + result.data.unit + " left in stock.";
  if (result.data.warning) {
    text += " " + result.data.warning;
  }
  showPageMessage(text, "success");

  loadIssues();
  loadChemicalChoices();   // the stock changed, so refresh the dropdown numbers
});

cancelButton.addEventListener("click", closeModal);


// ---------- start ----------

async function startPage() {
  const user = await currentUserPromise;
  if (!user) return;

  const isStaff = (user.role === "Admin" || user.role === "Lab Staff");

  // Researchers can only ever see their own lines, so hide the filter for them
  if (!isStaff) {
    filterRow.style.display = "none";
  }

  addButton.addEventListener("click", openIssueForm);
  loadChemicalChoices();
  loadIssues();
}

startPage();