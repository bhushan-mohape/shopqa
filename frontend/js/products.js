"use strict";
(async () => {
  const { api, esc, $, param, productCard, loadingHTML, wireAddToCart, showFieldErrors } = ShopQA;
  ShopQA.loadSession();
  const form = $("#filter-form");
  const list = $("#product-list");
  const sortSelect = $("#sort-select");
  const sizeSelect = $("#page-size-select");
  wireAddToCart(list);

  const cats = await api("categories");
  if (cats.ok) {
    $("#filter-category").insertAdjacentHTML("beforeend",
      cats.data.map((c) => `<option value="${esc(c.slug)}">${esc(c.name)}</option>`).join(""));
  }

  // The URL is the source of truth, so filtered views can be bookmarked and tested directly.
  function stateFromURL() {
    const p = new URLSearchParams(location.search);
    form.category.value = p.get("category") || "";
    form.min_price.value = p.get("min_price") || "";
    form.max_price.value = p.get("max_price") || "";
    form.querySelector(`input[name="min_rating"][value="${CSS.escape(p.get("min_rating") || "")}"]`)?.click();
    form.in_stock.checked = p.get("in_stock") === "true";
    sortSelect.value = p.get("sort") || "newest";
    sizeSelect.value = p.get("size") || "10";
    return p;
  }

  function go(page = 1) {
    const p = new URLSearchParams();
    const q = param("q");
    if (q) p.set("q", q);
    if (form.category.value) p.set("category", form.category.value);
    if (form.min_price.value) p.set("min_price", form.min_price.value);
    if (form.max_price.value) p.set("max_price", form.max_price.value);
    const rating = form.querySelector('input[name="min_rating"]:checked').value;
    if (rating) p.set("min_rating", rating);
    if (form.in_stock.checked) p.set("in_stock", "true");
    if (sortSelect.value !== "newest") p.set("sort", sortSelect.value);
    if (sizeSelect.value !== "10") p.set("size", sizeSelect.value);
    if (page > 1) p.set("page", page);
    history.pushState(null, "", "products.html" + (p.toString() ? "?" + p : ""));
    load();
  }

  async function load() {
    const p = stateFromURL();
    showFieldErrors(form, []);
    const min = form.min_price.value, max = form.max_price.value;
    if (min && max && Number(min) > Number(max)) {
      showFieldErrors(form, [{ field: "min_price", message: "Minimum price cannot be greater than maximum price." }]);
      list.innerHTML = "";
      $("#pagination").innerHTML = "";
      return;
    }
    list.innerHTML = loadingHTML("Loading products…");
    const r = await api("products?" + p.toString());
    if (!r.ok) {
      const unmatched = showFieldErrors(form, r.error.details);
      list.innerHTML = `<div class="alert alert-error" role="alert">${esc(unmatched[0] || r.error.message)}</div>`;
      $("#pagination").innerHTML = "";
      return;
    }
    const { total_records, page, total_pages, size } = r.pagination;
    const q = p.get("q");
    $("#products-heading").textContent = q ? `Results for “${q}”` : "Products";
    $("#result-summary").textContent = total_records
      ? `Showing ${(page - 1) * size + 1}–${(page - 1) * size + r.data.length} of ${total_records} products`
      : "";
    list.innerHTML = r.data.length
      ? r.data.map(productCard).join("")
      : `<div class="empty-state" id="no-results" data-testid="no-results"><h2>No products found</h2>
           <p>Try a different search term or clear the filters.</p></div>`;
    renderPagination(page, total_pages);
  }

  function renderPagination(page, totalPages) {
    const nav = $("#pagination");
    if (totalPages <= 1) { nav.innerHTML = ""; return; }
    let html = `<button type="button" class="btn btn-secondary" data-page="${page - 1}" id="prev-page" data-testid="prev-page" ${page <= 1 ? "disabled" : ""}>Previous</button>`;
    for (let i = 1; i <= totalPages; i++) {
      html += `<button type="button" class="btn ${i === page ? "" : "btn-secondary"}" data-page="${i}" id="page-${i}" data-testid="page-button" ${i === page ? 'aria-current="page"' : ""}>${i}</button>`;
    }
    html += `<button type="button" class="btn btn-secondary" data-page="${page + 1}" id="next-page" data-testid="next-page" ${page >= totalPages ? "disabled" : ""}>Next</button>`;
    html += `<span class="muted" id="page-indicator" data-testid="page-indicator">Page ${page} of ${totalPages}</span>`;
    nav.innerHTML = html;
  }

  $("#pagination").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-page]");
    if (b && !b.disabled) { go(Number(b.dataset.page)); window.scrollTo(0, 0); }
  });
  form.addEventListener("submit", (e) => { e.preventDefault(); go(1); });
  $("#clear-filters-button").addEventListener("click", () => { form.reset(); sortSelect.value = "newest"; go(1); });
  sortSelect.addEventListener("change", () => go(1));
  sizeSelect.addEventListener("change", () => go(1));
  window.addEventListener("popstate", load);
  load();
})();
