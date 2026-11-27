// bookings.js - shows bookings, lets people book equipment, cancel, and (staff) complete

const bookingsBody = document.getElementById("bookings-body");
const pageMessage = document.getElementById("page-message");
const addButton = document.getElementById("add-booking-button");
const viewBox = document.getElementById("view-box");

const modal = document.getElementById("booking-modal");
const modalMessage = document.getElementById("modal-message");
const bookingForm = document.getElementById("booking-form");
const saveButton = document.getElementById("save-button");
const cancelButton = document.getElementById("cancel-button");

const equipmentBox = document.getElementById("equipment-id");
const startBox = document.getElementById("start-time");
const endBox = document.getElementById("end-time");
const purposeBox = document.getElementById("purpose");

let isStaff = false;        // Admin and Lab Staff can also mark bookings as completed
let allBookings = [];       // the bookings we last loaded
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

// Turns "Tue, 10 Nov 2026 14:30:00 GMT" into "2026-11-10 14:30".
// The time is shown exactly as it was stored, with no timezone shifting.
function prettyDateTime(value) {
  if (value === null || value === undefined) return "-";
  const date = new Date(value);
  if (isNaN(date)) return "-";
  const text = date.toISOString();
  return text.slice(0, 10) + " " + text.slice(11, 16);
}

// A small coloured label for the status. The word is always written out.
function makeStatusBadge(status) {
  const badge = document.createElement("span");
  badge.className = "badge badge-" + status.toLowerCase();
  badge.textContent = status;
  return badge;
}


// ---------- showing the table ----------

function drawTable() {
  bookingsBody.innerHTML = "";

  if (allBookings.length === 0) {
    const row = document.createElement("tr");
    const cell = makeCell(viewing === "mine" ? "You have no bookings yet." : "No bookings yet.");
    cell.colSpan = 8;
    row.appendChild(cell);
    bookingsBody.appendChild(row);
    return;
  }

  for (const booking of allBookings) {
    const row = document.createElement("tr");

    row.appendChild(makeCell(booking.booking_id));
    row.appendChild(makeCell(booking.equipment_name));
    row.appendChild(makeCell(booking.booked_by));
    row.appendChild(makeCell(prettyDateTime(booking.start_time)));
    row.appendChild(makeCell(prettyDateTime(booking.end_time)));
    row.appendChild(makeCell(orDash(booking.purpose)));

    const statusCell = document.createElement("td");
    statusCell.appendChild(makeStatusBadge(booking.status));
    row.appendChild(statusCell);

    // Which buttons does this person get on this row?
    const stillActive = (booking.status === "Pending" || booking.status === "Confirmed");
    // In "My bookings" every row is mine. In "All bookings" only staff may cancel others' rows.
    const mayCancel = stillActive && (viewing === "mine" || isStaff);
    const mayComplete = isStaff && booking.status === "Confirmed";

    const actionCell = document.createElement("td");
    actionCell.className = "action-cell";
    if (mayComplete) {
      actionCell.appendChild(makeButton("Complete", "btn-secondary", function () { completeBooking(booking.booking_id); }));
    }
    if (mayCancel) {
      actionCell.appendChild(makeButton("Cancel", "btn-danger", function () { cancelBooking(booking.booking_id); }));
    }
    if (!mayComplete && !mayCancel) {
      actionCell.textContent = "-";
    }
    row.appendChild(actionCell);

    bookingsBody.appendChild(row);
  }
}

async function loadBookings() {
  const wanted = viewBox.value;   // "mine" or "all"
  const path = (wanted === "all") ? "/api/bookings/" : "/api/bookings/mine";
  const result = await api(path);

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  viewing = wanted;
  allBookings = result.data;
  drawTable();
}

viewBox.addEventListener("change", loadBookings);


// ---------- filling the Equipment dropdown ----------

async function loadEquipmentChoices() {
  const result = await api("/api/equipment/");

  if (!result.success) {
    showPageMessage("Could not load the equipment list: " + result.error, "error");
    return;
  }

  // Only equipment that is free to use can be booked
  const available = result.data.filter(function (item) { return item.status === "Available"; });

  equipmentBox.innerHTML = "";

  if (available.length === 0) {
    const option = document.createElement("option");
    option.value = "";
    option.textContent = "No equipment is available right now";
    equipmentBox.appendChild(option);
    return;
  }

  for (const item of available) {
    const option = document.createElement("option");
    option.value = item.equipment_id;
    option.textContent = item.equipment_name + " (" + item.lab_name + ")";
    equipmentBox.appendChild(option);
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

function openBookingForm() {
  bookingForm.reset();
  openModal();
}

bookingForm.addEventListener("submit", async function (event) {
  event.preventDefault();
  modalMessage.className = "message";

  const body = {
    equipment_id: Number(equipmentBox.value),
    start_time: startBox.value,
    end_time: endBox.value,
    purpose: purposeBox.value.trim() === "" ? null : purposeBox.value.trim()
  };

  saveButton.disabled = true;
  saveButton.textContent = "Booking...";

  const result = await api("/api/bookings/", { method: "POST", body: body });

  saveButton.disabled = false;
  saveButton.textContent = "Book";

  if (!result.success) {
    modalMessage.textContent = result.error;
    modalMessage.className = "message error";
    return;
  }

  closeModal();
  showPageMessage("Booking confirmed.", "success");
  loadBookings();
});

cancelButton.addEventListener("click", closeModal);


// ---------- cancelling and completing ----------

async function cancelBooking(bookingId) {
  if (!confirm("Cancel this booking?")) return;

  const result = await api("/api/bookings/" + bookingId + "/cancel", { method: "POST" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Booking cancelled.", "success");
  loadBookings();
}

async function completeBooking(bookingId) {
  if (!confirm("Mark this booking as completed?")) return;

  const result = await api("/api/bookings/" + bookingId + "/complete", { method: "POST" });

  if (!result.success) {
    showPageMessage(result.error, "error");
    return;
  }

  showPageMessage("Booking marked as completed.", "success");
  loadBookings();
}


// ---------- start ----------

async function startPage() {
  const user = await currentUserPromise;
  if (!user) return;

  isStaff = (user.role === "Admin" || user.role === "Lab Staff");

  addButton.addEventListener("click", openBookingForm);
  loadEquipmentChoices();
  loadBookings();
}

startPage();