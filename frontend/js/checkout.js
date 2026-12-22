"use strict";
(async () => {
  const { api, esc, inr, $, loadingHTML, showAlert, uuid } = ShopQA;
  await ShopQA.requireLogin();
  const content = $("#checkout-content");
  const alertBox = $("#checkout-alert");
  // One key per checkout visit: double-clicks and retries reuse it, so only one order is ever created.
  const idempotencyKey = uuid();
  content.innerHTML = loadingHTML("Preparing your order…");

  const [addrRes, reviewRes] = await Promise.all([api("addresses"), api("checkout/validate", { method: "POST", body: {} })]);
  if (!reviewRes.ok) { content.innerHTML = `<div class="alert alert-error">${esc(reviewRes.error.message)}</div>`; return; }
  let review = reviewRes.data;
  if (!review.items.length) { location.href = "cart.html"; return; }
  const addresses = addrRes.ok ? addrRes.data : [];

  function addressesHTML() {
    if (!addresses.length) return `<p id="no-address-message" data-testid="no-address-message">You have no saved address.</p>`;
    return addresses.map((a, idx) => `
      <div class="option-card">
        <input type="radio" name="address_id" id="address-${a.id}" value="${a.id}" data-testid="address-option" ${idx === 0 ? "checked" : ""}>
        <label for="address-${a.id}"><strong>${esc(a.full_name)}</strong> · ${esc(a.mobile)}<br>
          ${esc(a.line1)}${a.line2 ? ", " + esc(a.line2) : ""}, ${esc(a.city)}, ${esc(a.state)} ${esc(a.postal_code)}</label>
      </div>`).join("");
  }

  function reviewHTML(s, blocked) {
    return `
      <ul id="review-items" data-testid="review-items">${review.items.map((i) =>
        `<li data-testid="review-item">${esc(i.name)} × ${i.quantity} — ${inr(i.line_total)}</li>`).join("")}</ul>
      <div class="summary-row"><span>Subtotal</span><span id="review-subtotal" data-testid="review-subtotal">${inr(s.subtotal)}</span></div>
      <div class="summary-row"><span>Coupon${s.coupon_code ? " (" + esc(s.coupon_code) + ")" : ""}</span><span id="review-coupon" data-testid="review-coupon">−${inr(s.coupon_discount)}</span></div>
      <div class="summary-row"><span>Tax (18%)</span><span id="review-tax" data-testid="review-tax">${inr(s.tax)}</span></div>
      <div class="summary-row"><span>Shipping</span><span id="review-shipping" data-testid="review-shipping">${Number(s.shipping) === 0 ? "FREE" : inr(s.shipping)}</span></div>
      <div class="summary-row total"><span>Total</span><span id="review-total" data-testid="review-total">${inr(s.total)}</span></div>
      <button type="submit" class="btn btn-block" id="place-order-button" data-testid="place-order-button" ${blocked ? "disabled" : ""}>Place order</button>`;
  }

  function render() {
    const problems = review.problems.map((p) => `<li>${esc(p.message)}</li>`).join("");
    const changed = review.notices.map((n) => `<div class="alert alert-warn" data-testid="checkout-notice">${esc(n.message)}</div>`).join("");
    content.innerHTML = `
      ${problems ? `<div class="alert alert-error" id="checkout-problems" data-testid="checkout-problems" role="alert"><ul>${problems}</ul>
         <a href="cart.html">Return to cart</a></div>` : ""}
      ${changed}
      <form id="checkout-form" data-testid="checkout-form" novalidate>
        <div class="cart-layout">
          <div>
            <section class="card" aria-labelledby="address-heading">
              <h2 id="address-heading">1. Shipping address</h2>
              ${addressesHTML()}
              <a href="profile.html" id="manage-addresses-link" data-testid="manage-addresses-link">${addresses.length ? "Manage addresses" : "Add an address"}</a>
            </section>
            <section class="card" aria-labelledby="payment-heading">
              <h2 id="payment-heading">2. Payment (simulated)</h2>
              <p class="alert alert-info">Practice payments only. Never enter real card or bank details anywhere on ShopQA.</p>
              <fieldset>
                <legend class="hidden">Payment method</legend>
                <div class="option-card"><input type="radio" name="payment_method" id="pay-card" value="CARD" checked data-testid="pay-card">
                  <label for="pay-card">Card (simulated)</label></div>
                <div class="option-card"><input type="radio" name="payment_method" id="pay-upi" value="UPI" data-testid="pay-upi">
                  <label for="pay-upi">UPI (simulated)</label></div>
                <div class="option-card"><input type="radio" name="payment_method" id="pay-cod" value="COD" data-testid="pay-cod">
                  <label for="pay-cod">Cash on delivery</label></div>
              </fieldset>
              <div class="field" id="card-fields">
                <label for="test-card">Test card outcome</label>
                <select id="test-card" name="test_card" data-testid="test-card">
                  <option value="SUCCESS">Test card — payment succeeds</option>
                  <option value="DECLINED">Test card — payment declined</option>
                  <option value="TIMEOUT">Test card — payment times out</option>
                  <option value="UNAVAILABLE">Test card — gateway unavailable</option>
                </select>
              </div>
              <div class="field hidden" id="upi-fields">
                <label for="upi-id">Simulated UPI ID</label>
                <input id="upi-id" name="upi_id" placeholder="success@shopqa" maxlength="40" data-testid="upi-id" aria-describedby="upi-help">
                <small class="muted" id="upi-help">Use success@shopqa, declined@shopqa, timeout@shopqa or unavailable@shopqa.</small>
              </div>
            </section>
          </div>
          <aside class="summary-card" aria-labelledby="review-heading">
            <h2 id="review-heading">3. Review</h2>
            ${reviewHTML(review.summary, problems || !addresses.length)}
          </aside>
        </div>
      </form>`;
    const form = $("#checkout-form");
    form.addEventListener("change", () => {
      const m = form.payment_method.value;
      $("#card-fields").classList.toggle("hidden", m !== "CARD");
      $("#upi-fields").classList.toggle("hidden", m !== "UPI");
    });
    form.addEventListener("submit", placeOrder);
  }

  async function placeOrder(e) {
    e.preventDefault();
    const form = e.target;
    const btn = $("#place-order-button");
    showAlert(alertBox, "");
    const method = form.payment_method.value;
    const body = { address_id: Number(form.address_id?.value), payment_method: method, expected_total: Number(review.summary.total) };
    if (method === "CARD") body.test_card = form.test_card.value;
    if (method === "UPI") body.upi_id = form.upi_id.value.trim();
    btn.disabled = true;
    btn.textContent = "Placing order…";
    const r = await api("orders", { method: "POST", body, headers: { "Idempotency-Key": idempotencyKey } });
    if (r.ok) { location.href = `order.html?id=${r.data.id}&placed=1`; return; }
    btn.disabled = false;
    btn.textContent = "Place order";
    if (r.error.code === "PRICE_CHANGED" || r.error.code === "COUPON_REMOVED") {
      const again = await api("checkout/validate", { method: "POST", body: {} });
      if (again.ok) { review = again.data; render(); }
    }
    const fieldMsgs = (r.error.details || []).map((d) => d.message);
    showAlert(alertBox, fieldMsgs.length && r.error.code === "VALIDATION_ERROR" ? fieldMsgs.join(" ") : r.error.message);
    window.scrollTo(0, 0);
  }

  render();
})();
