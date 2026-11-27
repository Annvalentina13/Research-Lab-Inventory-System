// login.js - sends the email and password to the kitchen (/api/auth/login)

const form = document.getElementById("login-form");
const emailBox = document.getElementById("email");
const passwordBox = document.getElementById("password");
const loginButton = document.getElementById("login-button");
const messageBox = document.getElementById("message");

function showMessage(text, kind) {
  messageBox.textContent = text;
  messageBox.className = "message " + kind;
}

form.addEventListener("submit", async function (event) {
  event.preventDefault();
  messageBox.className = "message";

  loginButton.disabled = true;
  loginButton.textContent = "Logging in...";

  const result = await api("/api/auth/login", {
    method: "POST",
    body: {
      email: emailBox.value.trim(),
      password: passwordBox.value
    }
  });

  if (result.success) {
    window.location.href = "/dashboard";
    return;
  }

  showMessage(result.error || "Login failed.", "error");
  loginButton.disabled = false;
  loginButton.textContent = "Log in";
});