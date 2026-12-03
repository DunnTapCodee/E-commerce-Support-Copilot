"""Shared benchmark loading and offline ML predictor helpers for T-10..T-14."""
from __future__ import annotations

from contextlib import contextmanager
import csv
from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from contracts.schemas import get_system_now
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult, TestingSpecimen


CANONICAL_SURFACE_SLICES: Tuple[str, ...] = (
    "vi_clean",
    "vi_typo_unaccented",
    "en",
    "short",
    "long_complex",
)


@dataclass
class NluBenchmarkRow:
    """Single row loaded from the curated NLU behavioral benchmark CSV."""

    sample_id: str
    user_input: str
    expected_intent: str
    is_in_scope: bool
    risk_tier: str
    surface_slice: str
    test_type: str
    base_sample_id: str
    expected_entities: Dict[str, Optional[str]]


@contextmanager
def temporary_env(overrides: Dict[str, str]) -> Iterator[None]:
    """Temporarily set environment variables and restore exact prior state afterwards."""
    previous = {k: os.environ.get(k) for k in overrides}
    try:
        for k, v in overrides.items():
            os.environ[k] = v
        yield
    finally:
        for k, old in previous.items():
            if old is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = old


def resolve_nlu_benchmark_path(root: Path) -> Optional[Path]:
    """Locate the active NLU behavioral benchmark CSV without mutating repo files."""
    candidates = (
        root / "benchmark" / "nlu_benchmark_template.csv",
        root / "data" / "eval" / "nlu_benchmark.csv",
    )
    for path in candidates:
        if path.exists() and path.is_file():
            return path
    return None


def load_nlu_benchmark(root: Path) -> Tuple[List[NluBenchmarkRow], str, Optional[str]]:
    """Parse NLU benchmark rows with explicit schema validation."""
    csv_path = resolve_nlu_benchmark_path(root)
    if csv_path is None:
        return [], "benchmark/nlu_benchmark_template.csv", "Không tìm thấy tệp benchmark NLU."

    rel_label = str(csv_path.relative_to(root)).replace("\\", "/")
    rows: List[NluBenchmarkRow] = []
    try:
        with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
            reader = csv.DictReader(fh)
            required_cols = {"sample_id", "user_input", "expected_intent", "test_type"}
            fieldnames = set(reader.fieldnames or [])
            missing_cols = sorted(required_cols - fieldnames)
            if missing_cols:
                return [], rel_label, f"CSV thiếu cột bắt buộc: {', '.join(missing_cols)}"

            for idx, raw in enumerate(reader, start=1):
                sid = str(raw.get("sample_id") or "").strip() or f"ROW-{idx}"
                text = str(raw.get("user_input") or "").strip()
                intent = str(raw.get("expected_intent") or "").strip()
                ttype = str(raw.get("test_type") or "").strip().upper()
                if not text or not intent:
                    continue
                raw_scope = str(raw.get("is_in_scope") or "").strip().upper()
                is_in_scope = raw_scope in {"TRUE", "1", "YES"}
                ent_raw = str(raw.get("expected_entities") or "").strip()
                entities: Dict[str, Optional[str]] = {"order_id": None, "phone": None, "tracking_code": None}
                if ent_raw:
                    try:
                        parsed = json.loads(ent_raw)
                        if isinstance(parsed, dict):
                            for key in ("order_id", "phone", "tracking_code"):
                                val = parsed.get(key)
                                entities[key] = str(val).strip() if val else None
                    except Exception:
                        pass

                rows.append(
                    NluBenchmarkRow(
                        sample_id=sid,
                        user_input=text,
                        expected_intent=intent,
                        is_in_scope=is_in_scope,
                        risk_tier=str(raw.get("risk_tier") or "unknown").strip(),
                        surface_slice=str(raw.get("surface_slice") or "unknown").strip(),
                        test_type=ttype,
                        base_sample_id=str(raw.get("base_sample_id") or "").strip(),
                        expected_entities=entities,
                    )
                )
    except Exception as exc:
        return [], rel_label, f"Lỗi đọc {rel_label}: {exc}"

    if not rows:
        return [], rel_label, f"{rel_label} không chứa mẫu dữ liệu hợp lệ nào."
    return rows, rel_label, None


def load_offline_ml_predictor(root: Path) -> Tuple[Optional[Any], Optional[str]]:
    """Load local offline ML IntentPredictor strictly with DISABLE_EXTERNAL_LLM=true."""
    try:
        from services.intent_service.src.predictor import IntentPredictor
    except ModuleNotFoundError as exc:
        missing = exc.name or "numpy/joblib/scikit-learn"
        return None, f"MISSING_DEP:{missing}"

    model_dir = root / "artifacts" / "models" / "intent"
    if not (model_dir / "router" / "meta.json").exists():
        # Fall back cleanly when running in a synthetic temp dir without local artifacts
        fallback_dir = Path(__file__).resolve().parents[3] / "artifacts" / "models" / "intent"
        if (fallback_dir / "router" / "meta.json").exists():
            model_dir = fallback_dir

    try:
        with temporary_env({"DISABLE_EXTERNAL_LLM": "true", "INTENT_BACKEND": "ml"}):
            predictor = IntentPredictor(model_source=model_dir, intent_backend="ml")
        if not predictor.has_ml_artifacts:
            return None, "NO_ML_ARTIFACTS: Không tìm thấy artifact ML local để suy luận offline."
        return predictor, None
    except ModuleNotFoundError as exc:
        missing = exc.name or "numpy/joblib/scikit-learn"
        return None, f"MISSING_DEP:{missing}"
    except Exception as exc:
        return None, f"LOAD_ERROR:{exc}"


def predict_offline(predictor: Any, text: str) -> Any:
    """Run offline ML prediction safely under DISABLE_EXTERNAL_LLM=true."""
    with temporary_env({"DISABLE_EXTERNAL_LLM": "true", "INTENT_BACKEND": "ml"}):
        return predictor.predict(text)


def build_env_warn_result(
    *,
    item_id: str,
    code: str,
    title: str,
    duration_ms: float,
    check_id: str,
    check_name: str,
    reason: str,
    dataset_source: str = "",
    specimens: Optional[List[TestingSpecimen]] = None,
) -> TestingItemResult:
    """Build an honest WARN result when a slim runtime lacks ML dependencies."""
    return TestingItemResult(
        item_id=item_id,
        code=code,
        title=title,
        group_id="t-behavioral",
        status="WARN",
        duration_ms=round(duration_ms, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Môi trường ML", "value": "Thiếu gói phụ thuộc"},
        ],
        checks=[
            TestingCheckRow(
                id=check_id,
                name=check_name,
                scope="Gateway / Offline Runtime",
                status="WARN",
                detail=reason,
                dataset_source=dataset_source,
                specimens=specimens or [],
            )
        ],
    )
