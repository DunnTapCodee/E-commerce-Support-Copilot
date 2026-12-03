"""Shared constants and read-only helpers for Stage 1A Testing Foundations."""
from __future__ import annotations

from datetime import date, datetime
import json
from pathlib import Path
import re
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Tuple

from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemStatus

DEFAULT_ROOT_DIR = Path(__file__).resolve().parents[3]
SKIP_DIR_NAMES = {"__pycache__", ".venv", "venv", "node_modules", ".git", ".pytest_cache", "dist"}
VALID_POLICY_TYPES = {"permanent", "temporary", "superseded"}
SECRET_LITERAL_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{30,})\b"
)


def extract_few_shot_examples(classifier_path: Path) -> List[str]:
    """Extract Vietnamese few-shot example phrases embedded in llm_classifier.py prompt descriptions."""
    if not classifier_path.exists():
        return []
    text = classifier_path.read_text(encoding="utf-8")
    examples: List[str] = []
    for segment in re.findall(r"ví dụ:\s*([^)\"]+)", text, flags=re.IGNORECASE):
        for phrase in re.findall(r"'([^']{4,})'", segment):
            examples.append(phrase.strip())
    return examples


def resolve_root(root_dir: Optional[Path]) -> Path:
    return Path(root_dir).resolve() if root_dir is not None else DEFAULT_ROOT_DIR


def aggregate_item_status(checks: Sequence[TestingCheckRow]) -> TestingItemStatus:
    statuses = {c.status for c in checks}
    if "FAIL" in statuses:
        return "FAIL"
    if "WARN" in statuses:
        return "WARN"
    if statuses == {"PENDING"}:
        return "PENDING"
    if "PENDING" in statuses:
        return "WARN"
    return "PASS"


def iter_python_files(base_dirs: Sequence[Path]) -> List[Path]:
    files: List[Path] = []
    for base in base_dirs:
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            if any(part in SKIP_DIR_NAMES for part in path.parts):
                continue
            files.append(path)
    return files


def load_json_list(path: Path) -> Tuple[Optional[List[Dict[str, Any]]], Optional[str]]:
    if not path.exists():
        return None, f"Không tìm thấy tệp dữ liệu: {path.name}"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, f"Lỗi cú pháp JSON trong {path.name}: {exc}"
    if not isinstance(raw, list):
        return None, f"{path.name} phải là mảng JSON (list), nhận được {type(raw).__name__}."
    return raw, None


def parse_iso_date(date_str: Optional[str]) -> Optional[date]:
    if not date_str or not isinstance(date_str, str):
        return None
    cleaned = date_str.strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).replace("đ", "d").replace("Đ", "D")


def normalize_text(text: str, strip_accents_flag: bool = False) -> str:
    cleaned = (text or "").lower().strip()
    cleaned = re.sub(r"\bord-\d+\b", "<ord>", cleaned)
    cleaned = re.sub(r"\bcust-\d+\b", "<cust>", cleaned)
    if strip_accents_flag:
        cleaned = strip_accents(cleaned)
    cleaned = re.sub(r"[^\w\s<>]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def token_jaccard(a: str, b: str) -> float:
    ta = set(a.split())
    tb = set(b.split())
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)
