"""API tests: catalog listing, search, filters, sorting, pagination, admin writes (spec §7)."""

from tests.conftest import API, product_id


def get(client, query=""):
    return client.get(f"{API}/products{query}")


def test_default_pagination(anon):
    r = get(anon)
    assert r.status_code == 200
    assert r.json()["pagination"] == {"page": 1, "size": 10, "total_records": 30, "total_pages": 3}
    assert len(r.json()["data"]) == 10


def test_inactive_product_hidden_and_404(anon):
    skus = {p["sku"] for p in get(anon, "?size=50").json()["data"]}
    assert "SF-006" not in skus
    assert anon.get(f"{API}/products/{product_id('SF-006')}").status_code == 404
    assert anon.get(f"{API}/products/99999").status_code == 404


def test_search_case_insensitive_trimmed_partial(anon):
    names = [p["name"] for p in get(anon, "?q=%20%20SELENIUM%20").json()["data"]]
    assert names == ["Selenium WebDriver Guide"]
    assert get(anon, "?q=sonique").json()["pagination"]["total_records"] == 2  # brand
    assert get(anon, "?q=kitchen").json()["pagination"]["total_records"] == 6  # category name
    empty = get(anon, "?q=zzzz-nothing")
    assert empty.status_code == 200 and empty.json()["data"] == []


def test_combined_filters(anon):
    data = get(anon, "?category=books&min_price=500&max_price=1500&in_stock=true&size=50").json()["data"]
    assert data and all(p["category"]["slug"] == "books" and 500 <= p["effective_price"] <= 1500 and p["stock"] > 0
                        for p in data)
    assert "BK-002" not in {p["sku"] for p in data}  # out of stock


def test_invalid_price_range_rejected(anon):
    r = get(anon, "?min_price=900&max_price=100")
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_PRICE_RANGE"


def test_invalid_pagination_rejected(anon):
    for q in ("?page=0", "?size=0", "?size=51", "?page=abc", "?sort=cheapest"):
        assert get(anon, q).status_code == 422, q


def test_sorting_is_deterministic(anon):
    prices = [p["effective_price"] for p in get(anon, "?sort=price_asc&size=50").json()["data"]]
    assert prices == sorted(prices)
    ratings = get(anon, "?sort=rating_desc&size=50").json()["data"]
    for a, b in zip(ratings, ratings[1:]):
        assert (a["rating"], -a["id"]) >= (b["rating"], -b["id"])  # ties broken by id
    names = [p["name"].lower() for p in get(anon, "?sort=name_asc&size=50").json()["data"]]
    assert names == sorted(names)


def test_admin_product_crud(admin, anon):
    body = {"sku": "EL-100", "name": "Test Gadget", "category_id": 1, "brand": "QA", "original_price": "999.99",
            "discount_percent": 15, "stock": 3}
    r = admin.post(f"{API}/products", json=body)
    assert r.status_code == 201
    created = r.json()["data"]
    assert created["effective_price"] == 849.99
    assert admin.post(f"{API}/products", json=body).status_code == 409  # duplicate SKU
    assert admin.delete(f"{API}/products/{created['id']}").status_code == 204
    assert anon.get(f"{API}/products/{created['id']}").status_code == 404
