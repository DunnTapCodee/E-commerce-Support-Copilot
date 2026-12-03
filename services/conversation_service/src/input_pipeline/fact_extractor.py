"""Fact and entity extractor for e-commerce customer conversations.
Inspired by VoiceAgent packs/public-service/facts.py.
"""
from __future__ import annotations

import inspect
import re
from typing import Any, Dict, List, Optional


ORDER_RE = re.compile(r"\bORD-[A-Za-z0-9-]+\b", re.IGNORECASE)
LOOSE_ORDER_RE = re.compile(r"(?:đơn\s*(?:hàng)?\s*(?:số|mã)?\s*#?|(?:mã\s*đơn\s*#?))\s*(\d{4,6})\b", re.IGNORECASE)
DIGIT_ORDER_RE = re.compile(r"^\s*#?(\d{4,6})\s*$")
PHONE_RE = re.compile(r"\b(0[35789]\d{8})\b")
TRACKING_RE = re.compile(r"\b(?:GIAO|GHN|GHTK|VTP|VIET|VTPOST|SPX|TIKI|NINJ|JT)[A-Z0-9]{6,}\b", re.IGNORECASE)
AMOUNT_RE = re.compile(r"\b(\d{1,3}(?:[.,]\d{3})*|\d+)\s*(?:k|đ|vnđ|vnd|dong|đồng)\b", re.IGNORECASE)
CARRIER_RE = re.compile(r"\b(tikinow|ghn|ghtk|viettel\s*post|ninja\s*van|j&t|shopee\s*express)\b", re.IGNORECASE)


def extract_all_order_ids(text: str) -> List[str]:
    """Extract all unique order IDs mentioned in text, preserving order of appearance."""
    if not text:
        return []
    found: List[str] = []
    for m in ORDER_RE.finditer(text):
        oid = m.group(0).upper()
        if oid not in found:
            found.append(oid)
    for m in LOOSE_ORDER_RE.finditer(text):
        oid = f"ORD-{m.group(1)}"
        if oid not in found:
            found.append(oid)
    if not found:
        digit_match = DIGIT_ORDER_RE.search(text.strip())
        if digit_match:
            found.append(f"ORD-{digit_match.group(1)}")
    return found


def extract_surface_entities(text: str) -> Dict[str, Optional[str]]:
    """Deterministically extract explicit surface order_id, phone, and tracking_code without DB lookup."""
    order_id: Optional[str] = None
    order_ids = extract_all_order_ids(text or "")
    if order_ids:
        order_id = order_ids[0]

    phone_match = PHONE_RE.search(text or "")
    phone = phone_match.group(0) if phone_match else None

    tracking_match = TRACKING_RE.search(text or "")
    tracking_code = tracking_match.group(0).upper() if tracking_match else None

    return {
        "order_id": order_id,
        "phone": phone,
        "tracking_code": tracking_code,
    }


def extract_facts(text: str, customer_id: Optional[str] = None) -> Dict[str, Any]:
    """Extract domain facts from customer utterance, falling back to local hybrid order matcher."""
    facts: Dict[str, Any] = {}

    surface = extract_surface_entities(text)
    if surface["order_id"]:
        facts["order_id"] = surface["order_id"]

    if surface["phone"]:
        phone_val = surface["phone"]
        facts["phone"] = phone_val
        facts["phone_number"] = phone_val

    if surface["tracking_code"]:
        facts["tracking_code"] = surface["tracking_code"]

    amount_match = AMOUNT_RE.search(text)
    if amount_match:
        facts["amount_str"] = amount_match.group(0)

    carrier_match = CARRIER_RE.search(text)
    if carrier_match:
        facts["carrier"] = carrier_match.group(0).upper()

    from contracts.safety import detect_foreign_customer_query

    foreign_cid = detect_foreign_customer_query(text, customer_id)
    if foreign_cid:
        facts["foreign_customer_id"] = foreign_cid

    # If no order_id found by regex, use local hybrid matcher scoped to session customer_id
    if "order_id" not in facts and not foreign_cid:
        try:
            from services.conversation_service.src.input_pipeline.order_matcher import get_order_matcher
            matcher = get_order_matcher()
            if not inspect.iscoroutinefunction(matcher.match):
                res = matcher.match(text, customer_id=customer_id)
                if res.order and res.order.get("order_id"):
                    facts["order_id"] = res.order["order_id"]
                    if res.order.get("customer_name") and "customer_name" not in facts:
                        facts["customer_name"] = res.order["customer_name"]
        except Exception:
            pass

    return facts
