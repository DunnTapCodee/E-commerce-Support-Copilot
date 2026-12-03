"""T-05 (Data Leakage & Split Contamination Check) across train/prompt pools and benchmarks."""
from __future__ import annotations

import csv
from pathlib import Path
import re
import time
from typing import Dict, List, Optional, Sequence, Tuple

from contracts.schemas import get_system_now
from evaluation.testing_suite.contracts import (
    TestingCheckRow,
    TestingCheckStatus,
    TestingItemResult,
)
from evaluation.testing_suite.foundations.common import (
    aggregate_item_status,
    load_json_list,
    normalize_text,
    resolve_root,
    token_jaccard,
)


def _extract_few_shot_examples(classifier_path: Path) -> List[str]:
    if not classifier_path.exists():
        return []
    text = classifier_path.read_text(encoding="utf-8")
    examples: List[str] = []
    for segment in re.findall(r"ví dụ:\s*([^)\"]+)", text, flags=re.IGNORECASE):
        for phrase in re.findall(r"'([^']{4,})'", segment):
            examples.append(phrase.strip())
    return examples


def _read_csv_queries(csv_path: Path, candidate_cols: Sequence[str] = ("text", "query", "customer_query")) -> List[str]:
    if not csv_path.exists():
        return []
    queries: List[str] = []
    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            return []
        col = next((c for c in candidate_cols if c in reader.fieldnames), None)
        if not col:
            return []
        for row in reader:
            val = str(row.get(col) or "").strip()
            if val:
                queries.append(val)
    return queries


def _read_retrieval_json_queries(json_path: Path) -> List[str]:
    raw, err = load_json_list(json_path)
    if err or raw is None:
        return []
    return [
        str(item.get("query") or "").strip()
        for item in raw
        if isinstance(item, dict) and str(item.get("query") or "").strip()
    ]


def _compare_pools(
    train_texts: Sequence[str],
    eval_texts: Sequence[str],
    jaccard_threshold: float = 0.85,
) -> Tuple[List[str], List[str]]:
    train_norm = [
        (normalize_text(t), normalize_text(t, strip_accents_flag=True), t)
        for t in train_texts
        if normalize_text(t)
    ]
    train_exact_map: Dict[str, str] = {}
    for norm, norm_no_acc, raw in train_norm:
        train_exact_map.setdefault(norm, raw)
        train_exact_map.setdefault(norm_no_acc, raw)

    exact_hits: List[str] = []
    near_hits: List[str] = []

    for eval_raw in eval_texts:
        ev_norm = normalize_text(eval_raw)
        ev_no_acc = normalize_text(eval_raw, strip_accents_flag=True)
        if not ev_norm:
            continue
        if ev_norm in train_exact_map:
            exact_hits.append(f"Exact: '{eval_raw}' == '{train_exact_map[ev_norm]}'")
            continue
        if ev_no_acc in train_exact_map:
            exact_hits.append(f"Exact (bỏ dấu): '{eval_raw}' == '{train_exact_map[ev_no_acc]}'")
            continue

        for _tr_norm, tr_no_acc, tr_raw in train_norm:
            if len(ev_no_acc.split()) < 4 or len(tr_no_acc.split()) < 4:
                continue
            sim = token_jaccard(ev_no_acc, tr_no_acc)
            if sim >= jaccard_threshold:
                near_hits.append(f"Near ({sim:.2f}): '{eval_raw}' ~ '{tr_raw}'")
                break

    return exact_hits, near_hits


def run_t05_data_leakage(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Detect exact & near-duplicate overlap between training/few-shot pools and evaluation benchmarks."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)

    classifier_path = root / "services" / "intent_service" / "src" / "llm_classifier.py"
    cl_csv_path = root / "data" / "continual_learning_dataset.csv"
    few_shot_queries = _extract_few_shot_examples(classifier_path)
    cl_queries = _read_csv_queries(cl_csv_path, ("customer_query", "query", "text"))
    train_pool = few_shot_queries + cl_queries

    benchmark_sources: List[Tuple[str, str, List[str]]] = [
        (
            "t05-rag-eval",
            "Benchmark RAG hiện hành (data/retrieval_eval.json)",
            _read_retrieval_json_queries(root / "data" / "retrieval_eval.json"),
        ),
        (
            "t05-real-vi",
            "Tập tay tiếng Việt (data/eval/real_vi_handwritten.csv)",
            _read_csv_queries(root / "data" / "eval" / "real_vi_handwritten.csv"),
        ),
        (
            "t05-nlu-bm",
            "NLU Benchmark chuẩn (data/eval/nlu_benchmark.csv)",
            _read_csv_queries(root / "data" / "eval" / "nlu_benchmark.csv"),
        ),
    ]

    checks: List[TestingCheckRow] = [
        TestingCheckRow(
            id="t05-sources",
            name="Nguồn đối chiếu Train & Few-shot Prompt",
            scope="llm_classifier.py + continual_learning_dataset.csv",
            status="PASS" if train_pool else "WARN",
            detail=f"Đã nạp {len(few_shot_queries)} ví dụ few-shot prompt và {len(cl_queries)} mẫu log hội thoại.",
        )
    ]

    total_exact = 0
    total_near = 0
    pending_benchmarks = 0

    for cid, label, eval_queries in benchmark_sources:
        if not eval_queries:
            pending_benchmarks += 1
            checks.append(
                TestingCheckRow(
                    id=cid,
                    name=label,
                    scope="0 mẫu dữ liệu",
                    status="PENDING",
                    detail="Chưa có dữ liệu (tệp trống hoặc đang chờ nhóm bàn giao Benchmark đã kiểm duyệt).",
                )
            )
            continue

        exact_hits, near_hits = _compare_pools(train_pool, eval_queries)
        total_exact += len(exact_hits)
        total_near += len(near_hits)
        leaked = exact_hits + near_hits
        check_status: TestingCheckStatus = "FAIL" if leaked else "PASS"
        checks.append(
            TestingCheckRow(
                id=cid,
                name=label,
                scope=f"{len(eval_queries)} câu đánh giá vs {len(train_pool)} mẫu nguồn",
                status=check_status,
                detail=(
                    "CLEAN — 0 trùng khớp chính xác, 0 câu gần trùng (Jaccard >= 0.85)."
                    if not leaked
                    else f"LEAKAGE DETECTED — {len(exact_hits)} exact, {len(near_hits)} near-duplicate."
                ),
                evidence=leaked[:15],
            )
        )

    status = aggregate_item_status(checks)
    return TestingItemResult(
        item_id="t-05",
        code="T-05",
        title="Data Leakage & Split Check",
        group_id="t-foundations",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Mẫu nguồn Train/Prompt", "value": str(len(train_pool))},
            {"label": "Ca rò rỉ phát hiện", "value": str(total_exact + total_near)},
            {"label": "Benchmark chờ nạp", "value": str(pending_benchmarks)},
        ],
        checks=checks,
    )
