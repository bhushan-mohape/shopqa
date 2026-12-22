# ShopQA

A practice e-commerce website by **Prashant Testing Academy** for learning manual, API, database and
automation testing. Every product, order and payment is fictional.

Planned public address: `https://www.prashantqa.com/shopqa` (served from its own project and forwarded
by the academy site, so the academy site itself is untouched).

## Run it on your computer

Needs Python 3.12 or 3.13.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
python -m scripts.setup_db         # create tables + sample data  (add --reset to start over)
uvicorn app.main:app --reload --port 8000
```

| What | URL |
|---|---|
| Store | http://localhost:8000/shopqa/ |
| Swagger UI | http://localhost:8000/shopqa/docs |
| ReDoc | http://localhost:8000/shopqa/redoc |
| Health / readiness | http://localhost:8000/shopqa/health · /shopqa/ready |

### Demo accounts (local only — never created in production)

| Role | Email | Password |
|---|---|---|
| Customer | customer1@example.com … customer10@example.com | `Shopqa@123` |
| QA user | qa@example.com | `Qauser@123` |
| Admin | admin@example.com | `Admin@12345` |

For the hosted site, create the admin with `python -m scripts.create_admin <email>` (asks for a password).

## Run the tests

```bash
python -m pytest
```

Each test gets a fresh SQLite database; no network or paid service is used.

## What's in Release 1.0

- Register / login / logout with JWT access + refresh tokens (HttpOnly cookies for the browser, Bearer tokens for API clients), refresh-token rotation and revocation, DB-backed login rate limiting.
- Catalog: 31 products (30 active) in 5 categories, search, combined filters, 5 sort orders, pagination.
- Cart with quantity rules, coupons (SAVE10, FLAT200, FREESHIP, EXPIRED10, WELCOME5), tax, shipping.
- Checkout with simulated Card / UPI / Cash-on-delivery: success, declined, timeout, unavailable.
- Orders: idempotent creation, atomic stock decrement (no overselling), history with status filter, details, cancellation with stock restore, HTML invoice download.
- Basic admin API: product create/update/deactivate, list orders, move orders through statuses.
- Address book (India only, mobile and PIN validation, address snapshot on orders).
- Consistent error format with correlation IDs, structured JSON logs, security headers.
- Seed data: 10 customers, 20 historical orders in every status, failed payment attempts.

### Not built yet (later releases)

Returns and refunds workflow (policy shown, but online returns are labelled unavailable), admin web pages,
QA sandbox with controlled defects, chatbot/RAG, Postman collection, requirement documents, SQL practice
pack. See the client's release plan (1.1–1.5).

## Business rules (summary)

| Rule | Value |
|---|---|
| Quantity per item | whole number 1–10, never above stock |
| Minimum order | ₹200 subtotal before coupon |
| Shipping | ₹99; free if subtotal after coupon ≥ ₹999 or FREESHIP |
| Tax | fictional 18% on subtotal after coupon, calculated once on the order total |
| Rounding | 2 decimals, half-up |
| Worked example | ₹1,500 + SAVE10 → −₹150, tax ₹243, shipping ₹0, total ₹1,593 |

## Project layout

```
app/            FastAPI backend (config, models, schemas, routes/, services/, security, seed)
frontend/       HTML/CSS/vanilla JS pages (stable ids and data-testid attributes)
migrations/     Alembic migrations
scripts/        setup_db, create_admin, make_images
tests/          Pytest unit + API tests
index.py        Entry point for Vercel's Python runtime
```

## Configuration

See `.env.example`. In production (`APP_ENV=production`) the app refuses to start without a strong
`SECRET_KEY`, a PostgreSQL `DATABASE_URL` and `COOKIE_SECURE=true`.
