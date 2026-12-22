"use strict";
(async () => {
  const { api, esc, inr, $, param, date, loadingHTML, statusHTML, label } = ShopQA;
  await ShopQA.requireLogin();
  const content = $("#orders-content");
  const filter = $("#order-status-filter");
  filter.value = param("status") || "";

  async function load(page = Number(param("page")) || 1) {
    content.innerHTML = loadingHTML("Loading your orders…");
    const qs = new URLSearchParams({ page, size: 10 });
    if (filter.value) qs.set("status", filter.value);
    const r = await api("orders?" + qs);
    if (!r.ok) { content.innerHTML = `<div class="alert alert-error" role="alert">${esc(r.error.message)}</div>`; return; }
    if (!r.data.length) {
      content.innerHTML = `<div class="empty-state" id="no-orders" data-testid="no-orders"><h2>No orders found</h2>
        <p>${filter.value ? "No orders with this status." : "You haven't placed any orders yet."}</p>
        <a class="btn" href="products.html">Start shopping</a></div>`;
      $("#orders-pagination").innerHTML = "";
      return;
    }
    content.innerHTML = `
      <div class="table-wrap"><table id="orders-table" data-testid="orders-table">
        <caption class="hidden">Your orders</caption>
        <thead><tr><th scope="col">Order</th><th scope="col">Date</th><th scope="col" class="num">Amount</th>
          <th scope="col">Payment</th><th scope="col">Status</th><th scope="col"><span class="hidden">Actions</span></th></tr></thead>
        <tbody>${r.data.map((o) => `
          <tr data-testid="order-row" data-order-id="${o.id}" id="order-row-${o.id}">
            <td data-testid="order-reference">${esc(o.reference)}</td>
            <td data-testid="order-date">${esc(date(o.created_at))}</td>
            <td class="num" data-testid="order-total">${inr(o.total)}</td>
            <td data-testid="order-payment">${esc(o.payment_method)} · ${esc(label(o.payment_status))}</td>
            <td>${statusHTML(o.status)}</td>
            <td><a href="order.html?id=${o.id}" id="view-order-${o.id}" data-testid="view-order-button">View</a></td>
          </tr>`).join("")}</tbody></table></div>`;
    const { page: cur, total_pages } = r.pagination;
    $("#orders-pagination").innerHTML = total_pages > 1 ? `
      <button type="button" class="btn btn-secondary" id="orders-prev" data-page="${cur - 1}" ${cur <= 1 ? "disabled" : ""}>Previous</button>
      <span data-testid="orders-page-indicator">Page ${cur} of ${total_pages}</span>
      <button type="button" class="btn btn-secondary" id="orders-next" data-page="${cur + 1}" ${cur >= total_pages ? "disabled" : ""}>Next</button>` : "";
  }

  $("#orders-pagination").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-page]");
    if (b && !b.disabled) load(Number(b.dataset.page));
  });
  filter.addEventListener("change", () => {
    history.replaceState(null, "", "orders.html" + (filter.value ? "?status=" + filter.value : ""));
    load(1);
  });
  load();
})();
