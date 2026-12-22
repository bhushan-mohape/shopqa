"use strict";
(async () => {
  const { api, esc, inr, $, param, date, loadingHTML, statusHTML, showAlert, label } = ShopQA;
  await ShopQA.requireLogin();
  const content = $("#order-content");
  const alertBox = $("#order-alert");
  const id = Number(param("id"));
  if (param("placed")) showAlert(alertBox, "Thank you! Your order has been placed successfully.", "success");

  function itemsHTML(o) {
    return o.items.map((i) => `
      <tr data-testid="order-item-row"><td>${esc(i.name)} <span class="muted">(${esc(i.sku)})</span>${i.is_returnable ? "" : ' <span class="tag tag-warn">Not returnable</span>'}</td>
        <td class="num">${inr(i.unit_price)}</td><td class="num" data-testid="order-item-quantity">${i.quantity}</td>
        <td class="num">${inr(i.line_total)}</td></tr>`).join("");
  }

  function render(o) {
    const b = o.price_breakdown, a = o.shipping_address;
    document.title = `Order ${o.reference} — ShopQA`;
    content.innerHTML = `
      <h1>Order <span id="order-reference" data-testid="order-reference">${esc(o.reference)}</span></h1>
      <div class="card">
        <p>Placed on <span id="order-date" data-testid="order-date">${esc(date(o.created_at))}</span></p>
        <p>Order status: ${statusHTML(o.status)} · Payment: <span id="order-payment-method" data-testid="order-payment-method">${esc(o.payment_method)}</span>
           ${statusHTML(o.payment_status, "payment-status")} · Refund: ${statusHTML(o.refund_status, "refund-status")}</p>
        ${o.cancel_reason ? `<p>Cancellation reason: <span data-testid="cancel-reason">${esc(o.cancel_reason)}</span></p>` : ""}
        <div class="dialog-actions">
          <a class="btn btn-secondary" href="api/v1/orders/${o.id}/invoice" id="download-invoice-button" data-testid="download-invoice-button" download>Download invoice</a>
          ${o.can_cancel ? `<button type="button" class="btn btn-danger" id="cancel-order-button" data-testid="cancel-order-button">Cancel order</button>` : ""}
        </div>
      </div>
      <div class="table-wrap"><table id="order-items-table" data-testid="order-items-table">
        <thead><tr><th scope="col">Item</th><th scope="col" class="num">Unit price</th><th scope="col" class="num">Qty</th><th scope="col" class="num">Total</th></tr></thead>
        <tbody>${itemsHTML(o)}</tbody>
      </table></div>
      <div class="card">
        <h2>Price breakdown</h2>
        <div class="summary-row"><span>Subtotal</span><span data-testid="order-subtotal">${inr(b.subtotal)}</span></div>
        <div class="summary-row"><span>Coupon${b.coupon_code ? " (" + esc(b.coupon_code) + ")" : ""}</span><span data-testid="order-coupon">−${inr(b.coupon_discount)}</span></div>
        <div class="summary-row"><span>Tax (18%)</span><span data-testid="order-tax">${inr(b.tax)}</span></div>
        <div class="summary-row"><span>Shipping</span><span data-testid="order-shipping">${inr(b.shipping)}</span></div>
        <div class="summary-row total"><span>Total</span><span id="order-total" data-testid="order-total">${inr(b.total)}</span></div>
      </div>
      <div class="card"><h2>Shipping address</h2>
        <p data-testid="order-address">${esc(a.full_name)} · ${esc(a.mobile)}<br>${esc(a.line1)}${a.line2 ? ", " + esc(a.line2) : ""}<br>
        ${esc(a.city)}, ${esc(a.state)} ${esc(a.postal_code)}, ${esc(a.country)}</p></div>
      <div class="card"><h2>Status history</h2><ol id="status-history" data-testid="status-history">
        ${o.status_history.map((h) => `<li>${esc(label(h.to_status))} — ${esc(date(h.at))}${h.note ? " · " + esc(h.note) : ""}</li>`).join("")}</ol></div>
      <dialog id="cancel-dialog" data-testid="cancel-dialog" aria-labelledby="cancel-dialog-title">
        <form id="cancel-form" novalidate>
          <h2 id="cancel-dialog-title">Cancel this order?</h2>
          <label for="cancel-reason">Reason for cancellation</label>
          <select id="cancel-reason" name="reason" data-testid="cancel-reason-select">
            <option value="">Choose a reason</option>
            <option>Ordered by mistake</option><option>Found a better price</option>
            <option>Delivery is too slow</option><option>Changed my mind</option>
          </select>
          <div class="field-error" id="cancel-reason-error" data-testid="cancel-reason-error" role="alert"></div>
          <div class="dialog-actions">
            <button type="button" class="btn btn-secondary" id="cancel-dialog-close" data-testid="cancel-dialog-close">Keep order</button>
            <button type="submit" class="btn btn-danger" id="confirm-cancel-button" data-testid="confirm-cancel-button">Cancel order</button>
          </div>
        </form>
      </dialog>`;
    const dlg = $("#cancel-dialog");
    $("#cancel-order-button")?.addEventListener("click", () => dlg.showModal());
    $("#cancel-dialog-close").addEventListener("click", () => dlg.close());
    $("#cancel-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const reason = e.target.reason.value;
      if (!reason) { $("#cancel-reason-error").textContent = "Please choose a reason."; return; }
      const r = await api(`orders/${o.id}/cancel`, { method: "POST", body: { reason } });
      dlg.close();
      if (r.ok) { showAlert(alertBox, "Your order has been cancelled.", "success"); render(r.data); }
      else showAlert(alertBox, r.error.message);
    });
  }

  content.innerHTML = loadingHTML();
  const r = Number.isInteger(id) && id > 0 ? await api(`orders/${id}`) : { ok: false };
  if (!r.ok) {
    content.innerHTML = `<div class="empty-state" id="order-not-found" data-testid="order-not-found"><h1>Order not found</h1>
      <a class="btn" href="orders.html">Back to my orders</a></div>`;
    return;
  }
  render(r.data);
})();
