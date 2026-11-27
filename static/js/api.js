// api.js - one shared "phone" for talking to the kitchen (the Flask API)

// Your login badge (cookie) only works on 127.0.0.1, so move there if needed.
if (window.location.hostname === "localhost") {
  window.location.replace(window.location.href.replace("localhost", "127.0.0.1"));
}

// Usage:  const result = await api("/api/labs/");
//         const result = await api("/api/labs/", { method: "POST", body: { lab_name: "X" } });
// Always gives back an object with success true/false.
async function api(url, options = {}) {
  const settings = {
    method: options.method || "GET",
    headers: { "Content-Type": "application/json" }
  };

  if (options.body !== undefined) {
    settings.body = JSON.stringify(options.body);
  }

  let response;
  try {
    response = await fetch(url, settings);
  } catch (problem) {
    return { success: false, error: "Cannot reach the server. Is Flask running?", status: 0 };
  }

  let result;
  try {
    result = await response.json();
  } catch (problem) {
    result = { success: false, error: "The server sent an unexpected reply." };
  }

  result.status = response.status;
  return result;
}