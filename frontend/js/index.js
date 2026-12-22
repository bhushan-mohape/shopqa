"use strict";
(async () => {
  const { api, esc, $, productCard, loadingHTML, wireAddToCart } = ShopQA;
  ShopQA.loadSession();
  const featured = $("#featured-products");
  const discounted = $("#discounted-products");
  featured.innerHTML = discounted.innerHTML = loadingHTML();
  wireAddToCart(document.querySelector("main"));

  const [cats, top, all] = await Promise.all([
    api("categories"),
    api("products?sort=rating_desc&in_stock=true&size=4"),
    api("products?sort=price_desc&size=50"),
  ]);
  $("#category-tiles").innerHTML = cats.ok
    ? cats.data.map((c) => `
        <a class="category-tile" href="products.html?category=${esc(c.slug)}" id="category-${esc(c.slug)}" data-testid="category-tile">
          <img src="assets/img/${esc(c.slug)}.svg" alt="" width="40" height="40">${esc(c.name)}</a>`).join("")
    : `<p class="alert alert-error">Could not load categories.</p>`;
  featured.innerHTML = top.ok ? top.data.map(productCard).join("") : `<p class="alert alert-error">Could not load products.</p>`;
  const deals = all.ok ? all.data.filter((p) => p.discount_percent >= 25 && p.stock > 0).slice(0, 4) : [];
  discounted.innerHTML = deals.length ? deals.map(productCard).join("") : `<p class="muted">No deals right now.</p>`;
})();
