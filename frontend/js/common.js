/* Shared helpers for every ShopQA page: API calls, session, header/footer, UI states. */
"use strict";

const ShopQA = (() => {
  const API = "api/v1/"; // pages live directly under /shopqa/, so this is relative to it
  let currentUser = null;

  // ---------------------------------------------------------------- utils
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const inr = (value) =>
    "₹" + Number(value || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const param = (name) => new URLSearchParams(location.search).get(name);
  const $ = (sel, root = document) => root.querySelector(sel);
  const label = (s) => String(s || "").replace(/_/g, " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());
  const date = (iso) =>
    new Date(iso).toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  const uuid = () =>
    (crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + Math.random().toString(36).slice(2));

  // ------------------------------------------------------------------ API
  let refreshing = null;
  async function refreshSession() {
    refreshing ??= fetch(API + "auth/refresh", { method: "POST", credentials: "same-origin" })
      .then((r) => r.ok)
      .finally(() => setTimeout(() => (refreshing = null), 0));
    return refreshing;
  }

  /** Returns {ok, status, data, error, pagination}. Never throws for HTTP errors. */
  async function api(path, { method = "GET", body, headers = {}, retry = true } = {}) {
    const opts = { method, credentials: "same-origin", headers: { Accept: "application/json", ...headers } };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch(API + path, opts);
    } catch {
      return { ok: false, status: 0, error: { code: "NETWORK_ERROR", message: "Network error. Check your connection and try again.", details: [] } };
    }
    if (res.status === 401 && retry && !path.startsWith("auth/")) {
      if (await refreshSession()) return api(path, { method, body, headers, retry: false });
    }
    if (res.status === 204) return { ok: true, status: 204 };
    let json = {};
    try { json = await res.json(); } catch { /* non-JSON body */ }
    if (res.ok) return { ok: true, status: res.status, data: json.data, pagination: json.pagination };
    return { ok: false, status: res.status, error: json.error || { code: "ERROR", message: "Something went wrong.", details: [] } };
  }

  // -------------------------------------------------------------- session
  async function loadSession() {
    const r = await api("auth/me");
    currentUser = r.ok ? r.data : null;
    renderAccount();
    if (currentUser) refreshCartCount();
    return currentUser;
  }

  async function requireLogin() {
    const user = await loadSession();
    if (!user) {
      location.href = "login.html?next=" + encodeURIComponent(location.pathname.split("/").pop() + location.search);
      return new Promise(() => {}); // stop the page while redirecting
    }
    return user;
  }

  async function refreshCartCount(count) {
    if (count === undefined) {
      const r = await api("cart");
      count = r.ok ? r.data.item_count : 0;
    }
    const badge = $("#cart-count");
    if (badge) {
      badge.textContent = count;
      badge.setAttribute("aria-label", `${count} items in cart`);
    }
  }

  // --------------------------------------------------------------- layout
  const NAV = [
    ["index.html", "Home", "nav-home"],
    ["products.html", "Products", "nav-products"],
    ["orders.html", "My Orders", "nav-orders"],
    ["qa-practice.html", "QA Practice", "nav-qa-practice"],
  ];

  function renderLayout() {
    const page = location.pathname.split("/").pop() || "index.html";
    const header = $("#site-header");
    if (header) {
      header.outerHTML = `
      <a class="skip-link" href="#main">Skip to content</a>
      <div class="edu-banner" id="edu-banner" data-testid="edu-banner" role="note">
        Educational practice store by Prashant Testing Academy — all products, orders and payments are fictional.
      </div>
      <header class="site-header">
        <div class="header-inner">
          <a class="brand" href="index.html" id="brand-link" data-testid="brand-link">Shop<span>QA</span></a>
          <nav class="main-nav" aria-label="Main">
            ${NAV.map(([href, text, id]) =>
              `<a href="${href}" id="${id}" data-testid="${id}"${href === page ? ' aria-current="page"' : ""}>${text}</a>`).join("")}
          </nav>
          <form class="search-form" id="header-search-form" role="search" action="products.html" data-testid="header-search-form">
            <label for="header-search-input" class="hidden">Search products</label>
            <input type="search" id="header-search-input" name="q" placeholder="Search products" aria-label="Search products"
                   data-testid="header-search-input" maxlength="100" value="${esc(page === "products.html" ? param("q") || "" : "")}">
            <button class="btn" type="submit" id="header-search-button" data-testid="header-search-button">Search</button>
          </form>
          <div class="header-actions">
            <a class="cart-link" href="cart.html" id="cart-link" data-testid="cart-link">
              Cart <span class="badge" id="cart-count" data-testid="cart-count" aria-label="0 items in cart">0</span></a>
            <div id="account-area" data-testid="account-area"></div>
          </div>
        </div>
      </header>`;
    }
    const footer = $("#site-footer");
    if (footer) {
      footer.outerHTML = `
      <footer class="site-footer" id="footer" data-testid="footer">
        <div class="footer-inner">
          <div><h3>ShopQA</h3><p>A practice e-commerce website for learning manual, API and automation testing.</p>
            <a href="https://www.prashantqa.com" id="footer-academy-link">Prashant Testing Academy</a></div>
          <div><h3>Policies</h3>
            <a href="policies.html#shipping" id="footer-shipping">Shipping policy</a>
            <a href="policies.html#returns" id="footer-returns">Returns &amp; refunds</a>
            <a href="policies.html#privacy" id="footer-privacy">Privacy</a>
            <a href="policies.html#terms" id="footer-terms">Terms of use</a></div>
          <div><h3>For testers</h3>
            <a href="docs" id="footer-api-docs">API documentation (Swagger)</a>
            <a href="qa-practice.html" id="footer-qa-practice">QA practice guide</a></div>
        </div>
      </footer>`;
    }
  }

  function renderAccount() {
    const area = $("#account-area");
    if (!area) return;
    if (currentUser) {
      area.innerHTML = `
        <a href="profile.html" id="account-link" data-testid="account-link">Hi, ${esc(currentUser.first_name)}</a>
        <button type="button" class="btn-link" id="logout-button" data-testid="logout-button">Log out</button>`;
      $("#logout-button").addEventListener("click", logout);
    } else {
      area.innerHTML = `
        <a href="login.html" id="login-link" data-testid="login-link">Log in</a> ·
        <a href="register.html" id="register-link" data-testid="register-link">Register</a>`;
    }
  }

  async function logout() {
    if (!(await confirmDialog("Do you want to log out?", "Log out"))) return;
    await api("auth/logout", { method: "POST" });
    location.href = "login.html?logged_out=1";
  }

  // ------------------------------------------------------------ UI states
  function toast(message, type = "info") {
    const el = document.createElement("div");
    el.className = "toast" + (type === "error" ? " toast-error" : "");
    el.id = "toast";
    el.dataset.testid = "toast";
    el.setAttribute("role", type === "error" ? "alert" : "status");
    el.textContent = message;
    document.querySelectorAll(".toast").forEach((t) => t.remove());
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 4000);
  }

  const loadingHTML = (text = "Loading…") =>
    `<div class="loading" data-testid="loading" role="status"><div class="spinner"></div>${esc(text)}</div>`;

  function showAlert(container, message, type = "error") {
    container.innerHTML = message
      ? `<div class="alert alert-${type}" role="${type === "error" ? "alert" : "status"}" data-testid="alert-${type}">${esc(message)}</div>`
      : "";
  }

  /** Puts server field errors under matching inputs (element with data-error-for="<field>"). */
  function showFieldErrors(form, details = []) {
    form.querySelectorAll("[data-error-for]").forEach((el) => (el.textContent = ""));
    form.querySelectorAll("[aria-invalid]").forEach((el) => el.removeAttribute("aria-invalid"));
    let unmatched = [];
    for (const d of details) {
      const slot = form.querySelector(`[data-error-for="${CSS.escape(d.field)}"]`);
      if (slot) {
        slot.textContent = d.message;
        const input = form.querySelector(`[name="${CSS.escape(d.field)}"]`);
        if (input) input.setAttribute("aria-invalid", "true");
      } else unmatched.push(d.message);
    }
    return unmatched;
  }

  function confirmDialog(message, confirmText = "Confirm", danger = false) {
    return new Promise((resolve) => {
      const dlg = document.createElement("dialog");
      dlg.id = "confirm-dialog";
      dlg.dataset.testid = "confirm-dialog";
      dlg.setAttribute("aria-labelledby", "confirm-dialog-message");
      dlg.innerHTML = `
        <p id="confirm-dialog-message">${esc(message)}</p>
        <div class="dialog-actions">
          <button type="button" class="btn btn-secondary" id="confirm-dialog-cancel" data-testid="confirm-dialog-cancel">Cancel</button>
          <button type="button" class="btn ${danger ? "btn-danger" : ""}" id="confirm-dialog-ok" data-testid="confirm-dialog-ok">${esc(confirmText)}</button>
        </div>`;
      document.body.appendChild(dlg);
      const done = (value) => { dlg.close(); dlg.remove(); resolve(value); };
      dlg.querySelector("#confirm-dialog-cancel").addEventListener("click", () => done(false));
      dlg.querySelector("#confirm-dialog-ok").addEventListener("click", () => done(true));
      dlg.addEventListener("cancel", (e) => { e.preventDefault(); done(false); });
      dlg.showModal();
      dlg.querySelector("#confirm-dialog-ok").focus();
    });
  }

  // -------------------------------------------------------------- products
  function stockHTML(p) {
    if (p.stock <= 0) return `<span class="stock-out" data-testid="stock-status">Out of stock</span>`;
    if (p.stock <= 5) return `<span class="stock-low" data-testid="stock-status">Only ${p.stock} left</span>`;
    return `<span class="stock-in" data-testid="stock-status">In stock</span>`;
  }

  function priceHTML(p) {
    return `<div><span class="price" data-testid="product-price">${inr(p.effective_price)}</span>${
      p.discount_percent > 0
        ? `<span class="price-original" data-testid="product-original-price">${inr(p.original_price)}</span>
           <span class="discount" data-testid="product-discount">${p.discount_percent}% off</span>`
        : ""}</div>`;
  }

  function productCard(p) {
    return `
      <article class="product-card" id="product-card-${p.id}" data-testid="product-card" data-product-id="${p.id}" data-sku="${esc(p.sku)}">
        <img src="${esc(p.image_url)}" alt="${esc(p.category.name)} product image" width="200" height="140" loading="lazy">
        <span class="muted" data-testid="product-category">${esc(p.category.name)}</span>
        <h3><a href="product.html?id=${p.id}" id="product-link-${p.id}" data-testid="product-name">${esc(p.name)}</a></h3>
        ${priceHTML(p)}
        <div><span class="rating" data-testid="product-rating" aria-label="Rating ${p.rating} out of 5">★ ${Number(p.rating).toFixed(1)}</span> · ${stockHTML(p)}</div>
        <div class="actions">
          <a class="btn btn-secondary" href="product.html?id=${p.id}" id="view-details-${p.id}" data-testid="view-details-button">Details</a>
          <button type="button" class="btn" id="add-to-cart-${p.id}" data-testid="add-to-cart-button"
                  data-product-id="${p.id}" ${p.stock <= 0 ? "disabled" : ""}>${p.stock <= 0 ? "Sold out" : "Add to cart"}</button>
        </div>
      </article>`;
  }

  async function addToCart(productId, quantity = 1) {
    if (!currentUser) {
      toast("Please log in to add items to your cart.");
      setTimeout(() => (location.href = "login.html?next=" + encodeURIComponent(location.pathname.split("/").pop() + location.search)), 900);
      return null;
    }
    const r = await api("cart/items", { method: "POST", body: { product_id: productId, quantity } });
    if (r.ok) {
      toast("Added to cart.");
      refreshCartCount(r.data.item_count);
    } else {
      toast(r.error.details?.[0]?.message || r.error.message, "error");
    }
    return r;
  }

  function wireAddToCart(root) {
    root.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-testid='add-to-cart-button']");
      if (!btn || btn.disabled) return;
      btn.disabled = true;
      addToCart(Number(btn.dataset.productId)).finally(() => (btn.disabled = false));
    });
  }

  function statusHTML(status, testid = "order-status") {
    return `<span class="status status-${esc(status)}" data-testid="${testid}">${esc(label(status))}</span>`;
  }

  renderLayout();

  return {
    api, esc, inr, param, $, label, date, uuid, loadSession, requireLogin, refreshCartCount, toast, loadingHTML,
    showAlert, showFieldErrors, confirmDialog, productCard, priceHTML, stockHTML, addToCart, wireAddToCart, statusHTML,
    get user() { return currentUser; },
  };
})();
