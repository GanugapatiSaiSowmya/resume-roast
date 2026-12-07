"""Verify a Dodo Payments payment before unlocking the paid rewrite."""
from __future__ import annotations

import os

import httpx


class PaymentError(Exception):
    pass


def paywall_enabled() -> bool:
    return bool(os.getenv("DODO_API_KEY")) and bool(os.getenv("DODO_PRODUCT_ID"))


async def verify_payment(payment_id: str, expected_ref: str) -> None:
    if not payment_id.startswith("pay_") or len(payment_id) > 64:
        raise PaymentError("Invalid payment reference")
    base = os.getenv("DODO_BASE_URL", "https://live.dodopayments.com").rstrip("/")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(f"{base}/payments/{payment_id}",
                             headers={"Authorization": f"Bearer {os.environ['DODO_API_KEY']}"})
    if r.status_code == 404:
        raise PaymentError("Payment not found")
    if r.status_code >= 400:
        raise PaymentError(f"Couldn't check the payment right now (HTTP {r.status_code})")
    p = r.json()
    if p.get("status") != "succeeded":
        raise PaymentError(f"Payment isn't complete yet (status: {p.get('status')})")
    products = {item.get("product_id") for item in (p.get("product_cart") or [])}
    if os.environ["DODO_PRODUCT_ID"] not in products:
        raise PaymentError("This payment was for a different product")
    if (p.get("metadata") or {}).get("ref") != expected_ref:
        raise PaymentError("This payment belongs to a different roast")
