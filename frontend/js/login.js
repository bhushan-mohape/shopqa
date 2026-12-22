"use strict";
(() => {
  const { api, $, param, showAlert, showFieldErrors } = ShopQA;
  const form = $("#login-form");
  const alertBox = $("#login-alert");
  if (param("registered")) showAlert(alertBox, "Registration successful. Please log in.", "success");
  if (param("logged_out")) showAlert(alertBox, "You have been logged out.", "info");
  ShopQA.loadSession().then((u) => { if (u && !param("logged_out")) location.href = "index.html"; });

  $("#show-password").addEventListener("change", (e) => { form.password.type = e.target.checked ? "text" : "password"; });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    showAlert(alertBox, "");
    const email = form.email.value.trim();
    const password = form.password.value;
    const errors = [];
    if (!email) errors.push({ field: "email", message: "Email is required." });
    if (!password) errors.push({ field: "password", message: "Password is required." });
    showFieldErrors(form, errors);
    if (errors.length) return;
    const btn = $("#login-button");
    btn.disabled = true;
    btn.textContent = "Logging in…";
    const r = await api("auth/login", { method: "POST", body: { email, password } });
    btn.disabled = false;
    btn.textContent = "Log in";
    if (!r.ok) { showAlert(alertBox, r.error.message); return; }
    const next = param("next");
    // Only same-folder page names are allowed as redirect targets (no open redirects).
    location.href = next && /^[a-z-]+\.html(\?[\w=&%.-]*)?$/i.test(next) ? next : "index.html";
  });
})();
