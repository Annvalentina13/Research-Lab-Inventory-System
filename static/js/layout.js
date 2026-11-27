// layout.js - runs on every page except login.
// 1. checks you are logged in (if not, back to the login page)
// 2. shows your name and role in the top bar
// 3. shows only the sidebar links your role is allowed to see
// 4. makes the Log out button work

async function requireLogin() {
  const result = await api("/api/auth/me");

  if (!result.success) {
    window.location.href = "/";
    return null;
  }

  const user = result.data;
  document.getElementById("user-info").textContent =
    user.full_name + " (" + user.role + ")";

  showLinksForRole(user.role);
  return user;
}

// Links that have a data-roles tag start hidden.
// We show them only if your role is on the list.
function showLinksForRole(role) {
  document.querySelectorAll(".nav a[data-roles]").forEach(function (link) {
    const allowedRoles = link.getAttribute("data-roles").split(",");
    if (allowedRoles.includes(role)) {
      link.style.display = "";   // back to the normal look from style.css
    }
  });
}

// Other page scripts wait for this to know who is logged in:
//   const user = await currentUserPromise;
const currentUserPromise = requireLogin();

document.getElementById("logout-button").addEventListener("click", async function () {
  await api("/api/auth/logout", { method: "POST" });
  window.location.href = "/";
});