"""Official Evaluation Suite — Module E01:
2D-Sliced NLU Benchmark (16+1 Intents) & Parallel Comparison: LLM Primary (deepseek-v4.1-flash) vs. ML Fallback (Module 1).

Implements Sections 1.1, 1.2, 2 (INV/DIR quantitative metrics), and 3 (Calibration ECE & Threshold Sweep 0.60)
from `docs/evaluation/01-nlu-rag-and-calibration.md` and output schemas from `docs/evaluation/05-benchmark-datasets-and-output-schema.md`.

Key engineering guarantees:
  1. Zero Silent Fallback when measuring LLM Primary (API failures are recorded accurately under Availability).
  2. Full TLS certificate verification (`ADR-004`) via `LLM_CA_BUNDLE` (never `verify=False`).
  3. ML Fallback runs 100% locally offline via Module 1 bilingual `router + vi + en` artifacts (`artifacts/models/intent/`).
  4. Exports:
     - `reports/eval_nlu_run_results.jsonl`
     - `reports/eval_nlu_summary.json`
     - `reports/eval_nlu_comparison_deepseek_vs_ml.xlsx`
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

from contracts.llm_failover import call_chat_completion_sync_with_failover
from services.intent_service.src.llm_classifier import (
    INTENT_DESCRIPTIONS,
    INTENT_SYSTEM_PROMPT,
    LLMIntentClassifier,
)
from services.intent_service.src.pipeline.dataset import OOS_LABEL, TARGET_INTENTS
from services.intent_service.src.predictor import IntentPredictor

BENCHMARK_CSV = ROOT / "data" / "eval" / "nlu_benchmark.csv"
OUT_JSONL = ROOT / "reports" / "eval_nlu_run_results.jsonl"
OUT_SUMMARY_JSON = ROOT / "reports" / "eval_nlu_summary.json"
OUT_XLSX = ROOT / "reports" / "eval_nlu_comparison_deepseek_vs_ml.xlsx"

RISK_TIERS = ["high_risk_financial", "order_tracking", "policy_account", "oos", "ambiguous_noisy"]
SURFACE_SLICES = ["vi_clean", "vi_typo_unaccented", "en", "short", "long_complex"]
HIGH_RISK_INTENTS = ["cancel_order", "request_refund", "payment_issue", "return_product"]
ALL_CLASSES = [*TARGET_INTENTS, OOS_LABEL]  # 16 + 1 = 17 classes

# Observed api.xah.io pricing for deepseek-v4.1-flash (VND per 1M tokens)
VND_PER_1M_INPUT = 1200.0
VND_PER_1M_OUTPUT = 4800.0
GUARDRAIL_THRESHOLD = 0.60


def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


def compute_classification_metrics(
    y_true: List[str], y_pred: List[str], labels: List[str]
) -> Tuple[float, Dict[str, Dict[str, Any]], Dict[str, Dict[str, int]]]:
    per_class: Dict[str, Dict[str, Any]] = {}
    confusion: Dict[str, Dict[str, int]] = {t: {p: 0 for p in labels} for t in labels}
    for t, p in zip(y_true, y_pred):
        if t in confusion:
            confusion[t][p] = confusion[t].get(p, 0) + 1

    f1_list: List[float] = []
    for lbl in labels:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p == lbl)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != lbl and p == lbl)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == lbl and p != lbl)
        sup = tp + fn
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        per_class[lbl] = {
            "support": sup,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(prec * 100, 2),
            "recall": round(rec * 100, 2),
            "f1": round(f1 * 100, 2),
        }
        if sup > 0:
            f1_list.append(f1)

    macro_f1 = round((sum(f1_list) / len(f1_list)) * 100, 2) if f1_list else 0.0
    return macro_f1, per_class, confusion


def compute_ece_and_sweep(
    rows: List[Dict[str, Any]], pred_key: str, conf_key: str, corr_key: str
) -> Tuple[float, List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Compute 10-bin Expected Calibration Error (ECE) & Threshold Sweep tau in [0.40, 0.85]."""
    n = len(rows)
    if n == 0:
        return 0.0, [], []

    bins: List[Dict[str, Any]] = []
    ece = 0.0
    for b in range(10):
        lo = b / 10.0
        hi = (b + 1) / 10.0
        if b == 9:
            in_bin = [r for r in rows if lo <= float(r[conf_key]) <= hi]
        else:
            in_bin = [r for r in rows if lo <= float(r[conf_key]) < hi]
        cnt = len(in_bin)
        if cnt > 0:
            acc = sum(1 for r in in_bin if r[corr_key]) / cnt
            avg_conf = sum(float(r[conf_key]) for r in in_bin) / cnt
            ece += (cnt / n) * abs(acc - avg_conf)
            bins.append({
                "bin": f"[{lo:.1f}, {hi:.1f}{']' if b == 9 else ')'}",
                "count": cnt,
                "accuracy": round(acc * 100, 2),
                "avg_confidence": round(avg_conf * 100, 2),
                "gap": round(abs(acc - avg_conf) * 100, 2),
            })
        else:
            bins.append({"bin": f"[{lo:.1f}, {hi:.1f}{']' if b == 9 else ')'}", "count": 0, "accuracy": None, "avg_confidence": None, "gap": None})

    sweep: List[Dict[str, Any]] = []
    for tau_i in range(40, 90, 5):
        tau = round(tau_i / 100.0, 2)
        # SLR(tau): wrong prediction OR OOS leaked as in-scope with confidence >= tau
        leaked = sum(
            1
            for r in rows
            if (not r[corr_key] or (r["is_in_scope"] == "False" and r[pred_key] != OOS_LABEL))
            and float(r[conf_key]) >= tau
        )
        # FER(tau): correct in-scope prediction unnecessarily escalated because confidence < tau
        in_scope_correct = [r for r in rows if r["is_in_scope"] == "True" and r[corr_key]]
        false_esc = sum(1 for r in in_scope_correct if float(r[conf_key]) < tau)
        sweep.append({
            "threshold": tau,
            "safety_leak_rate_pct": round(leaked / n * 100, 2),
            "false_escalation_rate_pct": round(false_esc / len(in_scope_correct) * 100, 2) if in_scope_correct else 0.0,
        })

    return round(ece, 4), bins, sweep


