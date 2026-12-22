"use strict";
(async () => {
  const { api, esc, $, param, priceHTML, stockHTML, loadingHTML, addToCart, showAlert } = ShopQA;
  ShopQA.loadSession();
  const box = $("#product-detail");
  const id = Number(param("id"));
  box.innerHTML = loadingHTML();
  const r = Number.isInteger(id) && id > 0 ? await api(`products/${id}`) : { ok: false, status: 404 };
  if (!r.ok) {
    box.innerHTML = `<div class="empty-state" id="product-not-found" data-testid="product-not-found">
      <h1>Product not found</h1><p>This product doesn't exist or is no longer available.</p>
      <a class="btn" href="products.html">Browse products</a></div>`;
    return;
  }
  const p = r.data;
  document.title = `${p.name} — ShopQA`;
  const max = Math.min(10, p.stock);
  box.innerHTML = `
    <article class="detail" data-product-id="${p.id}">
      <img src="${esc(p.image_url)}" alt="${esc(p.category.name)} product image" width="400" height="360">
      <div>
        <span class="muted" id="product-category" data-testid="product-category">${esc(p.category.name)} · ${esc(p.brand)}</span>
        <h1 id="product-name" data-testid="product-name">${esc(p.name)}</h1>
        ${priceHTML(p)}
        <p><span class="rating" id="product-rating" data-testid="product-rating">★ ${Number(p.rating).toFixed(1)} / 5</span> · ${stockHTML(p)}</p>
        <p id="product-description" data-testid="product-description">${esc(p.description)}</p>
        <p class="muted">SKU: <span id="product-sku" data-testid="product-sku">${esc(p.sku)}</span></p>
        <p id="product-returnable" data-testid="product-returnable">${p.is_returnable
          ? `<span class="tag">Returnable within 7 days of delivery</span>`
          : `<span class="tag tag-warn">Not returnable</span>`}</p>
        <div id="detail-alert" aria-live="polite"></div>
        <div class="qty-row">
          <div>
            <label for="quantity-input">Quantity</label>
            <input type="number" id="quantity-input" name="quantity" value="1" min="1" max="${max || 1}" step="1"
                   data-testid="quantity-input" ${p.stock <= 0 ? "disabled" : ""} aria-describedby="quantity-help">
          </div>
          <button type="button" class="btn" id="add-to-cart-button" data-testid="add-to-cart-button" ${p.stock <= 0 ? "disabled" : ""}>
            ${p.stock <= 0 ? "Out of stock" : "Add to cart"}</button>
        </div>
        <small class="muted" id="quantity-help">Whole numbers from 1 to 10${p.stock > 0 && p.stock < 10 ? `, maximum ${p.stock} for this item` : ""}.</small>
        <div class="field-error" id="quantity-error" data-testid="quantity-error" role="alert"></div>
      </div>
    </article>`;

  $("#add-to-cart-button")?.addEventListener("click", async (e) => {
    const raw = $("#quantity-input").value.trim();
    const err = $("#quantity-error");
    err.textContent = "";
    if (!/^\d+$/.test(raw)) { err.textContent = "Quantity must be a whole number from 1 to 10."; return; }
    const qty = Number(raw);
    if (qty < 1 || qty > 10) { err.textContent = "Quantity must be between 1 and 10."; return; }
    e.target.disabled = true;
    const res = await addToCart(p.id, qty);
    e.target.disabled = false;
    if (res && !res.ok) err.textContent = res.error.details?.[0]?.message || res.error.message;
    if (res && res.ok) showAlert($("#detail-alert"), `${qty} × ${p.name} added to your cart.`, "success");
  });
})();
