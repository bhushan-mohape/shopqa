"use strict";
(async () => {
  const { api, esc, $, showAlert, showFieldErrors, confirmDialog, toast } = ShopQA;
  const user = await ShopQA.requireLogin();
  const alertBox = $("#profile-alert");
  const profileForm = $("#profile-form");
  const addressForm = $("#address-form");
  const FIELDS = ["full_name", "mobile", "line1", "line2", "city", "state", "postal_code"];
  const STATES = ["Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Delhi", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jammu and Kashmir", "Jharkhand", "Karnataka", "Kerala", "Ladakh", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal"];
  $("#address-state").innerHTML = `<option value="">Select state</option>` + STATES.map((s) => `<option>${esc(s)}</option>`).join("");
  let addresses = [];

  profileForm.first_name.value = user.first_name;
  profileForm.last_name.value = user.last_name;
  $("#profile-email").value = user.email;

  profileForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const r = await api("users/me", {
      method: "PATCH",
      body: { first_name: profileForm.first_name.value.trim(), last_name: profileForm.last_name.value.trim() },
    });
    showFieldErrors(profileForm, r.ok ? [] : r.error.details);
    if (r.ok) { showAlert(alertBox, "Profile saved.", "success"); ShopQA.loadSession(); }
    else showAlert(alertBox, r.error.message);
  });

  async function loadAddresses() {
    const r = await api("addresses");
    const list = $("#address-list");
    if (!r.ok) { list.innerHTML = `<p class="alert alert-error">${esc(r.error.message)}</p>`; return; }
    addresses = r.data;
    list.innerHTML = addresses.length ? addresses.map((a) => `
      <div class="option-card" data-testid="address-card" id="address-card-${a.id}">
        <div><strong>${esc(a.full_name)}</strong> · ${esc(a.mobile)}<br>${esc(a.line1)}${a.line2 ? ", " + esc(a.line2) : ""},
          ${esc(a.city)}, ${esc(a.state)} ${esc(a.postal_code)}, ${esc(a.country)}<br>
          <button type="button" class="btn-link" data-edit="${a.id}" id="edit-address-${a.id}" data-testid="edit-address-button">Edit</button> ·
          <button type="button" class="btn-link" data-delete="${a.id}" id="delete-address-${a.id}" data-testid="delete-address-button">Delete</button></div>
      </div>`).join("") : `<p id="no-addresses" data-testid="no-addresses" class="muted">No saved addresses yet.</p>`;
  }

  function openForm(a = null) {
    addressForm.reset();
    showFieldErrors(addressForm, []);
    addressForm.elements.id.value = a ? a.id : "";
    $("#address-form-heading").textContent = a ? "Edit address" : "Add address";
    if (a) for (const k of FIELDS) addressForm.elements[k].value = a[k] || "";
    addressForm.classList.remove("hidden");
    addressForm.elements.full_name.focus();
  }

  $("#add-address-button").addEventListener("click", () => openForm());
  $("#cancel-address-button").addEventListener("click", () => addressForm.classList.add("hidden"));
  $("#address-list").addEventListener("click", async (e) => {
    const edit = e.target.closest("[data-edit]");
    if (edit) openForm(addresses.find((a) => a.id === Number(edit.dataset.edit)));
    const del = e.target.closest("[data-delete]");
    if (del && (await confirmDialog("Delete this address?", "Delete", true))) {
      const r = await api(`addresses/${del.dataset.delete}`, { method: "DELETE" });
      if (r.ok) { toast("Address deleted."); loadAddresses(); } else showAlert(alertBox, r.error.message);
    }
  });

  addressForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = { country: "India" };
    for (const k of FIELDS) body[k] = addressForm.elements[k].value.trim();
    if (!body.line2) body.line2 = null;
    const errs = [];
    for (const [k, t] of [["full_name", "Full name"], ["mobile", "Mobile"], ["line1", "Address line 1"], ["city", "City"], ["state", "State"], ["postal_code", "PIN code"]])
      if (!body[k]) errs.push({ field: k, message: `${t} is required.` });
    if (body.mobile && !/^[6-9]\d{9}$/.test(body.mobile))
      errs.push({ field: "mobile", message: "Enter a valid 10-digit Indian mobile number (digits only, starting with 6–9)." });
    if (body.postal_code && !/^[1-9]\d{5}$/.test(body.postal_code))
      errs.push({ field: "postal_code", message: "Enter a valid 6-digit PIN code (first digit cannot be 0)." });
    showFieldErrors(addressForm, errs);
    if (errs.length) return;
    const id = addressForm.elements.id.value;
    const r = await api(id ? `addresses/${id}` : "addresses", { method: id ? "PUT" : "POST", body });
    if (r.ok) { addressForm.classList.add("hidden"); toast("Address saved."); loadAddresses(); return; }
    const unmatched = showFieldErrors(addressForm, r.error.details);
    if (unmatched.length || !r.error.details?.length) showAlert(alertBox, unmatched[0] || r.error.message);
  });

  loadAddresses();
})();
