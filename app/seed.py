"""Deterministic seed data. Running it twice changes nothing (it skips if data exists).

Catalog prices deliberately sit on rule boundaries so students can test them:
  ₹199 / ₹199.20 (just under the ₹200 minimum order), ₹201 (just over),
  ₹499 / ₹500 (FREESHIP minimum), ₹999 (free-shipping threshold), ₹1,000 (SAVE10 minimum),
  ₹1,500 (FLAT200 minimum), stock 0 / 1 / 10, discount 0% and 70% (maximum seeded).
"""

import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    Address,
    Category,
    Coupon,
    Order,
    OrderItem,
    OrderStatusHistory,
    Payment,
    Product,
    Role,
    User,
)
from app.security import hash_password
from app.services import pricing

DEMO_CUSTOMER_PASSWORD = "Shopqa@123"  # local/demo only; never seeded in production
DEMO_ADMIN_PASSWORD = "Admin@12345"
DEMO_QA_PASSWORD = "Qauser@123"

CATEGORIES = [
    ("Electronics", "electronics"),
    ("Clothing", "clothing"),
    ("Books", "books"),
    ("Home & Kitchen", "home-kitchen"),
    ("Sports & Fitness", "sports-fitness"),
]

# sku, name, brand, category slug, price, discount %, stock, rating, returnable, active, description
PRODUCTS = [
    ("EL-001", "Wireless Earbuds Pro", "Sonique", "electronics", "1999.00", 10, 25, "4.3", True, True,
     "True wireless earbuds with 24-hour battery case and touch controls."),
    ("EL-002", "Smartwatch Active 2", "Pulsar", "electronics", "4999.00", 20, 10, "4.5", True, True,
     "Fitness smartwatch with heart-rate tracking, GPS and 7-day battery."),
    ("EL-003", "Bluetooth Party Speaker", "Sonique", "electronics", "1499.00", 0, 0, "4.1", True, True,
     "Portable waterproof speaker with deep bass. Currently out of stock."),
    ("EL-004", "USB-C Fast Charger 30W", "VoltEdge", "electronics", "999.00", 0, 50, "4.0", True, True,
     "Compact 30W USB-C power adapter for phones and tablets."),
    ("EL-005", "Aluminium Laptop Stand", "DeskMate", "electronics", "1200.00", 25, 1, "4.6", True, True,
     "Adjustable ergonomic laptop stand. Only one left."),
    ("EL-006", "Mechanical Keyboard TKL", "KeyForge", "electronics", "3500.00", 15, 12, "4.7", True, True,
     "Tenkeyless mechanical keyboard with hot-swappable switches."),
    ("CL-001", "Cotton Crew T-Shirt", "UrbanThread", "clothing", "499.00", 0, 40, "4.2", True, True,
     "Soft 100% cotton crew-neck t-shirt."),
    ("CL-002", "Slim Fit Denim Jeans", "UrbanThread", "clothing", "1599.00", 30, 20, "4.0", True, True,
     "Stretchable slim fit jeans in indigo wash."),
    ("CL-003", "Lightweight Running Shoes", "StrideX", "clothing", "2999.00", 40, 8, "4.4", True, True,
     "Breathable mesh running shoes with cushioned sole."),
    ("CL-004", "Puffer Winter Jacket", "NorthPeak", "clothing", "4500.00", 70, 5, "4.3", True, True,
     "Insulated water-resistant jacket. Season-end 70% discount."),
    ("CL-005", "Ankle Socks (Pack of 3)", "UrbanThread", "clothing", "199.00", 0, 100, "3.9", False, True,
     "Cotton ankle socks. Not returnable for hygiene reasons."),
    ("CL-006", "Formal Oxford Shirt", "Tailorly", "clothing", "1000.00", 0, 15, "4.1", True, True,
     "Crisp cotton Oxford shirt for office wear."),
    ("BK-001", "Python Testing Handbook", "QA Press", "books", "650.00", 10, 30, "4.8", True, True,
     "Practical guide to Pytest, fixtures and test design."),
    ("BK-002", "Selenium WebDriver Guide", "QA Press", "books", "800.00", 0, 0, "4.6", True, True,
     "Hands-on Selenium with Python. Currently out of stock."),
    ("BK-003", "API Testing Basics", "QA Press", "books", "450.00", 5, 22, "4.4", True, True,
     "Learn REST, Postman and status codes step by step."),
    ("BK-004", "SQL for Testers", "DataLeaf", "books", "500.00", 0, 10, "4.5", True, True,
     "Write SELECT, JOIN and GROUP BY queries to validate data."),
    ("BK-005", "Agile QA Playbook", "DataLeaf", "books", "1500.00", 0, 7, "4.2", True, True,
     "Testing in Scrum teams: stories, criteria and regression."),
    ("BK-006", "Readable Code Practices", "CodeCraft", "books", "1499.00", 33, 14, "4.7", True, True,
     "Habits for writing code that is easy to read and test."),
    ("HK-001", "Non-stick Frying Pan 26cm", "CookWell", "home-kitchen", "1299.00", 20, 18, "4.1", True, True,
     "Granite-coated non-stick pan, induction compatible."),
    ("HK-002", "Electric Kettle 1.5L", "CookWell", "home-kitchen", "1100.00", 9, 16, "4.0", True, True,
     "Stainless steel kettle with auto shut-off."),
    ("HK-003", "Chef Knife Set (5 pcs)", "EdgeMaster", "home-kitchen", "2499.00", 0, 9, "4.5", False, True,
     "Forged steel knives with block. Not returnable for safety reasons."),
    ("HK-004", "Steel Water Bottle 1L", "HydroPure", "home-kitchen", "350.00", 0, 60, "4.3", True, True,
     "Double-wall insulated bottle keeps drinks cold for 24 hours."),
    ("HK-005", "Ceramic Coffee Mug Set", "CookWell", "home-kitchen", "201.00", 0, 35, "3.8", True, True,
     "Set of two 300ml ceramic mugs."),
    ("HK-006", "Digital Air Fryer 4L", "CrispIt", "home-kitchen", "6999.00", 35, 1, "4.6", True, True,
     "Oil-free air fryer with 8 presets. Only one left."),
    ("SF-001", "Anti-slip Yoga Mat", "FlexFit", "sports-fitness", "899.00", 10, 27, "4.4", True, True,
     "6mm thick TPE yoga mat with carry strap."),
    ("SF-002", "Adjustable Dumbbell Set", "IronCore", "sports-fitness", "2200.00", 0, 0, "4.5", True, True,
     "Pair of adjustable dumbbells up to 10kg each. Currently out of stock."),
    ("SF-003", "Speed Skipping Rope", "FlexFit", "sports-fitness", "249.00", 20, 45, "4.0", True, True,
     "Ball-bearing skipping rope with adjustable cable."),
    ("SF-004", "English Willow Cricket Bat", "BoundaryPro", "sports-fitness", "3200.00", 15, 6, "4.7", True, True,
     "Grade 3 English willow bat, short handle."),
    ("SF-005", "Training Football Size 5", "BoundaryPro", "sports-fitness", "799.00", 0, 10, "4.2", True, True,
     "Machine-stitched football for training."),
    ("SF-006", "Fitness Band Lite", "Pulsar", "sports-fitness", "1666.00", 25, 11, "4.1", True, False,
     "Discontinued: inactive product, cannot be bought."),
    ("SF-007", "Protein Shaker Bottle", "IronCore", "sports-fitness", "300.00", 0, 33, "4.0", True, True,
     "Leak-proof 700ml shaker with mixing ball."),
]

