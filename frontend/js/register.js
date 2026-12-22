"use strict";
(() => {
  const { api, $, showAlert, showFieldErrors } = ShopQA;
  ShopQA.loadSession();
  const form = $("#register-form");
  const alertBox = $("#register-alert");
  const PASSWORD_RULE = "Password must be at least 8 characters and include an uppercase letter, a lowercase letter, a digit and a special character.";
  const NAME = /^[A-Za-z][A-Za-z .'-]*$/;

  function validate(d) {
    const errs = [];
    for (const [field, text] of [["first_name", "First name"], ["last_name", "Last name"]]) {
      if (!d[field]) errs.push({ field, message: `${text} is required.` });
      else if (d[field].length < 2 || d[field].length > 50) errs.push({ field, message: `${text} must be 2–50 characters.` });
      else if (!NAME.test(d[field])) errs.push({ field, message: `${text} may contain only letters, spaces, apostrophes, dots and hyphens.` });
    }
    if (!d.email) errs.push({ field: "email", message: "Email is required." });
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(d.email)) errs.push({ field: "email", message: "Enter a valid email address." });
    const pw = d.password;
    if (!pw) errs.push({ field: "password", message: "Password is required." });
    else if (pw.length < 8 || !/[A-Z]/.test(pw) || !/[a-z]/.test(pw) || !/\d/.test(pw) || !/[^A-Za-z0-9]/.test(pw))
      errs.push({ field: "password", message: PASSWORD_RULE });
    if (!d.confirm_password) errs.push({ field: "confirm_password", message: "Please confirm your password." });
    else if (pw !== d.confirm_password) errs.push({ field: "confirm_password", message: "Passwords do not match." });
    if (!d.accept_terms) errs.push({ field: "accept_terms", message: "You must accept the terms of use." });
    return errs;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    showAlert(alertBox, "");
    const d = {
      first_name: form.first_name.value.trim(),
      last_name: form.last_name.value.trim(),
      email: form.email.value.trim(),
      password: form.password.value,
      confirm_password: form.confirm_password.value,
      accept_terms: form.accept_terms.checked,
    };
    const errs = validate(d);
    showFieldErrors(form, errs);
    if (errs.length) { form.querySelector('[aria-invalid="true"]')?.focus(); return; }
    const btn = $("#register-button");
    btn.disabled = true;
    const r = await api("auth/register", { method: "POST", body: d });
    btn.disabled = false;
    if (r.ok) { location.href = "login.html?registered=1"; return; }
    // The server's "passwords do not match" check reports on the whole request; show it on the confirm field.
    const details = (r.error.details || []).map((x) => (x.field === "request" ? { ...x, field: "confirm_password" } : x));
    const unmatched = showFieldErrors(form, details);
    showAlert(alertBox, unmatched[0] || r.error.message);
  });
})();
