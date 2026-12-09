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
from typing import Any, Dict, List, Optional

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


def _read_all_csv_rows(out_file: Path) -> List[Dict[str, str]]:
    if not out_file.exists():
        return []
    try:
        with open(out_file, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            return [
                {k: (row.get(k) or "") for k in CSV_FIELDNAMES}
                for row in reader
                if any((row.get(k) or "").strip() for k in CSV_FIELDNAMES)
            ]
    except Exception:
        return []


def _write_all_csv_rows(out_file: Path, rows: List[Dict[str, Any]]) -> None:
    out_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_file.with_name(f"{out_file.name}.{os.getpid()}.tmp")
    with open(tmp_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in CSV_FIELDNAMES})
    os.replace(tmp_path, out_file)


def upsert_liked_interaction_to_csv(
    interaction_id: str,
    customer_query: str,
    predicted_intent: str,
    confidence: float,
    human_action: str = "PENDING_DRAFT",
    rewritten_query: Optional[str] = None,
    output_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Insert or update a 👍-verified interaction row in continual_learning_dataset.csv."""
    if is_csv_export_disabled():
        return None

    clean_q = redact_pii(" ".join((customer_query or "").split()))
    if not interaction_id or not clean_q or not predicted_intent:
        return None

    out_file = output_path or DEFAULT_CSV_PATH
    clean_rewritten = redact_pii(rewritten_query.strip()) if rewritten_query and rewritten_query.strip() else ""
    if clean_rewritten and clean_rewritten != clean_q:
        strategy = "3_rewritten"
        training_input = clean_rewritten
    else:
        strategy = "1_standalone"
        training_input = clean_q

    rows = _read_all_csv_rows(out_file)
    existing_idx = next((idx for idx, r in enumerate(rows) if r.get("id") == interaction_id), None)
    created_at = (
        rows[existing_idx].get("created_at")
        if existing_idx is not None and rows[existing_idx].get("created_at")
        else get_vn_now().strftime("%Y-%m-%d %H:%M:%S")
    )

    row: Dict[str, Any] = {
        "id": interaction_id,
        "source_strategy": strategy,
        "raw_user_query": clean_q,
        "training_input": training_input,
        "intent_label": predicted_intent,
        "confidence": round(float(confidence), 4),
        "human_verified": 1,
        "human_action": (human_action or "PENDING_DRAFT").strip(),
        "created_at": created_at,
    }

    if existing_idx is not None:
        rows[existing_idx] = row
    else:
        rows.append(row)

    _write_all_csv_rows(out_file, rows)
    return row


def remove_interaction_from_csv(
    interaction_id: str,
    output_path: Optional[Path] = None,
) -> bool:
    """Remove an interaction row from continual_learning_dataset.csv if present."""
    if not interaction_id:
        return False
    out_file = output_path or DEFAULT_CSV_PATH
    if not out_file.exists():
        return False
    rows = _read_all_csv_rows(out_file)
    kept = [r for r in rows if r.get("id") != interaction_id]
    if len(kept) == len(rows):
        return False
    _write_all_csv_rows(out_file, kept)
    return True


def update_csv_human_action_if_present(
    interaction_id: str,
    human_action: str,
    output_path: Optional[Path] = None,
) -> bool:
    """Sync staff draft decision (APPROVE/EDIT/REJECT) into human_action feature column if row exists."""
    if not interaction_id or not human_action:
        return False
    out_file = output_path or DEFAULT_CSV_PATH
    if not out_file.exists():
        return False
    rows = _read_all_csv_rows(out_file)
    updated = False
    for row in rows:
        if row.get("id") == interaction_id:
            row["human_action"] = human_action.strip()
            updated = True
    if not updated:
        return False
    _write_all_csv_rows(out_file, rows)
    return True


def read_recent_csv_rows(
    limit: int = 50,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Read newest rows and verified counts from continual_learning_dataset.csv."""
    out_file = output_path or DEFAULT_CSV_PATH
    rows = _read_all_csv_rows(out_file)
    safe_limit = max(1, min(int(limit or 50), 200))
    return {
        "csv_path": str(out_file),
        "total_rows": len(rows),
        "verified_rows": sum(1 for r in rows if str(r.get("human_verified", "")).strip() == "1"),
        "rows": list(reversed(rows[-safe_limit:])),
    }