COUPONS = [
    ("SAVE10", "PERCENT", "10", "1000", "500", None, True, "10% off (max ₹500) on orders of ₹1,000 or more"),
    ("FLAT200", "FLAT", "200", "1500", None, None, True, "₹200 off on orders of ₹1,500 or more"),
    ("FREESHIP", "FREESHIP", "0", "500", None, None, True, "Free shipping on orders of ₹500 or more"),
    ("EXPIRED10", "PERCENT", "10", "0", None, datetime(2025, 12, 31, tzinfo=UTC), True, "Expired coupon"),
    ("WELCOME5", "PERCENT", "5", "0", "100", None, False, "Inactive coupon"),
]

CUSTOMERS = [
    ("Aarav", "Sharma", "Mumbai", "Maharashtra", "400001"),
    ("Diya", "Patel", "Ahmedabad", "Gujarat", "380001"),
    ("Vihaan", "Reddy", "Hyderabad", "Telangana", "500001"),
    ("Ananya", "Iyer", "Chennai", "Tamil Nadu", "600001"),
    ("Kabir", "Singh", "New Delhi", "Delhi", "110001"),
    ("Isha", "Nair", "Kochi", "Kerala", "682001"),
    ("Arjun", "Deshmukh", "Pune", "Maharashtra", "411001"),
    ("Meera", "Joshi", "Jaipur", "Rajasthan", "302001"),
    ("Rohan", "Das", "Kolkata", "West Bengal", "700001"),
    ("Sara", "Khan", "Bengaluru", "Karnataka", "560001"),
]

