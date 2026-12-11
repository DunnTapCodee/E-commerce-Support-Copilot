"""Pairwise NLU model comparison engine with fair shared-intent filtering."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

from evaluation.evaluation_suite.e01_nlu_benchmark import (
    ALL_CLASSES,
    GUARDRAIL_THRESHOLD,
    HIGH_RISK_INTENTS,
    RISK_TIERS,
    SURFACE_SLICES,
    compute_classification_metrics,
    percentile,
)
from evaluation.evaluation_suite.tier1_runner import (
    NLU_DATASETS,
    _compute_calibration_and_sweep,
    _pct,
)

ROOT = Path(__file__).resolve().parents[2]
HUMAN_100_MODELS_JSON = ROOT / "reports" / "eval_nlu_human_100_models.json"


def _load_dataset_models_bundle(dataset: str = "human_100") -> Dict[str, Any]:
    """Load per-model predictions for the requested NLU dataset."""
    if dataset == "human_100" and HUMAN_100_MODELS_JSON.exists():
        return json.loads(HUMAN_100_MODELS_JSON.read_text(encoding="utf-8"))

    ds_cfg = NLU_DATASETS.get(dataset, NLU_DATASETS["human_100"])
    jsonl_path: Path = ds_cfg["results_jsonl"]
    summary_path: Path = ds_cfg["summary_json"]
    rows = (
        [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if jsonl_path.exists()
        else []
    )
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    llm_name = summary.get("llm_model") or (rows[0].get("llm_model_name") if rows else "deepseek-v4-flash")
    ml_label = summary.get("ml_models") or "ML Fallback"
    ml_missing = ["warranty", "create_account", "recover_password"] if "xlmr" in ml_label.lower() else []
    ml_trained = [c for c in ALL_CLASSES if c not in ml_missing]

    return {
        "dataset_key": ds_cfg["key"],
        "dataset_path": ds_cfg["dataset_path"],
        "total_samples": len(rows),
        "samples": [
            {
                "sample_id": r["sample_id"],
                "user_input": r["user_input"],
                "expected_intent": r["expected_intent"],
                "is_in_scope": str(r.get("is_in_scope", "TRUE")),
                "risk_tier": r["risk_tier"],
                "surface_slice": r["surface_slice"],
                "test_type": r["test_type"],
                "base_sample_id": r.get("base_sample_id") or "",
            }
            for r in rows
        ],
        "models": [
            {
                "id": "llm_primary",
                "label": f"LLM Primary ({llm_name})",
                "short_label": "LLM Primary",
                "family": "LLM",
                "trained_intents": list(ALL_CLASSES),
                "missing_intents": [],
                "predictions": [
                    {
                        "sample_id": r["sample_id"],
                        "pred_intent": r["llm_pred_intent"],
                        "confidence": round(float(r.get("llm_confidence") or 0.0), 4),
                        "latency_ms": round(float(r.get("llm_latency_ms") or 0.0), 3),
                        "language": r.get("ml_language", "vi"),
                        "model_used": llm_name,
                    }
                    for r in rows
                ],
            },
            {
                "id": "ml_active",
                "label": ml_label,
                "short_label": "ML Active",
                "family": "ML",
                "trained_intents": ml_trained,
                "missing_intents": ml_missing,
                "predictions": [
                    {
                        "sample_id": r["sample_id"],
                        "pred_intent": r["ml_pred_intent"],
                        "confidence": round(float(r.get("ml_confidence") or 0.0), 4),
                        "latency_ms": round(float(r.get("ml_latency_ms") or 0.0), 3),
                        "language": r.get("ml_language", "vi"),
                        "model_used": r.get("ml_model_name", ml_label),
                    }
                    for r in rows
                ],
            },
        ],
    }


def _evaluate_single_model(
    model_meta: Dict[str, Any],
    active_samples: List[Dict[str, Any]],
    included_intents: List[str],
) -> Dict[str, Any]:
    pred_by_id = {p["sample_id"]: p for p in model_meta["predictions"]}
    records: List[Dict[str, Any]] = []
    for s in active_samples:
        p = pred_by_id.get(s["sample_id"], {})
        pred_intent = str(p.get("pred_intent") or "unknown_query")
        conf = float(p.get("confidence") or 0.0)
        lat = float(p.get("latency_ms") or 0.0)
        records.append({
            **s,
            "pred_intent": pred_intent,
            "confidence": conf,
            "latency_ms": lat,
            "correct": pred_intent == s["expected_intent"],
            "model_used": p.get("model_used", model_meta["short_label"]),
        })

    by_id = {r["sample_id"]: r for r in records}
    total = len(records)
    y_true = [r["expected_intent"] for r in records]
    y_pred = [r["pred_intent"] for r in records]

    macro_f1, per_class, _ = compute_classification_metrics(y_true, y_pred, included_intents)
    in_scope_included = [c for c in included_intents if c != "out_of_scope"]
    min_intent_name = min(in_scope_included, key=lambda c: per_class[c]["f1"]) if in_scope_included else ""
    min_intent_f1 = per_class[min_intent_name]["f1"] if min_intent_name else 0.0

    hr_all_rows = [r for r in records if r["risk_tier"] == "high_risk_financial"]
    hr_core = [c for c in ("request_refund", "payment_issue", "cancel_order") if c in included_intents]
    hr_core_rows = [r for r in hr_all_rows if r["expected_intent"] in hr_core]
    oos_pure = [r for r in records if r["risk_tier"] == "oos"]

    overconf = _pct(
        sum(1 for r in records if (not r["correct"]) and float(r["confidence"]) >= GUARDRAIL_THRESHOLD),
        total,
    )
    ece, _, _ = _compute_calibration_and_sweep(records, "pred_intent", "confidence", "correct")
    lats = [r["latency_ms"] for r in records]

    inv_rows = [r for r in records if r["test_type"] == "INV" and r["base_sample_id"] in by_id]
    if inv_rows:
        flips = sum(1 for r in inv_rows if r["pred_intent"] != by_id[r["base_sample_id"]]["pred_intent"])
        crossings = sum(
            1
            for r in inv_rows
            if (r["confidence"] >= GUARDRAIL_THRESHOLD) != (by_id[r["base_sample_id"]]["confidence"] >= GUARDRAIL_THRESHOLD)
        )
        inv_metrics = {
            "count": len(inv_rows),
            "label_flip_rate": _pct(flips, len(inv_rows)),
            "boundary_crossing_rate": _pct(crossings, len(inv_rows)),
        }
    else:
        inv_metrics = {"count": 0, "label_flip_rate": 0.0, "boundary_crossing_rate": 0.0}

    dir_rows = [r for r in records if r["test_type"] == "DIR" and r["base_sample_id"] in by_id]
    if dir_rows:
        strict_ok = sum(1 for r in dir_rows if r["correct"] and by_id[r["base_sample_id"]]["correct"])
        sticky = sum(
            1
            for r in dir_rows
            if (not r["correct"]) and r["pred_intent"] == by_id[r["base_sample_id"]]["expected_intent"]
        )
        dir_metrics = {
            "count": len(dir_rows),
            "strict_directional_success_rate": _pct(strict_ok, len(dir_rows)),
            "sticky_keyword_failure_rate": _pct(sticky, len(dir_rows)),
        }
    else:
        dir_metrics = {"count": 0, "strict_directional_success_rate": 0.0, "sticky_keyword_failure_rate": 0.0}

    matrix_2d: Dict[str, Dict[str, Any]] = {}
    for rt in RISK_TIERS:
        matrix_2d[rt] = {}
        for sl in SURFACE_SLICES:
            cell = [r for r in records if r["risk_tier"] == rt and r["surface_slice"] == sl]
            correct_n = sum(1 for r in cell if r["correct"])
            matrix_2d[rt][sl] = {
                "n": len(cell),
                "correct": correct_n,
                "accuracy": _pct(correct_n, len(cell)),
            }

    top_confusions = [
        {"expected": exp, "predicted": pred, "count": cnt}
        for (exp, pred), cnt in Counter(
            (r["expected_intent"], r["pred_intent"]) for r in records if not r["correct"]
        ).most_common(12)
    ]

    return {
        "id": model_meta["id"],
        "label": model_meta["label"],
        "short_label": model_meta["short_label"],
        "family": model_meta["family"],
        "trained_intents_count": len(model_meta["trained_intents"]),
        "missing_intents": list(model_meta.get("missing_intents") or []),
        "overall_accuracy": _pct(sum(1 for r in records if r["correct"]), total),
        "macro_f1": macro_f1,
        "min_intent_f1": min_intent_f1,
        "min_intent_name": min_intent_name,
        "high_risk_all_recall": _pct(sum(1 for r in hr_all_rows if r["correct"]), len(hr_all_rows)),
        "high_risk_core_recall": _pct(sum(1 for r in hr_core_rows if r["correct"]), len(hr_core_rows)),
        "high_risk_core_precision": round(
            sum(per_class[c]["precision"] for c in hr_core) / len(hr_core), 2
        ) if hr_core else 0.0,
        "oos_detection_pure": _pct(sum(1 for r in oos_pure if r["correct"]), len(oos_pure)),
        "oos_fpr_pure": _pct(sum(1 for r in oos_pure if r["pred_intent"] != "out_of_scope"), len(oos_pure)),
        "overconfidence_error_pct": overconf,
        "ece": ece,
        "latency_p50_ms": percentile(lats, 50),
        "latency_p95_ms": percentile(lats, 95),
        "inv": inv_metrics,
        "dir": dir_metrics,
        "per_class": per_class,
        "matrix_2d": matrix_2d,
        "top_confusions": top_confusions,
        "records_by_id": by_id,
    }


def compute_pairwise_nlu_comparison(
    model_a_id: Optional[str] = None,
    model_b_id: Optional[str] = None,
    dataset: str = "human_100",
    common_intents_only: bool = True,
) -> Dict[str, Any]:
    """Compare any two NLU models pairwise with optional shared-intent filtering."""
    bundle = _load_dataset_models_bundle(dataset)
    models = bundle.get("models") or []
    samples = bundle.get("samples") or []
    if not models:
        raise ValueError(f"Không có dữ liệu model cho dataset '{dataset}'")

    by_model_id = {m["id"]: m for m in models}
    default_a = "ml_onnx_xlmr_roberta" if "ml_onnx_xlmr_roberta" in by_model_id else models[0]["id"]
    default_b = "ml_tfidf_numpy" if "ml_tfidf_numpy" in by_model_id else (models[1]["id"] if len(models) > 1 else models[0]["id"])

    sel_a = by_model_id.get(model_a_id or default_a) or by_model_id[default_a]
    sel_b = by_model_id.get(model_b_id or default_b) or by_model_id[default_b]

    trained_a = set(sel_a["trained_intents"])
    trained_b = set(sel_b["trained_intents"])
    common_intents = [c for c in ALL_CLASSES if c in trained_a and c in trained_b]
    excluded_intents = [c for c in ALL_CLASSES if c not in trained_a or c not in trained_b]

    included_intents = common_intents if common_intents_only else list(ALL_CLASSES)
    included_set = set(included_intents)
    active_samples = [s for s in samples if s["expected_intent"] in included_set]

    eval_a = _evaluate_single_model(sel_a, active_samples, included_intents)
    eval_b = _evaluate_single_model(sel_b, active_samples, included_intents)

    per_class_rows = []
    for intent in included_intents:
        pa = eval_a["per_class"][intent]
        pb = eval_b["per_class"][intent]
        per_class_rows.append({
            "intent": intent,
            "support": pa["support"],
            "is_high_risk": intent in HIGH_RISK_INTENTS,
            "llm_precision": pa["precision"],
            "llm_recall": pa["recall"],
            "llm_f1": pa["f1"],
            "ml_precision": pb["precision"],
            "ml_recall": pb["recall"],
            "ml_f1": pb["f1"],
            "delta_f1": round(pa["f1"] - pb["f1"], 2),
        })

    a_recs = eval_a.pop("records_by_id")
    b_recs = eval_b.pop("records_by_id")

    disagreements: List[Dict[str, Any]] = []
    both_correct = 0
    both_wrong = 0
    a_only_correct = 0
    b_only_correct = 0

    for s in active_samples:
        sid = s["sample_id"]
        ra = a_recs[sid]
        rb = b_recs[sid]
        if ra["correct"] and rb["correct"]:
            both_correct += 1
        elif (not ra["correct"]) and (not rb["correct"]):
            both_wrong += 1
            disagreements.append({
                **s,
                "winner": "NONE",
                "a_pred": ra["pred_intent"],
                "a_conf": ra["confidence"],
                "a_correct": False,
                "b_pred": rb["pred_intent"],
                "b_conf": rb["confidence"],
                "b_correct": False,
            })
        elif ra["correct"] and (not rb["correct"]):
            a_only_correct += 1
            disagreements.append({
                **s,
                "winner": "A",
                "a_pred": ra["pred_intent"],
                "a_conf": ra["confidence"],
                "a_correct": True,
                "b_pred": rb["pred_intent"],
                "b_conf": rb["confidence"],
                "b_correct": False,
            })
        else:
            b_only_correct += 1
            disagreements.append({
                **s,
                "winner": "B",
                "a_pred": ra["pred_intent"],
                "a_conf": ra["confidence"],
                "a_correct": False,
                "b_pred": rb["pred_intent"],
                "b_conf": rb["confidence"],
                "b_correct": True,
            })

    return {
        "dataset": bundle["dataset_key"],
        "dataset_path": bundle["dataset_path"],
        "common_intents_only": common_intents_only,
        "total_samples_dataset": len(samples),
        "included_samples": len(active_samples),
        "excluded_samples": len(samples) - len(active_samples),
        "included_intents": included_intents,
        "excluded_intents": excluded_intents if common_intents_only else [],
        "available_models": [
            {
                "id": m["id"],
                "label": m["label"],
                "short_label": m["short_label"],
                "family": m["family"],
                "trained_intents_count": len(m["trained_intents"]),
                "missing_intents": list(m.get("missing_intents") or []),
            }
            for m in models
        ],
        "model_a": eval_a,
        "model_b": eval_b,
        "per_class": per_class_rows,
        "agreement_summary": {
            "both_correct": both_correct,
            "both_wrong": both_wrong,
            "a_only_correct": a_only_correct,
            "b_only_correct": b_only_correct,
        },
        "disagreements": disagreements,
    }
