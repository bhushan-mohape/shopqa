"use strict";
(async () => {
  const { api, esc, inr, $, loadingHTML, toast, confirmDialog, refreshCartCount, showFieldErrors } = ShopQA;
  await ShopQA.requireLogin();
  const content = $("#cart-content");
  const notices = $("#cart-notices");
  content.innerHTML = loadingHTML("Loading your cart…");

  function summaryHTML(s) {
    return `
      <div class="summary-row"><span>Subtotal</span><span id="summary-subtotal" data-testid="summary-subtotal">${inr(s.subtotal)}</span></div>
      ${Number(s.product_savings) > 0 ? `<div class="summary-row muted"><span>You saved on products</span><span id="summary-savings" data-testid="summary-savings">${inr(s.product_savings)}</span></div>` : ""}
      <div class="summary-row"><span>Coupon ${s.coupon_code ? `(<span id="applied-coupon-code" data-testid="applied-coupon-code">${esc(s.coupon_code)}</span>)` : ""}</span>
        <span id="summary-coupon" data-testid="summary-coupon">−${inr(s.coupon_discount)}</span></div>
      <div class="summary-row"><span>Tax (18%, fictional)</span><span id="summary-tax" data-testid="summary-tax">${inr(s.tax)}</span></div>
      <div class="summary-row"><span>Shipping</span><span id="summary-shipping" data-testid="summary-shipping">${Number(s.shipping) === 0 ? "FREE" : inr(s.shipping)}</span></div>
      <div class="summary-row total"><span>Total</span><span id="summary-total" data-testid="summary-total">${inr(s.total)}</span></div>`;
  }

  function rowHTML(i) {
    const warn = !i.available
      ? `<div class="stock-out">No longer available</div>`
      : i.quantity_exceeds_stock ? `<div class="stock-out">Only ${i.stock} in stock</div>` : "";
    return `
      <tr id="cart-row-${i.id}" data-testid="cart-row" data-item-id="${i.id}" data-product-id="${i.product_id}">
        <td><div class="cart-item-name"><img src="${esc(i.image_url)}" alt="" width="48" height="48">
          <div><a href="product.html?id=${i.product_id}" data-testid="cart-item-name">${esc(i.name)}</a>${warn}</div></div></td>
        <td class="num" data-testid="cart-item-price">${inr(i.unit_price)}</td>
        <td><label class="hidden" for="qty-${i.id}">Quantity for ${esc(i.name)}</label>
          <input type="number" class="cart-qty" id="qty-${i.id}" value="${i.quantity}" min="1" max="10" step="1"
                 data-testid="cart-item-quantity" data-item-id="${i.id}">
          <div class="field-error" data-testid="cart-item-error" id="qty-error-${i.id}" role="alert"></div></td>
        <td class="num" data-testid="cart-item-total">${inr(i.line_total)}</td>
        <td><button type="button" class="btn-link" data-remove="${i.id}" id="remove-${i.id}" data-testid="remove-item-button"
                    aria-label="Remove ${esc(i.name)}">Remove</button></td>
      </tr>`;
  }

  function render(cart) {
    refreshCartCount(cart.item_count);
    notices.innerHTML = cart.notices.map((n) =>
      `<div class="alert alert-warn" role="status" data-testid="cart-notice" data-code="${esc(n.code)}">${esc(n.message)}</div>`).join("");
    if (!cart.items.length) {
      content.innerHTML = `<div class="empty-state" id="empty-cart" data-testid="empty-cart">
        <h2>Your cart is empty</h2><p>Browse products and add something you like.</p>
        <a class="btn" href="products.html" id="continue-shopping" data-testid="continue-shopping">Continue shopping</a></div>`;
      return;
    }
    const s = cart.summary;
    const blocked = !s.meets_minimum_order || cart.items.some((i) => !i.available || i.quantity_exceeds_stock);
    content.innerHTML = `
      <div class="cart-layout">
        <div class="table-wrap">
          <table id="cart-table" data-testid="cart-table">
            <caption class="hidden">Items in your cart</caption>
            <thead><tr><th scope="col">Product</th><th scope="col" class="num">Price</th><th scope="col">Quantity</th>
              <th scope="col" class="num">Total</th><th scope="col"><span class="hidden">Actions</span></th></tr></thead>
            <tbody>${cart.items.map(rowHTML).join("")}</tbody>
          </table>
        </div>
        <aside class="summary-card" aria-labelledby="summary-heading">
          <h2 id="summary-heading">Order summary</h2>
          <form class="coupon-form" id="coupon-form" data-testid="coupon-form" novalidate>
            <label for="coupon-input" class="hidden">Coupon code</label>
            <input id="coupon-input" name="code" placeholder="Coupon code" maxlength="30" data-testid="coupon-input">
            <button type="submit" class="btn" id="apply-coupon-button" data-testid="apply-coupon-button">Apply</button>
          </form>
          <div class="field-error" id="coupon-error" data-error-for="code" data-testid="coupon-error" role="alert"></div>
          ${s.coupon_code ? `<button type="button" class="btn-link" id="remove-coupon-button" data-testid="remove-coupon-button">Remove coupon</button>` : ""}
          <div id="cart-summary" data-testid="cart-summary">${summaryHTML(s)}</div>
          ${!s.meets_minimum_order ? `<div class="alert alert-warn" id="minimum-order-message" data-testid="minimum-order-message">Minimum order subtotal is ${inr(s.minimum_order_subtotal)}.</div>` : ""}
          <a class="btn btn-block ${blocked ? "hidden" : ""}" href="checkout.html" id="checkout-button" data-testid="checkout-button">Proceed to checkout</a>
          <button type="button" class="btn btn-secondary btn-block" id="clear-cart-button" data-testid="clear-cart-button">Empty cart</button>
        </aside>
      </div>`;
  }

  async function load() {
    const r = await api("cart");
    if (r.ok) render(r.data);
    else content.innerHTML = `<div class="alert alert-error" role="alert">${esc(r.error.message)}</div>`;
  }

  content.addEventListener("change", async (e) => {
    const input = e.target.closest("[data-testid='cart-item-quantity']");
    if (!input) return;
    const id = input.dataset.itemId;
    const err = $(`#qty-error-${id}`);
    const raw = input.value.trim();
    if (!/^\d+$/.test(raw) || Number(raw) < 1 || Number(raw) > 10) {
      err.textContent = "Quantity must be a whole number from 1 to 10.";
      return;
    }
    input.disabled = true;
    const r = await api(`cart/items/${id}`, { method: "PUT", body: { quantity: Number(raw) } });
    if (r.ok) render(r.data);
    else { input.disabled = false; err.textContent = r.error.details?.[0]?.message || r.error.message; }
  });

  content.addEventListener("click", async (e) => {
    const remove = e.target.closest("[data-remove]");
    if (remove) {
      const r = await api(`cart/items/${remove.dataset.remove}`, { method: "DELETE" });
      if (r.ok) { render(r.data); toast("Item removed."); } else toast(r.error.message, "error");
    }
    if (e.target.id === "remove-coupon-button") {
      const r = await api("cart/coupon", { method: "DELETE" });
      if (r.ok) { render(r.data); toast("Coupon removed."); }
    }
    if (e.target.id === "clear-cart-button") {
      if (!(await confirmDialog("Remove all items from your cart?", "Empty cart", true))) return;
      const r = await api("cart", { method: "DELETE" });
      if (r.ok) { toast("Cart emptied."); load(); }
    }
  });

  content.addEventListener("submit", async (e) => {
    if (e.target.id !== "coupon-form") return;
    e.preventDefault();
    const code = e.target.code.value.trim();
    if (!code) { showFieldErrors(content, [{ field: "code", message: "Enter a coupon code." }]); return; }
    const r = await api("cart/coupon", { method: "POST", body: { code } });
    if (r.ok) { render(r.data); toast(`Coupon ${code.toUpperCase()} applied.`); }
    else showFieldErrors(content, r.error.details?.length ? r.error.details : [{ field: "code", message: r.error.message }]);
  });

  load();
})();