# Final status, payment method — 20 historical orders in varied states.
HISTORY = [
    ("DELIVERED", "CARD"), ("DELIVERED", "UPI"), ("DELIVERED", "COD"), ("DELIVERED", "CARD"),
    ("DELIVERED", "UPI"), ("DELIVERED", "COD"), ("SHIPPED", "CARD"), ("SHIPPED", "COD"),
    ("SHIPPED", "UPI"), ("CONFIRMED", "CARD"), ("CONFIRMED", "COD"), ("CONFIRMED", "UPI"),
    ("CONFIRMED", "CARD"), ("CONFIRMED", "COD"), ("CANCELLED", "CARD"), ("CANCELLED", "COD"),
    ("CANCELLED", "UPI"), ("RETURN_REQUESTED", "CARD"), ("RETURNED", "UPI"), ("PENDING", "COD"),
]
PATHS = {
    "CONFIRMED": ["CONFIRMED"],
    "SHIPPED": ["CONFIRMED", "SHIPPED"],
    "DELIVERED": ["CONFIRMED", "SHIPPED", "DELIVERED"],
    "CANCELLED": ["CONFIRMED", "CANCELLED"],
    "RETURN_REQUESTED": ["CONFIRMED", "SHIPPED", "DELIVERED", "RETURN_REQUESTED"],
    "RETURNED": ["CONFIRMED", "SHIPPED", "DELIVERED", "RETURN_REQUESTED", "RETURNED"],
    "PENDING": ["PENDING"],
}

CATALOG_START = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
ORDERS_START = datetime(2026, 9, 1, 10, 0, tzinfo=UTC)


def seed_roles(db: Session) -> dict[str, Role]:
    roles = {r.name: r for r in db.scalars(select(Role)).all()}
    for name in ("customer", "qa", "admin"):
        if name not in roles:
            roles[name] = Role(name=name)
            db.add(roles[name])
    db.flush()
    return roles


def seed_catalog(db: Session) -> None:
    if db.scalar(select(Category.id).limit(1)):
        return
    base = get_settings().base_path
    cats = {}
    for name, slug in CATEGORIES:
        cats[slug] = Category(name=name, slug=slug, created_at=CATALOG_START, updated_at=CATALOG_START)
        db.add(cats[slug])
    db.flush()
    for i, (sku, name, brand, slug, price, disc, stock, rating, returnable, active, desc) in enumerate(PRODUCTS):
        created = CATALOG_START + timedelta(days=i)
        db.add(Product(
            sku=sku, name=name, brand=brand, category_id=cats[slug].id, description=desc,
            original_price=Decimal(price), discount_percent=disc,
            effective_price=pricing.effective_price(Decimal(price), disc),
            stock=stock, rating=Decimal(rating), image_url=f"{base}/assets/img/{slug}.svg",
            is_returnable=returnable, is_active=active, created_at=created, updated_at=created,
        ))
    for code, kind, value, minimum, cap, expires, active, desc in COUPONS:
        db.add(Coupon(code=code, kind=kind, value=Decimal(value), min_subtotal=Decimal(minimum),
                      max_discount=Decimal(cap) if cap else None, expires_at=expires, is_active=active,
                      description=desc, starts_at=CATALOG_START))
    db.flush()


def _user(db, roles, first, last, email, password, role_names) -> User:
    user = User(first_name=first, last_name=last, email=email, password_hash=hash_password(password))
    user.roles.extend(roles[r] for r in role_names)
    db.add(user)
    return user


def seed_demo_accounts(db: Session, roles: dict[str, Role]) -> list[tuple[User, Address]]:
    if db.scalar(select(User.id).where(User.email == "customer1@example.com")):
        return []
    _user(db, roles, "Admin", "User", "admin@example.com", DEMO_ADMIN_PASSWORD, ["admin"])
    _user(db, roles, "Quality", "Tester", "qa@example.com", DEMO_QA_PASSWORD, ["customer", "qa"])
    customers = []
    for n, (first, last, city, state, pin) in enumerate(CUSTOMERS, start=1):
        user = _user(db, roles, first, last, f"customer{n}@example.com", DEMO_CUSTOMER_PASSWORD, ["customer"])
        db.flush()
        address = Address(user_id=user.id, full_name=f"{first} {last}", mobile=f"98765{n:05d}",
                          line1=f"{n * 11} MG Road", line2="Near City Mall" if n % 2 else None,
                          city=city, state=state, postal_code=pin, country="India")
        db.add(address)
        customers.append((user, address))
    db.flush()
    return customers


