"""Shared Continual Learning CSV Export & PII Redaction Utilities.

Decouples runtime services from CLI scripts/ while preserving PII masking,
environment toggle (DISABLE_CONTINUAL_LEARNING_CSV_EXPORT), and honest
human_action labeling ('DRAFT_GENERATED' until staff APPROVE/EDIT).
"""
from __future__ import annotations

import csv
import os
from pathlib import Path
import re
from typing import Optional

from contracts.schemas import get_vn_now

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CSV_PATH = ROOT_DIR / "data" / "continual_learning_dataset.csv"

CSV_FIELDNAMES = [
    "id",
    "source_strategy",
    "raw_user_query",
    "training_input",
    "intent_label",
    "confidence",
    "human_verified",
    "human_action",
    "created_at",
]

_RE_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_RE_PHONE = re.compile(
    r"(?:(?:\+?84|0)[.\s-]*(?:3|5|7|8|9)(?:[.\s-]*\d){8})\b|\b0\d{3}[.\s-]+\d{3}[.\s-]+\d{3}\b"
)
_RE_LONG_DIGITS = re.compile(r"(?<!ORD-)(?<!#)\b\d{9,16}\b")


def redact_pii(text: str) -> str:
    """Redact phone numbers, emails, and long numeric IDs before exporting queries to CSV."""
    if not text:
        return text
    redacted = _RE_EMAIL.sub("[REDACTED_EMAIL]", text)
    redacted = _RE_PHONE.sub("[REDACTED_PHONE]", redacted)
    redacted = _RE_LONG_DIGITS.sub("[REDACTED_NUMBER]", redacted)
    return redacted


def is_csv_export_disabled() -> bool:
    """Return True when runtime continual-learning CSV export is explicitly disabled."""
    return os.getenv("DISABLE_CONTINUAL_LEARNING_CSV_EXPORT", "").strip().lower() in ("1", "true", "yes")


def append_single_interaction_to_csv(
    interaction_id: str,
    customer_query: str,
    predicted_intent: str,
    confidence: float,
    human_action: str = "DRAFT_GENERATED",
    rewritten_query: Optional[str] = None,
    output_path: Optional[Path] = None,
) -> None:
    """Real-time instant sync: appends redacted turn directly to CSV."""
    if is_csv_export_disabled():
        return

    out_file = output_path or DEFAULT_CSV_PATH
    out_file.parent.mkdir(parents=True, exist_ok=True)

    clean_q = redact_pii(" ".join((customer_query or "").split()))
    if not clean_q or not predicted_intent:
        return

    clean_rewritten = redact_pii(rewritten_query.strip()) if rewritten_query and rewritten_query.strip() else ""
    if clean_rewritten and clean_rewritten != clean_q:
        strategy = "3_rewritten"
        training_input = clean_rewritten
    else:
        strategy = "1_standalone"
        training_input = clean_q

    if out_file.exists():
        try:
            with open(out_file, "r", encoding="utf-8") as f:
                if interaction_id in f.read():
                    return
        except Exception:
            pass

    row = {
        "id": interaction_id,
        "source_strategy": strategy,
        "raw_user_query": clean_q,
        "training_input": training_input,
        "intent_label": predicted_intent,
        "confidence": round(confidence, 4),
        "human_verified": 1 if human_action in ("APPROVE", "EDIT") else 0,
        "human_action": human_action,
        "created_at": get_vn_now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    file_is_new = not out_file.exists() or out_file.stat().st_size == 0
    with open(out_file, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
        if file_is_new:
            writer.writeheader()
        writer.writerow(row)