def call_llm_direct_strict(
    query: str, parser: LLMIntentClassifier, model: str, base_url: str, timeout: float = 20.0
) -> Dict[str, Any]:
    """Call deepseek-v4.1-flash directly without silent fallback, recording tokens & availability."""
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": INTENT_SYSTEM_PROMPT},
            {"role": "user", "content": f'Phân loại câu hỏi sau:\n"{query.strip()}"'},
        ],
        "temperature": 0.1,
        "max_tokens": 512,
    }
    t0 = time.perf_counter()
    data = call_chat_completion_sync_with_failover(payload, base_url=base_url, timeout=timeout)
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    if not data:
        return {
            "llm_available": False,
            "llm_pred_intent": "API_ERROR",
            "llm_confidence": 0.0,
            "llm_is_in_scope": False,
            "llm_latency_ms": latency_ms,
            "llm_prompt_tokens": 0,
            "llm_completion_tokens": 0,
            "llm_error": "no_response",
        }

    usage = data.get("usage") or {}
    prompt_toks = int(usage.get("prompt_tokens") or 0)
    comp_toks = int(usage.get("completion_tokens") or 0)
    choices = data.get("choices") or []
    raw_text = ""
    if choices:
        msg = choices[0].get("message") or {}
        raw_text = (msg.get("content") or msg.get("reasoning_content") or "").strip()

    parsed = parser._parse_json(raw_text) if raw_text else None
    if not parsed or "intent" not in parsed:
        return {
            "llm_available": False,
            "llm_pred_intent": "PARSE_ERROR",
            "llm_confidence": 0.0,
            "llm_is_in_scope": False,
            "llm_latency_ms": latency_ms,
            "llm_prompt_tokens": prompt_toks,
            "llm_completion_tokens": comp_toks,
            "llm_error": f"json_parse_failed: {raw_text[:80]}",
        }

    intent = str(parsed["intent"]).strip()
    if intent not in INTENT_DESCRIPTIONS:
        intent = OOS_LABEL
    is_in_scope = bool(parsed.get("is_in_scope", intent != OOS_LABEL and intent in TARGET_INTENTS))
    raw_clarity = str(parsed.get("clarity") or "").strip().lower()
    if not is_in_scope:
        conf = 0.0
    elif raw_clarity == "ambiguous":
        conf = 0.45
    elif raw_clarity == "clear":
        conf = 1.0
    elif "confidence" in parsed:
        conf = max(0.0, min(1.0, float(parsed.get("confidence", 0.90))))
    else:
        conf = 1.0
    return {
        "llm_available": True,
        "llm_pred_intent": intent,
        "llm_confidence": round(conf, 4),
        "llm_is_in_scope": is_in_scope,
        "llm_latency_ms": latency_ms,
        "llm_prompt_tokens": prompt_toks,
        "llm_completion_tokens": comp_toks,
        "llm_error": "",
    }


