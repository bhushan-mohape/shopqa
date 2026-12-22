"""Simulated invoice as a standalone HTML file (BR-ORD-007)."""

from html import escape

from app.models import Order, User


def _inr(value) -> str:
    return f"₹{value:,.2f}"


def render_invoice(o: Order, user: User) -> str:
    rows = "".join(
        f"<tr><td>{escape(i.sku)}</td><td>{escape(i.product_name)}</td><td>{i.quantity}</td>"
        f"<td>{_inr(i.unit_price)}</td><td>{_inr(i.line_total)}</td></tr>"
        for i in o.items
    )
    coupon = f" ({escape(o.coupon_code)})" if o.coupon_code else ""
    line2 = f"{escape(o.ship_line2)}<br>" if o.ship_line2 else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Invoice {escape(o.reference or '')}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:760px;margin:2rem auto;color:#1e293b}}
table{{width:100%;border-collapse:collapse}}th,td{{border:1px solid #cbd5e1;padding:.4rem .6rem;text-align:left}}
.banner{{background:#fef3c7;border:1px solid #f59e0b;padding:.6rem;margin-bottom:1rem}}
.totals td:first-child{{text-align:right}}</style></head>
<body>
<div class="banner" id="invoice-educational-label"><strong>Educational invoice.</strong>
ShopQA is a practice website by Prashant Testing Academy. This is not a real purchase or tax invoice.</div>
<h1>ShopQA invoice</h1>
<p>Order reference: <strong id="invoice-reference">{escape(o.reference or '')}</strong><br>
Order date: {o.created_at:%d %b %Y, %H:%M} UTC<br>
Customer: {escape(user.first_name)} {escape(user.last_name)} ({escape(user.email)})<br>
Payment: {escape(o.payment_method)} — {escape(o.payment_status)}</p>
<p><strong>Ship to</strong><br>{escape(o.ship_full_name)}<br>{escape(o.ship_line1)}<br>{line2}
{escape(o.ship_city)}, {escape(o.ship_state)} {escape(o.ship_postal_code)}<br>{escape(o.ship_country)}</p>
<table><thead><tr><th>SKU</th><th>Item</th><th>Qty</th><th>Unit price</th><th>Line total</th></tr></thead>
<tbody>{rows}</tbody></table>
<table class="totals" style="margin-top:1rem">
<tr><td>Subtotal</td><td>{_inr(o.subtotal)}</td></tr>
<tr><td>Coupon discount{coupon}</td><td>−{_inr(o.coupon_discount)}</td></tr>
<tr><td>Tax (18%, fictional)</td><td>{_inr(o.tax)}</td></tr>
<tr><td>Shipping</td><td>{_inr(o.shipping)}</td></tr>
<tr><td><strong>Total</strong></td><td id="invoice-total"><strong>{_inr(o.total)}</strong></td></tr>
</table></body></html>"""
