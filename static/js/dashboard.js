// dashboard.js - welcome banner, number cards, "needs attention" list and active bookings

// Small pictures for the number cards
const ICONS = {
  lab: '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3"/></svg>',
  equipment: '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/></svg>',
  wrench: '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 6a4 4 0 0 0 5 5l-9 9a2 2 0 0 1-3-3l9-9a4 4 0 0 0-2-2z"/></svg>',
  calendar: '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
  drop: '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z"/></svg>',
  box: '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 8l9-5 9 5v8l-9 5-9-5zM3 8l9 5 9-5M12 13v8"/></svg>',
  notebook: '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h12a2 2 0 0 1 2 2v14H7a2 2 0 0 1-2-2zM9 9h6M9 13h6"/></svg>'
};

// [data key, label, chip gradient, icon]
const statCards = [
  ["total_labs", "Labs", "linear-gradient(135deg, #0f766e, #14b8a6)", ICONS.lab],
  ["total_equipment", "Equipment", "linear-gradient(135deg, #0891b2, #38bdf8)", ICONS.equipment],
  ["under_maintenance", "Under maintenance", "linear-gradient(135deg, #f59e0b, #f97316)", ICONS.wrench],
  ["active_bookings", "Active bookings", "linear-gradient(135deg, #6366f1, #8b5cf6)", ICONS.calendar],
  ["low_stock_chemicals", "Low-stock chemicals", "linear-gradient(135deg, #ef4444, #f43f5e)", ICONS.drop],
  ["pending_requests", "Pending requests", "linear-gradient(135deg, #ec4899, #a855f7)", ICONS.box],
  ["total_experiments", "Experiments", "linear-gradient(135deg, #10b981, #059669)", ICONS.notebook]
];

const messageBox = document.getElementById("dashboard-message");
const heroTitle = document.getElementById("hero-title");
const heroText = document.getElementById("hero-text");
const statGrid = document.getElementById("stat-grid");
const dashGrid = document.getElementById("dash-grid");
const attentionPanel = document.getElementById("attention-panel");
const attentionBody = document.getElementById("attention-body");
const bookingsBody = document.getElementById("bookings-body");


// ---------- small helpers ----------

function showError(text) {
  messageBox.textContent = text;
  messageBox.className = "message error";
}

