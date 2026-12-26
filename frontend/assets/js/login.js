import { api, auth } from "./api.js";
import { toast, setBusy } from "./ui.js";

const errorBox = document.getElementById("auth-error");
const tabs = [...document.querySelectorAll("[data-mode]")];
const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const nextTarget = new URLSearchParams(location.search).get("next") || "/";

function error(message) {
  errorBox.textContent = message;
  errorBox.classList.add("show");
  errorBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function clearError() { errorBox.classList.remove("show"); errorBox.textContent = ""; }

function switchMode(mode) {
  clearError();
  tabs.forEach((tab) => {
    const active = tab.dataset.mode === mode;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  loginForm.classList.toggle("hidden", mode !== "login");
  registerForm.classList.toggle("hidden", mode !== "register");
}

tabs.forEach((tab) => tab.addEventListener("click", () => switchMode(tab.dataset.mode)));

if (auth.isSignedIn()) {
  api.restoreSession().then(() => location.replace(nextTarget)).catch(() => auth.clear());
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearError();
  const button = document.getElementById("login-submit");
  const username = document.getElementById("login-username").value.trim();
  const password = document.getElementById("login-password").value;
  setBusy(button, true, "Signing in…");
  try {
    const data = await api.login(username, password);
    toast(`Welcome back, ${data.user.full_name || data.user.username}.`, "success");
    setTimeout(() => location.replace(nextTarget), 220);
  } catch (err) {
    error(err.message || "Sign-in failed.");
    setBusy(button, false);
  }
});

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearError();
  const button = document.getElementById("register-submit");
  const password = document.getElementById("reg-password").value;
  const confirm = document.getElementById("reg-confirm").value;
  if (password !== confirm) {
    error("The two passwords do not match.");
    return;
  }
  setBusy(button, true, "Creating account…");
  try {
    const payload = {
      full_name: document.getElementById("reg-fullname").value.trim(),
      username: document.getElementById("reg-username").value.trim(),
      email: document.getElementById("reg-email").value.trim(),
      role: document.getElementById("reg-role").value,
      password,
    };
    const data = await api.register(payload);
    toast(`Account created. Welcome, ${data.user.full_name || data.user.username}.`, "success");
    setTimeout(() => location.replace("/"), 220);
  } catch (err) {
    error(err.message || "Registration failed.");
    setBusy(button, false);
  }
});

// Friendly touch: focus the username field when the page is ready.
setTimeout(() => document.getElementById("login-username")?.focus(), 100);
