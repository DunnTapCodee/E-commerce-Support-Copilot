"""Shared Continual Learning CSV Export & PII Redaction Utilities.

Separates human-verified continual-learning datasets cleanly into:
- `data/continual_learning_correct.csv` (👍 Like)
- `data/continual_learning_incorrect.csv` (👎 Dislike — hard cases / errors for DS review)

Preserves PII masking (`redact_pii`), `DISABLE_CONTINUAL_LEARNING_CSV_EXPORT`,
rich multi-turn context (`dialogue_context`, `raw_user_query`, `rewritten_query`, `input_type`),
and `human_action` feature synchronization.
"""
from __future__ import annotations

import csv
import io
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from contracts.schemas import get_vn_now

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CORRECT_CSV_PATH = ROOT_DIR / "data" / "continual_learning_correct.csv"
DEFAULT_INCORRECT_CSV_PATH = ROOT_DIR / "data" / "continual_learning_incorrect.csv"
LEGACY_CSV_PATH = ROOT_DIR / "data" / "continual_learning_dataset.csv"
# Backward-compatible alias pointing to the canonical correct dataset
DEFAULT_CSV_PATH = DEFAULT_CORRECT_CSV_PATH

CSV_FIELDNAMES = [
    "id",
    "source_strategy",
    "dialogue_context",
    "raw_user_query",
    "rewritten_query",
    "training_input",
    "input_type",
    "intent_label",
    "confidence",
    "guardrail_action",
    "feedback",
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


def resolve_incorrect_csv_path(correct_csv_path: Optional[Path] = None) -> Path:
    """Resolve the paired incorrect CSV path (isolated alongside custom tmp_path in tests)."""
    if correct_csv_path is None or Path(correct_csv_path) == DEFAULT_CORRECT_CSV_PATH:
        return DEFAULT_INCORRECT_CSV_PATH
    p = Path(correct_csv_path)
    return p.with_name(f"{p.stem}_incorrect.csv")


def _ensure_legacy_migrated(out_file: Path) -> None:
    """Seed continual_learning_correct.csv from legacy continual_learning_dataset.csv once if needed."""
    if out_file != DEFAULT_CORRECT_CSV_PATH:
        return
    if out_file.exists() or not LEGACY_CSV_PATH.exists():
        return
    rows = _read_all_csv_rows(LEGACY_CSV_PATH)
    if rows:
        for r in rows:
            if not r.get("feedback"):
                r["feedback"] = "LIKE"
            if not r.get("rewritten_query") and r.get("training_input") != r.get("raw_user_query"):
                r["rewritten_query"] = r.get("training_input", "")
        _write_all_csv_rows(out_file, rows)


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


def _build_context_and_strategy(
    customer_query: str,
    rewritten_query: Optional[str],
    dialogue_context: Optional[str],
) -> tuple[str, str, str, str, str]:
    clean_q = redact_pii(" ".join((customer_query or "").split()))
    clean_rewritten = redact_pii(" ".join((rewritten_query or "").split())) if rewritten_query and rewritten_query.strip() else ""
    clean_ctx = redact_pii(" | ".join(ln.strip() for ln in (dialogue_context or "").splitlines() if ln.strip()))

    if clean_rewritten and clean_rewritten != clean_q:
        strategy = "3_rewritten"
        training_input = clean_rewritten
    elif clean_ctx:
        strategy = "2_contextual"
        training_input = clean_q
    else:
        strategy = "1_standalone"
        training_input = clean_q

    return clean_q, clean_rewritten or clean_q, clean_ctx, strategy, training_input


def append_single_interaction_to_csv(
    interaction_id: str,
    customer_query: str,
    predicted_intent: str,
    confidence: float,
    human_action: str = "DRAFT_GENERATED",
    rewritten_query: Optional[str] = None,
    dialogue_context: Optional[str] = None,
    input_type: Optional[str] = None,
    guardrail_action: Optional[str] = None,
    output_path: Optional[Path] = None,
) -> None:
    """Real-time instant sync: appends redacted turn directly to CSV."""
    if is_csv_export_disabled():
        return

    out_file = output_path or DEFAULT_CORRECT_CSV_PATH
    _ensure_legacy_migrated(out_file)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    clean_q, clean_rw, clean_ctx, strategy, training_input = _build_context_and_strategy(
        customer_query, rewritten_query, dialogue_context
    )
    if not clean_q or not predicted_intent:
        return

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
        "dialogue_context": clean_ctx,
        "raw_user_query": clean_q,
        "rewritten_query": clean_rw,
        "training_input": training_input,
        "input_type": (input_type or "new_question").strip(),
        "intent_label": predicted_intent,
        "confidence": round(confidence, 4),
        "guardrail_action": (guardrail_action or "").strip(),
        "feedback": "AUTO",
        "human_verified": 1 if human_action in ("APPROVE", "EDIT") else 0,
        "human_action": human_action,
        "created_at": get_vn_now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    rows = _read_all_csv_rows(out_file)
    rows.append(row)
    _write_all_csv_rows(out_file, rows)


def upsert_feedback_interaction_to_csv(
    interaction_id: str,
    customer_query: str,
    predicted_intent: str,
    confidence: float,
    feedback: str = "LIKE",
    human_action: str = "PENDING_DRAFT",
    rewritten_query: Optional[str] = None,
    dialogue_context: Optional[str] = None,
    input_type: Optional[str] = None,
    guardrail_action: Optional[str] = None,
    output_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Insert or update a 👍 (LIKE) or 👎 (DISLIKE) interaction row in its corresponding CSV."""
    if is_csv_export_disabled():
        return None

    clean_q, clean_rw, clean_ctx, strategy, training_input = _build_context_and_strategy(
        customer_query, rewritten_query, dialogue_context
    )
    if not interaction_id or not clean_q or not predicted_intent:
        return None

    verdict = (feedback or "LIKE").upper()
    out_file = output_path or (
        DEFAULT_INCORRECT_CSV_PATH if verdict == "DISLIKE" else DEFAULT_CORRECT_CSV_PATH
    )
    _ensure_legacy_migrated(out_file)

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
        "dialogue_context": clean_ctx,
        "raw_user_query": clean_q,
        "rewritten_query": clean_rw,
        "training_input": training_input,
        "input_type": (input_type or "new_question").strip(),
        "intent_label": predicted_intent,
        "confidence": round(float(confidence), 4),
        "guardrail_action": (guardrail_action or "").strip(),
        "feedback": verdict,
        "human_verified": 1 if verdict == "LIKE" else 0,
        "human_action": (human_action or "PENDING_DRAFT").strip(),
        "created_at": created_at,
    }

    if existing_idx is not None:
        rows[existing_idx] = row
    else:
        rows.append(row)

    _write_all_csv_rows(out_file, rows)
    return row


def upsert_liked_interaction_to_csv(
    interaction_id: str,
    customer_query: str,
    predicted_intent: str,
    confidence: float,
    human_action: str = "PENDING_DRAFT",
    rewritten_query: Optional[str] = None,
    dialogue_context: Optional[str] = None,
    input_type: Optional[str] = None,
    guardrail_action: Optional[str] = None,
    output_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Backward-compatible wrapper storing 👍-verified rows in continual_learning_correct.csv."""
    return upsert_feedback_interaction_to_csv(
        interaction_id=interaction_id,
        customer_query=customer_query,
        predicted_intent=predicted_intent,
        confidence=confidence,
        feedback="LIKE",
        human_action=human_action,
        rewritten_query=rewritten_query,
        dialogue_context=dialogue_context,
        input_type=input_type,
        guardrail_action=guardrail_action,
        output_path=output_path or DEFAULT_CORRECT_CSV_PATH,
    )


def remove_interaction_from_csv(
    interaction_id: str,
    output_path: Optional[Path] = None,
) -> bool:
    """Remove an interaction row from target CSV if present."""
    if not interaction_id:
        return False
    out_file = output_path or DEFAULT_CORRECT_CSV_PATH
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
    out_file = output_path or DEFAULT_CORRECT_CSV_PATH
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
    dataset: str = "correct",
    incorrect_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Read newest rows and counts from correct/incorrect continual learning CSV datasets."""
    base_correct = output_path or DEFAULT_CORRECT_CSV_PATH
    _ensure_legacy_migrated(base_correct)
    base_incorrect = incorrect_path or resolve_incorrect_csv_path(base_correct)

    correct_rows = _read_all_csv_rows(base_correct)
    incorrect_rows = _read_all_csv_rows(base_incorrect)

    safe_limit = max(1, min(int(limit or 50), 200))
    ds_norm = "incorrect" if (dataset or "").strip().lower() == "incorrect" else "correct"
    active_file = base_incorrect if ds_norm == "incorrect" else base_correct
    active_rows = incorrect_rows if ds_norm == "incorrect" else correct_rows

    return {
        "dataset": ds_norm,
        "csv_path": str(active_file),
        "total_rows": len(active_rows),
        "verified_rows": sum(1 for r in active_rows if str(r.get("human_verified", "")).strip() == "1"),
        "rows": list(reversed(active_rows[-safe_limit:])),
        "correct": {
            "csv_path": str(base_correct),
            "total_rows": len(correct_rows),
            "verified_rows": sum(1 for r in correct_rows if str(r.get("human_verified", "")).strip() == "1"),
            "rows": list(reversed(correct_rows[-safe_limit:])),
        },
        "incorrect": {
            "csv_path": str(base_incorrect),
            "total_rows": len(incorrect_rows),
            "verified_rows": len(incorrect_rows),
            "rows": list(reversed(incorrect_rows[-safe_limit:])),
        },
    }


def export_csv_text(
    output_path: Optional[Path] = None,
    dataset: str = "correct",
    incorrect_path: Optional[Path] = None,
) -> tuple[str, str]:
    """Return (filename, utf8_csv_content) for Data Scientist download."""
    ds_norm = "incorrect" if (dataset or "").strip().lower() == "incorrect" else "correct"
    base_correct = output_path or DEFAULT_CORRECT_CSV_PATH
    _ensure_legacy_migrated(base_correct)
    base_incorrect = incorrect_path or resolve_incorrect_csv_path(base_correct)
    target = base_incorrect if ds_norm == "incorrect" else base_correct

    rows = _read_all_csv_rows(target)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_FIELDNAMES)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in CSV_FIELDNAMES})
    filename = f"continual_learning_{ds_norm}.csv"
    return filename, buf.getvalue()