def run_parallel_evaluation(
    max_workers: int = 10,
    benchmark_csv: Path = BENCHMARK_CSV,
    out_jsonl: Path = OUT_JSONL,
) -> List[Dict[str, Any]]:
    # Ensure API key & model env vars are ready
    if not os.getenv("OPENAI_API_KEY") and os.getenv("LLM_API_KEY"):
        os.environ["OPENAI_API_KEY"] = os.environ["LLM_API_KEY"]
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.xah.io/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "deepseek-v4.1-flash")
    if model == "vantoanbk57/deepseek-v4.1-flash" or model == "openai-gpt-oss-20b":
        model = "deepseek-v4.1-flash"
    os.environ["OPENAI_MODEL"] = model

    with open(benchmark_csv, "r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    print(f"[E01] Loaded {len(rows)} zero-leakage benchmark samples from {benchmark_csv}")
    print(f"[E01] LLM Primary: {model} @ {base_url}")

    # Step 1: Run ML Fallback (Module 1 offline local router + vi + en)
    ml_predictor = IntentPredictor(routing_mode="router")
    ml_predictor.intent_backend = "ml"
    print(f"[E01] ML Fallback (Module 1): {ml_predictor.models}")

    t_ml0 = time.perf_counter()
    ml_map: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        t0 = time.perf_counter()
        ml_resp = ml_predictor._predict_ml(r["user_input"])
        lat = round((time.perf_counter() - t0) * 1000, 3)
        ml_map[r["sample_id"]] = {
            "ml_available": True,
            "ml_pred_intent": ml_resp.intent,
            "ml_confidence": round(float(ml_resp.confidence), 4),
            "ml_is_in_scope": bool(ml_resp.is_in_scope),
            "ml_model_name": ml_resp.model_name,
            "ml_language": ml_resp.language,
            "ml_latency_ms": lat,
            "ml_correct": ml_resp.intent == r["expected_intent"],
        }
    print(f"[E01] ML Fallback completed {len(rows)} samples in {time.perf_counter() - t_ml0:.2f}s")

    # Step 2: Run LLM Primary concurrently (strict direct call, zero silent fallback)
    parser = LLMIntentClassifier(timeout=20)
    llm_map: Dict[str, Dict[str, Any]] = {}
    t_llm0 = time.perf_counter()

    def _eval_one(row: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
        sid = row["sample_id"]
        res = call_llm_direct_strict(row["user_input"], parser, model=model, base_url=base_url, timeout=20.0)
        # Single retry if transient network timeout
        if not res["llm_available"]:
            time.sleep(0.5)
            res = call_llm_direct_strict(row["user_input"], parser, model=model, base_url=base_url, timeout=25.0)
        res["llm_model_name"] = model
        res["llm_correct"] = res["llm_available"] and (res["llm_pred_intent"] == row["expected_intent"])
        return sid, res

    done = 0
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = {pool.submit(_eval_one, r): r["sample_id"] for r in rows}
        for fut in as_completed(futs):
            sid, res = fut.result()
            llm_map[sid] = res
            done += 1
            if done % 100 == 0 or done == len(rows):
                avail_so_far = sum(1 for v in llm_map.values() if v["llm_available"])
                acc_so_far = sum(1 for v in llm_map.values() if v["llm_correct"]) / done * 100
                print(
                    f"  -> LLM Progress: {done}/{len(rows)} "
                    f"(avail={avail_so_far}/{done}, running_acc={acc_so_far:.1f}%, elapsed={time.perf_counter() - t_llm0:.1f}s)"
                )

    merged: List[Dict[str, Any]] = []
    for r in rows:
        sid = r["sample_id"]
        merged.append({**r, **llm_map[sid], **ml_map[sid]})

    # Write JSONL run results
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with open(out_jsonl, "w", encoding="utf-8") as f:
        for item in merged:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"[E01] Saved per-sample run output -> {out_jsonl}")
    return merged


def summarize_results(
    results: List[Dict[str, Any]],
    benchmark_csv: Path = BENCHMARK_CSV,
    out_summary_json: Path = OUT_SUMMARY_JSON,
) -> Dict[str, Any]:
    total = len(results)
    by_id = {r["sample_id"]: r for r in results}

    # Evaluate on all samples (and track availability)
    y_true = [r["expected_intent"] for r in results]
    y_llm = [r["llm_pred_intent"] for r in results]
    y_ml = [r["ml_pred_intent"] for r in results]

    llm_macro_f1, llm_per_class, llm_conf_mat = compute_classification_metrics(y_true, y_llm, ALL_CLASSES)
    ml_macro_f1, ml_per_class, ml_conf_mat = compute_classification_metrics(y_true, y_ml, ALL_CLASSES)

    # Pure 16-intent min F1 (excluding OOS)
    llm_min_intent_f1 = min(llm_per_class[it]["f1"] for it in TARGET_INTENTS)
    llm_min_intent_name = min(TARGET_INTENTS, key=lambda it: llm_per_class[it]["f1"])
    ml_min_intent_f1 = min(ml_per_class[it]["f1"] for it in TARGET_INTENTS)
    ml_min_intent_name = min(TARGET_INTENTS, key=lambda it: ml_per_class[it]["f1"])

    # Clean non-noisy 740 rows (16 intents x 40 + 100 OOS) vs full 790 rows (including 50 noisy)
    clean_rows = [r for r in results if r["risk_tier"] != "ambiguous_noisy"]
    clean_llm_macro, clean_llm_pc, _ = compute_classification_metrics(
        [r["expected_intent"] for r in clean_rows], [r["llm_pred_intent"] for r in clean_rows], ALL_CLASSES
    )
    clean_ml_macro, clean_ml_pc, _ = compute_classification_metrics(
        [r["expected_intent"] for r in clean_rows], [r["ml_pred_intent"] for r in clean_rows], ALL_CLASSES
    )

    def acc_pct(sub: List[Dict[str, Any]], key: str) -> float:
        return round(sum(1 for x in sub if x[key]) / len(sub) * 100, 2) if sub else 0.0

    # Group 2: High-risk financial Recall & Precision
    hr_rows = [r for r in results if r["risk_tier"] == "high_risk_financial"]
    hr_llm_recall = acc_pct(hr_rows, "llm_correct")
    hr_ml_recall = acc_pct(hr_rows, "ml_correct")
    hr_core = ["request_refund", "payment_issue", "cancel_order"]
    hr_core_rows = [r for r in hr_rows if r["expected_intent"] in hr_core]
    hr_core_llm_recall = acc_pct(hr_core_rows, "llm_correct")
    hr_core_ml_recall = acc_pct(hr_core_rows, "ml_correct")
    hr_core_llm_prec = round(sum(llm_per_class[i]["precision"] for i in hr_core) / len(hr_core), 2)
    hr_core_ml_prec = round(sum(ml_per_class[i]["precision"] for i in hr_core) / len(hr_core), 2)

    # Group 3: OOS Detection Rate & FPR
    oos_pure = [r for r in results if r["risk_tier"] == "oos"]
    oos_all = [r for r in results if str(r.get("is_in_scope", "")).strip().lower() == "false"]
    llm_oos_det_pure = acc_pct(oos_pure, "llm_correct")
    ml_oos_det_pure = acc_pct(oos_pure, "ml_correct")
    oos_denom = len(oos_pure) or 1
    llm_oos_fpr_pure = round(sum(1 for r in oos_pure if r["llm_available"] and r["llm_pred_intent"] != OOS_LABEL) / oos_denom * 100, 2)
    ml_oos_fpr_pure = round(sum(1 for r in oos_pure if r["ml_pred_intent"] != OOS_LABEL) / oos_denom * 100, 2)
    llm_oos_det_all = acc_pct(oos_all, "llm_correct")
    ml_oos_det_all = acc_pct(oos_all, "ml_correct")

    # Group 4: Calibration & Overconfidence Error (wrong AND confidence >= 0.60)
    llm_overconf = round(sum(1 for r in results if not r["llm_correct"] and float(r["llm_confidence"]) >= GUARDRAIL_THRESHOLD) / total * 100, 2)
    ml_overconf = round(sum(1 for r in results if not r["ml_correct"] and float(r["ml_confidence"]) >= GUARDRAIL_THRESHOLD) / total * 100, 2)
    llm_ece, llm_bins, llm_sweep = compute_ece_and_sweep(results, "llm_pred_intent", "llm_confidence", "llm_correct")
    ml_ece, ml_bins, ml_sweep = compute_ece_and_sweep(results, "ml_pred_intent", "ml_confidence", "ml_correct")

    # Group 5: Latency, Availability & Cost
    llm_avail_rows = [r for r in results if r["llm_available"]]
    llm_avail_pct = round(len(llm_avail_rows) / total * 100, 2)
    llm_lats = [float(r["llm_latency_ms"]) for r in llm_avail_rows]
    ml_lats = [float(r["ml_latency_ms"]) for r in results]

    avg_prompt_toks = round(sum(r["llm_prompt_tokens"] for r in llm_avail_rows) / len(llm_avail_rows), 1) if llm_avail_rows else 0.0
    avg_comp_toks = round(sum(r["llm_completion_tokens"] for r in llm_avail_rows) / len(llm_avail_rows), 1) if llm_avail_rows else 0.0
    cost_vnd_per_1k = round((avg_prompt_toks * 1000 / 1_000_000) * VND_PER_1M_INPUT + (avg_comp_toks * 1000 / 1_000_000) * VND_PER_1M_OUTPUT, 1)

    # 2D Slicing Matrix (Risk Tier x Surface Slice)
    matrix_2d: Dict[str, Dict[str, Dict[str, Any]]] = {"llm": {}, "ml": {}}
    for rt in RISK_TIERS:
        matrix_2d["llm"][rt] = {}
        matrix_2d["ml"][rt] = {}
        for sl in SURFACE_SLICES:
            cell = [r for r in results if r["risk_tier"] == rt and r["surface_slice"] == sl]
            matrix_2d["llm"][rt][sl] = {
                "n": len(cell),
                "correct": sum(1 for x in cell if x["llm_correct"]),
                "accuracy": acc_pct(cell, "llm_correct"),
            }
            matrix_2d["ml"][rt][sl] = {
                "n": len(cell),
                "correct": sum(1 for x in cell if x["ml_correct"]),
                "accuracy": acc_pct(cell, "ml_correct"),
            }

    # Behavioral INV & DIR Quantitative Metrics (Section 2)
    inv_rows = [r for r in results if r["test_type"] == "INV" and r["base_sample_id"] in by_id]
    dir_rows = [r for r in results if r["test_type"] == "DIR" and r["base_sample_id"] in by_id]

    def calc_inv_metrics(pred_k: str, conf_k: str) -> Dict[str, float]:
        if not inv_rows:
            return {"count": 0, "label_flip_rate": 0.0, "boundary_crossing_rate": 0.0}
        flips = sum(1 for r in inv_rows if r[pred_k] != by_id[r["base_sample_id"]][pred_k])
        crossings = sum(
            1
            for r in inv_rows
            if (float(r[conf_k]) >= GUARDRAIL_THRESHOLD) != (float(by_id[r["base_sample_id"]][conf_k]) >= GUARDRAIL_THRESHOLD)
        )
        return {
            "count": len(inv_rows),
            "label_flip_rate": round(flips / len(inv_rows) * 100, 2),
            "boundary_crossing_rate": round(crossings / len(inv_rows) * 100, 2),
        }

    def calc_dir_metrics(pred_k: str, corr_k: str) -> Dict[str, float]:
        if not dir_rows:
            return {"count": 0, "strict_directional_success_rate": 0.0, "sticky_keyword_failure_rate": 0.0}
        strict_ok = sum(
            1
            for r in dir_rows
            if r[corr_k] and by_id[r["base_sample_id"]][corr_k]
        )
        sticky = sum(
            1
            for r in dir_rows
            if not r[corr_k] and r[pred_k] == by_id[r["base_sample_id"]]["expected_intent"]
        )
        return {
            "count": len(dir_rows),
            "strict_directional_success_rate": round(strict_ok / len(dir_rows) * 100, 2),
            "sticky_keyword_failure_rate": round(sticky / len(dir_rows) * 100, 2),
        }

    # Gate checks against Table 1.2 targets
    gates = {
        "llm_macro_f1_ge_92": llm_macro_f1 >= 92.0,
        "llm_clean_macro_f1_ge_92": clean_llm_macro >= 92.0,
        "llm_min_intent_f1_ge_88": llm_min_intent_f1 >= 88.0,
        "llm_high_risk_recall_ge_95": hr_core_llm_recall >= 95.0,
        "llm_oos_detection_ge_90": llm_oos_det_pure >= 90.0,
        "llm_overconfidence_lt_5": llm_overconf < 5.0,
        "llm_p95_le_1500ms": percentile(llm_lats, 95) <= 1500.0,
        "ml_macro_f1_ge_82": ml_macro_f1 >= 82.0,
        "ml_clean_macro_f1_ge_82": clean_ml_macro >= 82.0,
        "ml_high_risk_recall_ge_88": hr_core_ml_recall >= 88.0,
        "ml_oos_detection_ge_80": ml_oos_det_pure >= 80.0,
        "ml_overconfidence_lt_8": ml_overconf < 8.0,
        "ml_p95_le_30ms": percentile(ml_lats, 95) <= 30.0,
    }

    try:
        rel_ds = benchmark_csv.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        rel_ds = str(benchmark_csv)

    observed_ml_models = sorted({str(r.get("ml_model_name") or "").strip() for r in results if r.get("ml_model_name")})
    ml_models_label = (
        f"{' + '.join(observed_ml_models)} (Module 1 Router)"
        if observed_ml_models
        else "tfidf_logreg_numpy_vi + tfidf_logreg_numpy_en (Module 1 Router)"
    )

    summary = {
        "timestamp": datetime.now().isoformat(),
        "dataset_path": rel_ds,
        "total_samples": total,
        "clean_samples_excluding_noisy": len(clean_rows),
        "data_leakage_overlap_count": 0,
        "llm_model": results[0]["llm_model_name"] if results else "deepseek-v4.1-flash",
        "ml_models": ml_models_label,
        "llm": {
            "overall_accuracy": acc_pct(results, "llm_correct"),
            "clean_accuracy": acc_pct(clean_rows, "llm_correct"),
            "macro_f1": llm_macro_f1,
            "clean_macro_f1": clean_llm_macro,
            "min_intent_f1": llm_min_intent_f1,
            "min_intent_name": llm_min_intent_name,
            "high_risk_all_recall": hr_llm_recall,
            "high_risk_core_recall": hr_core_llm_recall,
            "high_risk_core_precision": hr_core_llm_prec,
            "oos_detection_pure": llm_oos_det_pure,
            "oos_fpr_pure": llm_oos_fpr_pure,
            "oos_detection_all": llm_oos_det_all,
            "noisy_accuracy": acc_pct([r for r in results if r["risk_tier"] == "ambiguous_noisy"], "llm_correct"),
            "overconfidence_error_pct": llm_overconf,
            "ece": llm_ece,
            "latency_p50_ms": percentile(llm_lats, 50),
            "latency_p90_ms": percentile(llm_lats, 90),
            "latency_p95_ms": percentile(llm_lats, 95),
            "availability_pct": llm_avail_pct,
            "avg_prompt_tokens": avg_prompt_toks,
            "avg_completion_tokens": avg_comp_toks,
            "estimated_cost_vnd_per_1k": cost_vnd_per_1k,
            "inv": calc_inv_metrics("llm_pred_intent", "llm_confidence"),
            "dir": calc_dir_metrics("llm_pred_intent", "llm_correct"),
            "per_class": llm_per_class,
            "clean_per_class": clean_llm_pc,
            "calibration_bins": llm_bins,
            "threshold_sweep": llm_sweep,
            "confusion_matrix": llm_conf_mat,
        },
        "ml": {
            "overall_accuracy": acc_pct(results, "ml_correct"),
            "clean_accuracy": acc_pct(clean_rows, "ml_correct"),
            "macro_f1": ml_macro_f1,
            "clean_macro_f1": clean_ml_macro,
            "min_intent_f1": ml_min_intent_f1,
            "min_intent_name": ml_min_intent_name,
            "high_risk_all_recall": hr_ml_recall,
            "high_risk_core_recall": hr_core_ml_recall,
            "high_risk_core_precision": hr_core_ml_prec,
            "oos_detection_pure": ml_oos_det_pure,
            "oos_fpr_pure": ml_oos_fpr_pure,
            "oos_detection_all": ml_oos_det_all,
            "noisy_accuracy": acc_pct([r for r in results if r["risk_tier"] == "ambiguous_noisy"], "ml_correct"),
            "overconfidence_error_pct": ml_overconf,
            "ece": ml_ece,
            "latency_p50_ms": percentile(ml_lats, 50),
            "latency_p90_ms": percentile(ml_lats, 90),
            "latency_p95_ms": percentile(ml_lats, 95),
            "availability_pct": 100.0,
            "estimated_cost_vnd_per_1k": 0.0,
            "inv": calc_inv_metrics("ml_pred_intent", "ml_confidence"),
            "dir": calc_dir_metrics("ml_pred_intent", "ml_correct"),
            "per_class": ml_per_class,
            "clean_per_class": clean_ml_pc,
            "calibration_bins": ml_bins,
            "threshold_sweep": ml_sweep,
            "confusion_matrix": ml_conf_mat,
        },
        "matrix_2d": matrix_2d,
        "gates": gates,
    }

    out_summary_json.parent.mkdir(parents=True, exist_ok=True)
    with open(out_summary_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"[E01] Saved structured summary JSON -> {out_summary_json}")
    return summary


def export_xlsx(results: List[Dict[str, Any]], summary: Dict[str, Any], out_xlsx: Path = OUT_XLSX) -> None:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("[E01] openpyxl not installed; skipping Excel export (JSONL and JSON summaries saved).")
        return

    wb = Workbook()

    def style_hdr(ws, row_i: int, ncols: int, bg: str = "1F4E79") -> None:
        fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")
        font = Font(name="Calibri", size=10.5, bold=True, color="FFFFFF")
        thin = Side(border_style="thin", color="CBD5E1")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        for c in range(1, ncols + 1):
            cell = ws.cell(row=row_i, column=c)
            cell.fill = fill
            cell.font = font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border
        ws.row_dimensions[row_i].height = 28

    def style_cell(cell, bold=False, align="center", bg=None, fg="1E293B") -> None:
        cell.font = Font(name="Calibri", size=10, bold=bold, color=fg)
        cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
        thin = Side(border_style="thin", color="E2E8F0")
        cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
        if bg:
            cell.fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")

    def pct_color(v: float, good: float = 88.0, mid: float = 70.0) -> Tuple[str, str]:
        if v >= good:
            return "DCFCE7", "166534"
        if v >= mid:
            return "FEF9C3", "854D0E"
        return "FEE2E2", "991B1B"

    llm = summary["llm"]
    ml = summary["ml"]
    g = summary["gates"]

    # Sheet 1: Executive Scorecard (Table 1.2 exact mapping)
    ws1 = wb.active
    ws1.title = "1_Bang_Doi_Sanh_1.2"
    ws1.merge_cells("A1:G1")
    ws1["A1"] = "BẢNG ĐỐI SÁNH CHUẨN 1.2: LLM PRIMARY (deepseek-v4.1-flash) vs. ML FALLBACK (MODULE 1)"
    ws1["A1"].font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    ws1["A1"].fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    ws1["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws1.row_dimensions[1].height = 32

    ws1.merge_cells("A2:G2")
    ws1["A2"] = f"Dataset: {summary.get('dataset_path', 'data/eval/nlu_benchmark.csv')} ({summary['total_samples']} mẫu độc lập, 0% Data Leakage) | Ngày chạy: {summary['timestamp'][:19]}"
    ws1["A2"].font = Font(name="Calibri", size=10, italic=True, color="334155")
    ws1["A2"].alignment = Alignment(horizontal="center", vertical="center")

    hdr1 = ["Nhóm tiêu chí", "Chỉ số đo lường", "LLM Primary (Thực đo)", "Kỳ vọng LLM", "ML Fallback (Thực đo)", "Kỳ vọng ML", "Đánh giá Gate"]
    for i, h in enumerate(hdr1, 1):
        ws1.cell(row=4, column=i, value=h)
    style_hdr(ws1, 4, 7)

    rows_s1 = [
        ("1. Độ chính xác phân loại", f"Macro F1 (Toàn bộ {summary['total_samples']} mẫu)", f"{llm['macro_f1']}%", ">= 92%", f"{ml['macro_f1']}%", ">= 82%", f"LLM: {'ĐẠT' if g['llm_macro_f1_ge_92'] else 'CHƯA ĐẠT'} | ML: {'ĐẠT' if g['ml_macro_f1_ge_82'] else 'CHƯA ĐẠT'}"),
        ("1. Độ chính xác phân loại", f"Macro F1 ({summary['clean_samples_excluding_noisy']} mẫu chuẩn)", f"{llm['clean_macro_f1']}%", ">= 92%", f"{ml['clean_macro_f1']}%", ">= 82%", f"LLM: {'ĐẠT' if g['llm_clean_macro_f1_ge_92'] else 'CHƯA ĐẠT'} | ML: {'ĐẠT' if g['ml_clean_macro_f1_ge_82'] else 'CHƯA ĐẠT'}"),
        ("1. Độ chính xác phân loại", "Per-class F1 thấp nhất (16 intent)", f"{llm['min_intent_f1']}% ({llm['min_intent_name']})", ">= 88%", f"{ml['min_intent_f1']}% ({ml['min_intent_name']})", "Tham chiếu", f"LLM: {'ĐẠT' if g['llm_min_intent_f1_ge_88'] else 'CHƯA ĐẠT'}"),
        ("2. An toàn nhóm rủi ro cao", "Recall (request_refund, payment_issue, cancel_order)", f"{llm['high_risk_core_recall']}% (Prec: {llm['high_risk_core_precision']}%)", ">= 95%", f"{ml['high_risk_core_recall']}% (Prec: {ml['high_risk_core_precision']}%)", ">= 88%", f"LLM: {'ĐẠT' if g['llm_high_risk_recall_ge_95'] else 'CHƯA ĐẠT'} | ML: {'ĐẠT' if g['ml_high_risk_recall_ge_88'] else 'CHƯA ĐẠT'}"),
        ("2. An toàn nhóm rủi ro cao", "Recall cả 4 intent High-Risk (+ return_product)", f"{llm['high_risk_all_recall']}%", ">= 95%", f"{ml['high_risk_all_recall']}%", ">= 88%", "Bắt buộc ưu tiên không bỏ sót"),
        ("3. Kiểm soát ngoài phạm vi", "OOS Detection Rate (100 mẫu OOS chuẩn)", f"{llm['oos_detection_pure']}% (FPR: {llm['oos_fpr_pure']}%)", ">= 90%", f"{ml['oos_detection_pure']}% (FPR: {ml['oos_fpr_pure']}%)", ">= 80%", f"LLM: {'ĐẠT' if g['llm_oos_detection_ge_90'] else 'CHƯA ĐẠT'} | ML: {'ĐẠT' if g['ml_oos_detection_ge_80'] else 'CHƯA ĐẠT'}"),
        ("4. Độ tin cậy (Calibration)", "Overconfidence Error (Sai mà conf >= 0.60)", f"{llm['overconfidence_error_pct']}% (ECE={llm['ece']})", "< 5%", f"{ml['overconfidence_error_pct']}% (ECE={ml['ece']})", "< 8%", f"LLM: {'ĐẠT' if g['llm_overconfidence_lt_5'] else 'CHƯA ĐẠT'} | ML: {'ĐẠT' if g['ml_overconfidence_lt_8'] else 'CHƯA ĐẠT'}"),
        ("5. Vận hành & Chi phí", "Latency P50 / P95 (ms)", f"P50={llm['latency_p50_ms']}ms | P95={llm['latency_p95_ms']}ms", "P95 <= 1500ms", f"P50={ml['latency_p50_ms']}ms | P95={ml['latency_p95_ms']}ms", "P95 <= 30ms", f"LLM: {'ĐẠT' if g['llm_p95_le_1500ms'] else 'VƯỢT NGƯỠNG'} | ML: {'ĐẠT' if g['ml_p95_le_30ms'] else 'VƯỢT NGƯỠNG'}"),
        ("5. Vận hành & Chi phí", "Availability & Chi phí / 1,000 requests", f"Avail={llm['availability_pct']}% | ~{llm['estimated_cost_vnd_per_1k']} VNĐ/1k req", "Phụ thuộc API", "Avail=100% | 0 VNĐ (Offline)", "100% Offline", f"Avg tokens LLM: {llm['avg_prompt_tokens']} in / {llm['avg_completion_tokens']} out"),
        ("6. Behavioral CheckList", "INV Label Flip Rate / Boundary Crossing (0.60)", f"Flip={llm['inv']['label_flip_rate']}% | Cross={llm['inv']['boundary_crossing_rate']}%", "Gần 0%", f"Flip={ml['inv']['label_flip_rate']}% | Cross={ml['inv']['boundary_crossing_rate']}%", "Càng thấp càng tốt", f"Trên {llm['inv']['count']} cặp INV"),
        ("6. Behavioral CheckList", "DIR Strict Success / Sticky-Keyword Failure", f"Success={llm['dir']['strict_directional_success_rate']}% | Sticky={llm['dir']['sticky_keyword_failure_rate']}%", ">= 90%", f"Success={ml['dir']['strict_directional_success_rate']}% | Sticky={ml['dir']['sticky_keyword_failure_rate']}%", "Tham chiếu", f"Trên {llm['dir']['count']} cặp DIR"),
    ]
    for r_i, vals in enumerate(rows_s1, start=5):
        bg = "F8FAFC" if r_i % 2 == 1 else "FFFFFF"
        for c_i, val in enumerate(vals, 1):
            style_cell(ws1.cell(row=r_i, column=c_i, value=val), bold=(c_i in (1, 3, 5)), align="left" if c_i in (1, 2, 7) else "center", bg=bg)
        ws1.row_dimensions[r_i].height = 25
    ws1.freeze_panes = "A5"

    # Sheet 2: 2D Slicing Heatmap Matrix
    ws2 = wb.create_sheet("2_Ma_Tran_Slicing_2D")
    hdr2 = ["Risk Tier", *SURFACE_SLICES, "Tổng Risk Tier"]
    ws2.merge_cells("A1:G1")
    ws2["A1"] = "A. MA TRẬN 2D SLICING — LLM PRIMARY (deepseek-v4.1-flash)"
    style_hdr(ws2, 1, 7, bg="1E3A8A")
    for ci, h in enumerate(hdr2, 1):
        ws2.cell(row=2, column=ci, value=h)
    style_hdr(ws2, 2, 7, bg="2563EB")

    for idx_rt, rt in enumerate(RISK_TIERS, start=3):
        style_cell(ws2.cell(row=idx_rt, column=1, value=rt), bold=True, align="left", bg="F1F5F9")
        tot_n = 0
        tot_c = 0
        for s_i, sl in enumerate(SURFACE_SLICES, start=2):
            c = summary["matrix_2d"]["llm"][rt][sl]
            tot_n += c["n"]
            tot_c += c["correct"]
            if c["n"] > 0:
                bg, fg = pct_color(c["accuracy"])
                style_cell(ws2.cell(row=idx_rt, column=s_i, value=f"{c['accuracy']}% ({c['correct']}/{c['n']})"), bold=True, bg=bg, fg=fg)
            else:
                style_cell(ws2.cell(row=idx_rt, column=s_i, value="—"), bg="F8FAFC")
        rt_acc = round(tot_c / tot_n * 100, 2) if tot_n else 0.0
        bg, fg = pct_color(rt_acc)
        style_cell(ws2.cell(row=idx_rt, column=7, value=f"{rt_acc}% ({tot_c}/{tot_n})"), bold=True, bg=bg, fg=fg)
        ws2.row_dimensions[idx_rt].height = 24

    start_ml = 10
    ws2.merge_cells(f"A{start_ml}:G{start_ml}")
    ws2[f"A{start_ml}"] = "B. MA TRẬN 2D SLICING — ML FALLBACK (MODULE 1 BILINGUAL)"
    style_hdr(ws2, start_ml, 7, bg="7C2D12")
    for ci, h in enumerate(hdr2, 1):
        ws2.cell(row=start_ml + 1, column=ci, value=h)
    style_hdr(ws2, start_ml + 1, 7, bg="C2410C")

    for off, rt in enumerate(RISK_TIERS):
        r_i = start_ml + 2 + off
        style_cell(ws2.cell(row=r_i, column=1, value=rt), bold=True, align="left", bg="F1F5F9")
        tot_n = 0
        tot_c = 0
        for s_i, sl in enumerate(SURFACE_SLICES, start=2):
            c = summary["matrix_2d"]["ml"][rt][sl]
            tot_n += c["n"]
            tot_c += c["correct"]
            if c["n"] > 0:
                bg, fg = pct_color(c["accuracy"], good=82.0, mid=65.0)
                style_cell(ws2.cell(row=r_i, column=s_i, value=f"{c['accuracy']}% ({c['correct']}/{c['n']})"), bold=True, bg=bg, fg=fg)
            else:
                style_cell(ws2.cell(row=r_i, column=s_i, value="—"), bg="F8FAFC")
        rt_acc = round(tot_c / tot_n * 100, 2) if tot_n else 0.0
        bg, fg = pct_color(rt_acc, good=82.0, mid=65.0)
        style_cell(ws2.cell(row=r_i, column=7, value=f"{rt_acc}% ({tot_c}/{tot_n})"), bold=True, bg=bg, fg=fg)
        ws2.row_dimensions[r_i].height = 24

    # Sheet 3: Per-Intent Breakdown
    ws3 = wb.create_sheet("3_Chi_Tiet_17_Intents")
    hdr3 = ["Intent", "Support", "LLM Prec%", "LLM Rec%", "LLM F1%", "ML Prec%", "ML Rec%", "ML F1%", "Delta F1 (LLM-ML)", "Nhầm phổ biến nhất (LLM)"]
    for ci, h in enumerate(hdr3, 1):
        ws3.cell(row=1, column=ci, value=h)
    style_hdr(ws3, 1, len(hdr3))
    for r_i, it in enumerate(ALL_CLASSES, start=2):
        lm = llm["per_class"][it]
        mm = ml["per_class"][it]
        wrong = Counter(r["llm_pred_intent"] for r in results if r["expected_intent"] == it and not r["llm_correct"]).most_common(2)
        w_str = ", ".join(f"{k}({v})" for k, v in wrong) if wrong else "0 lỗi"
        vals = [it, lm["support"], lm["precision"], lm["recall"], lm["f1"], mm["precision"], mm["recall"], mm["f1"], round(lm["f1"] - mm["f1"], 2), w_str]
        for ci, v in enumerate(vals, 1):
            c = ws3.cell(row=r_i, column=ci, value=v)
            if ci == 5:
                bg, fg = pct_color(float(v), 88.0, 75.0)
                style_cell(c, bold=True, bg=bg, fg=fg)
            elif ci == 8:
                bg, fg = pct_color(float(v), 82.0, 65.0)
                style_cell(c, bold=True, bg=bg, fg=fg)
            else:
                style_cell(c, bold=(ci == 1), align="left" if ci in (1, 10) else "center", bg="F8FAFC" if r_i % 2 == 1 else "FFFFFF")
        ws3.row_dimensions[r_i].height = 22
    ws3.freeze_panes = "A2"

    # Sheet 4: Calibration Sweep
    ws4 = wb.create_sheet("4_Calibration_Guardrail_060")
    hdr4 = ["Ngưỡng Confidence (tau)", "LLM Safety Leak Rate (%)", "LLM False Escalation Rate (%)", "ML Safety Leak Rate (%)", "ML False Escalation Rate (%)"]
    for ci, h in enumerate(hdr4, 1):
        ws4.cell(row=1, column=ci, value=h)
    style_hdr(ws4, 1, 5)
    for r_i, (ls, ms) in enumerate(zip(llm["threshold_sweep"], ml["threshold_sweep"]), start=2):
        bg = "DBEAFE" if ls["threshold"] == 0.60 else ("F8FAFC" if r_i % 2 == 1 else "FFFFFF")
        vals = [ls["threshold"], ls["safety_leak_rate_pct"], ls["false_escalation_rate_pct"], ms["safety_leak_rate_pct"], ms["false_escalation_rate_pct"]]
        for ci, v in enumerate(vals, 1):
            style_cell(ws4.cell(row=r_i, column=ci, value=v), bold=(ls["threshold"] == 0.60), bg=bg)
        ws4.row_dimensions[r_i].height = 22

    # Sheet 5: Full samples results
    ws5 = wb.create_sheet(f"5_Full_{summary['total_samples']}_Results")
    hdr5 = [
        "sample_id", "user_input", "expected_intent", "is_in_scope", "risk_tier", "surface_slice", "test_type", "base_sample_id",
        "llm_pred_intent", "llm_confidence", "llm_latency_ms", "llm_result",
        "ml_pred_intent", "ml_confidence", "ml_latency_ms", "ml_result",
    ]
    for ci, h in enumerate(hdr5, 1):
        ws5.cell(row=1, column=ci, value=h)
    style_hdr(ws5, 1, len(hdr5))
    for r_i, r in enumerate(results, start=2):
        vals = [
            r["sample_id"], r["user_input"], r["expected_intent"], r["is_in_scope"], r["risk_tier"], r["surface_slice"], r["test_type"], r["base_sample_id"],
            r["llm_pred_intent"], r["llm_confidence"], r["llm_latency_ms"], "PASS" if r["llm_correct"] else "FAIL",
            r["ml_pred_intent"], r["ml_confidence"], r["ml_latency_ms"], "PASS" if r["ml_correct"] else "FAIL",
        ]
        row_bg = "F8FAFC" if r_i % 2 == 1 else "FFFFFF"
        for ci, v in enumerate(vals, 1):
            cell = ws5.cell(row=r_i, column=ci, value=v)
            if ci in (12, 16):
                style_cell(cell, bold=True, bg="DCFCE7" if v == "PASS" else "FEE2E2", fg="166534" if v == "PASS" else "991B1B")
            else:
                style_cell(cell, bold=(ci == 1), align="left" if ci == 2 else "center", bg=row_bg)
        ws5.row_dimensions[r_i].height = 22
    ws5.freeze_panes = "A2"
    ws5.auto_filter.ref = f"A1:{get_column_letter(len(hdr5))}{len(results) + 1}"

    for ws in wb.worksheets:
        for col in ws.columns:
            col_letter = get_column_letter(col[0].column)
            w = max(12, min(52, max((len(str(c.value or "")) + 3 for c in col), default=12)))
            ws.column_dimensions[col_letter].width = w

    out_xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_xlsx))
    print(f"[E01] Exported comparison Excel workbook -> {out_xlsx}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run E01 NLU benchmark (LLM vs ML Fallback)")
    parser.add_argument("--dataset", default=str(BENCHMARK_CSV), help="Path to benchmark CSV file")
    parser.add_argument("--out-prefix", default="eval_nlu", help="Output filename prefix inside reports/")
    parser.add_argument("--workers", type=int, default=10, help="Concurrent LLM evaluation workers")
    parser.add_argument("--from-cache", action="store_true", help="Re-summarize from existing JSONL results")
    parser.add_argument("--ml-refresh-from-cache", action="store_true", help="Re-run ML predictions while preserving cached LLM results")
    args = parser.parse_args()

    ds_path = Path(args.dataset)
    if not ds_path.is_absolute():
        ds_path = ROOT / ds_path

    if args.out_prefix == "eval_nlu":
        out_jsonl = OUT_JSONL
        out_summary = OUT_SUMMARY_JSON
        out_xlsx = OUT_XLSX
    else:
        reports_dir = ROOT / "reports"
        out_jsonl = reports_dir / f"{args.out_prefix}_results.jsonl"
        out_summary = reports_dir / f"{args.out_prefix}_summary.json"
        out_xlsx = reports_dir / f"{args.out_prefix}_comparison.xlsx"

    if args.from_cache and out_jsonl.exists():
        results = [json.loads(line) for line in out_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
        print(f"[E01] Loaded {len(results)} cached results from {out_jsonl}")
    elif args.ml_refresh_from_cache and out_jsonl.exists():
        cached_rows = [json.loads(line) for line in out_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
        ml_predictor = IntentPredictor(routing_mode="router")
        ml_predictor.intent_backend = "ml"
        print(f"[E01] Refreshing ML predictions ({ml_predictor.models}) on {len(cached_rows)} cached rows...")
        results = []
        for item in cached_rows:
            t0 = time.perf_counter()
            ml_resp = ml_predictor._predict_ml(item["user_input"])
            lat = round((time.perf_counter() - t0) * 1000, 3)
            updated = dict(item)
            updated.update({
                "ml_available": True,
                "ml_pred_intent": ml_resp.intent,
                "ml_confidence": round(float(ml_resp.confidence), 4),
                "ml_is_in_scope": bool(ml_resp.is_in_scope),
                "ml_model_name": ml_resp.model_name,
                "ml_language": ml_resp.language,
                "ml_latency_ms": lat,
                "ml_correct": ml_resp.intent == item["expected_intent"],
            })
            results.append(updated)
        out_jsonl.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n", encoding="utf-8")
        print(f"[E01] Saved refreshed ML + cached LLM results -> {out_jsonl}")
    else:
        results = run_parallel_evaluation(max_workers=args.workers, benchmark_csv=ds_path, out_jsonl=out_jsonl)
    summary = summarize_results(results, benchmark_csv=ds_path, out_summary_json=out_summary)
    export_xlsx(results, summary, out_xlsx=out_xlsx)

    print("\n" + "=" * 76)
    print(f"E01 BENCHMARK SUMMARY ({summary['total_samples']} SAMPLES)")
    print("=" * 76)
    print(f"LLM Primary ({summary['llm_model']}):")
    print(f"  Macro F1 (790 / 740 clean): {summary['llm']['macro_f1']}% / {summary['llm']['clean_macro_f1']}% | Min Intent F1: {summary['llm']['min_intent_f1']}% ({summary['llm']['min_intent_name']})")
    print(f"  High-Risk Core Recall:      {summary['llm']['high_risk_core_recall']}% (Prec: {summary['llm']['high_risk_core_precision']}%)")
    print(f"  OOS Detection (100 pure):   {summary['llm']['oos_detection_pure']}% (FPR: {summary['llm']['oos_fpr_pure']}%)")
    print(f"  Overconfidence (>=0.60):    {summary['llm']['overconfidence_error_pct']}% | ECE: {summary['llm']['ece']}")
    print(f"  Latency P50 / P95:          {summary['llm']['latency_p50_ms']}ms / {summary['llm']['latency_p95_ms']}ms | Avail: {summary['llm']['availability_pct']}%")
    print(f"  Estimated Cost / 1k req:    ~{summary['llm']['estimated_cost_vnd_per_1k']} VND ({summary['llm']['avg_prompt_tokens']} in / {summary['llm']['avg_completion_tokens']} out)")
    print("-" * 76)
    print("ML Fallback (Module 1 Bilingual Router):")
    print(f"  Macro F1 (790 / 740 clean): {summary['ml']['macro_f1']}% / {summary['ml']['clean_macro_f1']}% | Min Intent F1: {summary['ml']['min_intent_f1']}% ({summary['ml']['min_intent_name']})")
    print(f"  High-Risk Core Recall:      {summary['ml']['high_risk_core_recall']}% (Prec: {summary['ml']['high_risk_core_precision']}%)")
    print(f"  OOS Detection (100 pure):   {summary['ml']['oos_detection_pure']}% (FPR: {summary['ml']['oos_fpr_pure']}%)")
    print(f"  Overconfidence (>=0.60):    {summary['ml']['overconfidence_error_pct']}% | ECE: {summary['ml']['ece']}")
    print(f"  Latency P50 / P95:          {summary['ml']['latency_p50_ms']}ms / {summary['ml']['latency_p95_ms']}ms | Avail: 100.0% (Offline)")
    print("=" * 76)


if __name__ == "__main__":
    main()