function greeting() {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

// plural(1, "booking", "bookings") gives "booking", plural(4, ...) gives "bookings"
function plural(count, one, many) {
  return count === 1 ? one : many;
}

// If something is empty, show a dash instead of the word "null"
function orDash(value) {
  return (value === null || value === undefined || value === "") ? "-" : value;
}

// "3.00" becomes "3"
function tidyNumber(value) {
  return String(Number(value));
}

// Makes a <div> with some text and an optional class
function makeLine(text, className) {
  const line = document.createElement("div");
  line.textContent = text;
  if (className) line.className = className;
  return line;
}

// Makes a <td>. Each part can be plain text or an element.
function makeCell(...parts) {
  const cell = document.createElement("td");
  for (const part of parts) {
    cell.appendChild(typeof part === "string" ? document.createTextNode(part) : part);
  }
  return cell;
}

// A small coloured label, for example makeBadge("Low stock", "low")
function makeBadge(text, kind) {
  const badge = document.createElement("span");
  badge.className = "badge badge-" + kind;
  badge.textContent = text;
  return badge;
}

function showEmpty(tbody, text) {
  tbody.innerHTML = "";
  const row = document.createElement("tr");
  const cell = makeCell(text);
  cell.colSpan = 4;
  row.appendChild(cell);
  tbody.appendChild(row);
}

// Turns a stored date into "2026-11-20" (shown exactly as stored, no timezone shifting)
function dateText(value) {
  const date = new Date(value);
  if (isNaN(date)) return "-";
  return date.toISOString().slice(0, 10);
}

// Gives two short lines for a booking time: [first line, second line]
function whenLines(start, end) {
  const s = new Date(start);
  const e = new Date(end);
  if (isNaN(s) || isNaN(e)) return ["-", ""];

  const startDay = s.toISOString().slice(0, 10);
  const endDay = e.toISOString().slice(0, 10);
  const startTime = s.toISOString().slice(11, 16);
  const endTime = e.toISOString().slice(11, 16);

  if (startDay === endDay) return [startDay, startTime + " - " + endTime];
  return [startDay + " " + startTime, "to " + endDay + " " + endTime];
}


// ---------- the welcome banner ----------

function fillHero(user, summary) {
  heroTitle.textContent = greeting() + ", " + user.full_name;

  if (summary) {
    const low = summary.low_stock_chemicals;
    const active = summary.active_bookings;
    const pending = summary.pending_requests;
    heroText.textContent =
      "Right now: " + low + " low-stock " + plural(low, "chemical", "chemicals") +
      ", " + active + " active " + plural(active, "booking", "bookings") +
      " and " + pending + " pending " + plural(pending, "request", "requests") + ".";
  } else {
    heroText.textContent = "Book the equipment you need and log the chemicals you use.";
  }
}


// ---------- the number cards ----------

function drawStats(summary) {
  statGrid.innerHTML = "";

  for (const [key, label, gradient, icon] of statCards) {
    const card = document.createElement("div");
    card.className = "stat-card";

    const chip = document.createElement("div");
    chip.className = "stat-chip";
    chip.style.background = gradient;
    chip.innerHTML = icon;     // our own fixed picture, not user data

    const number = document.createElement("div");
    number.className = "stat-number";
    number.textContent = summary[key];

    const words = document.createElement("div");
    words.className = "stat-label";
    words.textContent = label;

    card.appendChild(chip);
    card.appendChild(number);
    card.appendChild(words);
    statGrid.appendChild(card);
  }
}


// ---------- "Needs attention" ----------

function addAttentionRow(name, kind, where, left, badges) {
  const row = document.createElement("tr");

  const nameCell = makeCell(makeLine(name, "cell-main"), makeLine(kind, "cell-sub"));
  const leftCell = makeCell(left);
  leftCell.className = "mono";

  const badgeCell = document.createElement("td");
  for (const badge of badges) {
    badgeCell.appendChild(badge);
  }

  row.appendChild(nameCell);
  row.appendChild(makeCell(orDash(where)));
  row.appendChild(leftCell);
  row.appendChild(badgeCell);
  attentionBody.appendChild(row);
}

function drawAttention(alerts) {
  attentionBody.innerHTML = "";

  // A chemical can be low AND expiring, so we collect each chemical once, with all its badges
  const chemicals = new Map();

  for (const item of alerts.low_stock_chemicals || []) {
    chemicals.set(item.chemical_id, {
      name: item.chemical_name,
      lab: item.lab_name,
      left: tidyNumber(item.quantity) + " " + item.unit,
      badges: [makeBadge("Low stock", "low")]
    });
  }

  for (const item of alerts.expiring_chemicals || []) {
    if (!chemicals.has(item.chemical_id)) {
      chemicals.set(item.chemical_id, {
        name: item.chemical_name,
        lab: item.lab_name,
        left: tidyNumber(item.quantity) + " " + item.unit,
        badges: []
      });
    }
    const entry = chemicals.get(item.chemical_id);
    if (item.already_expired) {
      entry.badges.push(makeBadge("Expired", "expired"));
    } else {
      entry.badges.push(makeBadge("Expires " + dateText(item.expiry_date), "expiring"));
    }
  }

  let rowCount = 0;

  for (const entry of chemicals.values()) {
    addAttentionRow(entry.name, "Chemical", entry.lab, entry.left, entry.badges);
    rowCount++;
  }

  for (const item of alerts.low_stock_consumables || []) {
    addAttentionRow(
      item.item_name,
      "Consumable",
      item.lab_name,
      item.stock_qty + " " + item.unit,
      [makeBadge("Low stock", "low")]
    );
    rowCount++;
  }

  if (rowCount === 0) {
    showEmpty(attentionBody, "Nothing needs attention. All stock levels look healthy.");
  }
}


// ---------- "Active bookings" ----------

function drawBookings(bookings) {
  bookingsBody.innerHTML = "";

  if (bookings.length === 0) {
    showEmpty(bookingsBody, "No active bookings right now.");
    return;
  }

  // Only the first 5, the Bookings page has the full list
  for (const booking of bookings.slice(0, 5)) {
    const row = document.createElement("tr");

    const equipmentCell = makeCell(
      makeLine(orDash(booking.equipment_name), "cell-main"),
      makeLine(orDash(booking.lab_name), "cell-sub")
    );

    const when = whenLines(booking.start_time, booking.end_time);
    const whenCell = makeCell(makeLine(when[0], "mono"), makeLine(when[1], "cell-sub mono"));

    const status = String(booking.status || "");
    const statusCell = document.createElement("td");
    if (status !== "") {
      statusCell.appendChild(makeBadge(status, status.toLowerCase()));
    } else {
      statusCell.textContent = "-";
    }

    row.appendChild(equipmentCell);
    row.appendChild(makeCell(orDash(booking.booked_by)));
    row.appendChild(whenCell);
    row.appendChild(statusCell);
    bookingsBody.appendChild(row);
  }
}


// ---------- start ----------

async function loadDashboard() {
  const user = await currentUserPromise;
  if (!user) return;

  const isStaff = (user.role === "Admin" || user.role === "Lab Staff");

  // Researchers: only the banner and the bookings list (the summary is staff-only)
  if (!isStaff) {
    fillHero(user, null);
    statGrid.style.display = "none";
    attentionPanel.style.display = "none";
    dashGrid.classList.add("single");

    const bookingsResult = await api("/api/dashboard/active-bookings");
    if (!bookingsResult.success) {
      showError(bookingsResult.error);
      return;
    }
    drawBookings(bookingsResult.data);
    return;
  }

  // Staff: ask for all three things at the same time
  const [summaryResult, alertsResult, bookingsResult] = await Promise.all([
    api("/api/dashboard/summary"),
    api("/api/dashboard/alerts"),
    api("/api/dashboard/active-bookings")
  ]);

  if (summaryResult.success) {
    fillHero(user, summaryResult.data);
    drawStats(summaryResult.data);
  } else {
    fillHero(user, null);
    showError(summaryResult.error);
  }

  if (alertsResult.success) {
    drawAttention(alertsResult.data);
  } else {
    showError(alertsResult.error);
  }

  if (bookingsResult.success) {
    drawBookings(bookingsResult.data);
  } else {
    showError(bookingsResult.error);
  }
}

loadDashboard();