def seed_orders(db: Session, customers: list[tuple[User, Address]]) -> None:
    rng = random.Random(42)  # fixed seed: identical data on every machine
    products = [p for p in db.scalars(select(Product).order_by(Product.id)).all() if p.is_active]
    coupons = {c.code: c for c in db.scalars(select(Coupon)).all()}
    from app.services.cart import coupon_rule

    for n, (final_status, method) in enumerate(HISTORY):
        user, address = customers[n % len(customers)]
        picks = rng.sample(products, k=1 + n % 3)
        lines = [(p, 1 + (n + j) % 2) for j, p in enumerate(picks)]
        price_lines = [(p.original_price, p.effective_price, q) for p, q in lines]
        subtotal = pricing.calculate(price_lines).subtotal
        coupon = None
        if n % 4 == 0 and subtotal >= Decimal("1000"):
            coupon = coupons["SAVE10"]
        elif n % 5 == 0 and subtotal >= Decimal("500"):
            coupon = coupons["FREESHIP"]
        b = pricing.calculate(price_lines, coupon_rule(coupon) if coupon else None)
        placed = ORDERS_START + timedelta(days=n * 3, hours=n)
        paid_online = method != "COD"
        order = Order(
            user_id=user.id, idempotency_key=f"seed-{n + 1:04d}", status=final_status, payment_method=method,
            payment_status="PAID" if paid_online else "PENDING", refund_status="NOT_APPLICABLE",
            subtotal=b.subtotal, coupon_code=b.coupon_code, coupon_discount=b.coupon_discount, tax=b.tax,
            shipping=b.shipping, total=b.total, address_id=address.id,
            ship_full_name=address.full_name, ship_mobile=address.mobile, ship_line1=address.line1,
            ship_line2=address.line2, ship_city=address.city, ship_state=address.state,
            ship_postal_code=address.postal_code, ship_country=address.country,
            created_at=placed, updated_at=placed,
        )
        for p, q in lines:
            order.items.append(OrderItem(
                product_id=p.id, sku=p.sku, product_name=p.name, original_price=p.original_price,
                discount_percent=p.discount_percent, unit_price=p.effective_price, quantity=q,
                line_total=pricing.money(p.effective_price * q), is_returnable=p.is_returnable))
        prev = None
        for step, status in enumerate(PATHS[final_status]):
            at = placed + timedelta(days=step)
            order.history.append(OrderStatusHistory(from_status=prev, to_status=status, created_at=at,
                                                    note="Order placed" if prev is None else None))
            prev = status
            if status == "DELIVERED":
                order.delivered_at = at
                if method == "COD":
                    order.payment_status = "PAID"
        if final_status == "CANCELLED":
            order.cancelled_at = placed + timedelta(days=1)
            order.cancel_reason = "Ordered by mistake"
            order.stock_restored = True
            if order.payment_status == "PAID":
                order.refund_status = "COMPLETED" if n % 2 else "PENDING"
                if order.refund_status == "COMPLETED":
                    order.payment_status = "REFUNDED"
            else:
                order.payment_status = "CANCELLED"
        if final_status == "RETURN_REQUESTED":
            order.refund_status = "NOT_APPLICABLE"
        if final_status == "RETURNED":
            order.refund_status = "COMPLETED"
            order.payment_status = "REFUNDED"
        db.add(order)
        db.flush()
        order.reference = f"SHOPQA-{placed.year}-{order.id:06d}"
        pay_status = {"PAID": "SUCCESS", "REFUNDED": "SUCCESS", "PENDING": "PENDING", "CANCELLED": "PENDING"}
        db.add(Payment(user_id=user.id, order_id=order.id, method=method,
                       status=pay_status[order.payment_status],
                       outcome_code="PAYMENT_SUCCESS" if paid_online else
                       ("COD_COLLECTED" if order.payment_status == "PAID" else "COD_PENDING"),
                       amount=b.total, idempotency_key=order.idempotency_key, created_at=placed))
        # A failed attempt before some successful orders (BR-CHK-006 sample data).
        if n % 5 == 1 and paid_online:
            db.add(Payment(user_id=user.id, order_id=None, method=method, status="FAILED",
                           outcome_code="PAYMENT_DECLINED", amount=b.total,
                           idempotency_key=f"seed-failed-{n + 1:04d}", created_at=placed - timedelta(minutes=5)))
    db.flush()


def run(db: Session, demo: bool | None = None) -> None:
    settings = get_settings()
    demo = settings.seed_demo_accounts and not settings.is_production if demo is None else demo
    roles = seed_roles(db)
    seed_catalog(db)
    if demo:
        customers = seed_demo_accounts(db, roles)
        if customers:
            seed_orders(db, customers)
    db.commit()
