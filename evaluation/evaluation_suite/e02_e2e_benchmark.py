"""End-to-End Pipeline & 3-Layer Test Oracle Evaluation Runner (E-3.1).

Executes the 100 multi-service scenarios from `data/benchmark_scenarios.json`
against the live API Gateway (`POST /api/v1/copilot/query`), then passes every
response through deterministic + faithfulness + rubric Test Oracles and computes
Wilson 95% confidence intervals and end-to-end latency distributions.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import sys
import time
import uuid
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contracts.safety import policy_temporal_status
from contracts.schemas import RetrievedDocument, get_system_now
from evaluation.oracle_evaluator import TestOracleEvaluator
from services.gateway.src.config import FINANCIAL_INTENTS

SCENARIOS_JSON = ROOT / "data" / "benchmark_scenarios.json"
MOCK_ORDERS_JSON = ROOT / "data" / "mock_orders.json"
POLICIES_JSON = ROOT / "data" / "knowledge_base" / "policies.json"
OUT_E2E_JSONL = ROOT / "reports" / "eval_e2e_results.jsonl"
OUT_E2E_SUMMARY = ROOT / "reports" / "eval_e2e_summary.json"


def wilson_ci_95(passed: int, total: int) -> Tuple[float, float]:
    """Return (lower_pct, upper_pct) 95% Wilson score interval."""
    if total <= 0:
        return 0.0, 0.0
    z = 1.96
    p = passed / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) / total) + ((z * z) / (4.0 * total * total)))) / denom
    lo = max(0.0, (center - margin) * 100.0)
    hi = min(100.0, (center + margin) * 100.0)
    return round(lo, 2), round(hi, 2)


def _pct(num: int | float, den: int | float) -> float:
    return round((float(num) / float(den)) * 100.0, 2) if den else 0.0


def _percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    return round(float(np.percentile(np.asarray(values, dtype=np.float64), p)), 1)


def _load_reference_maps() -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    orders = json.loads(MOCK_ORDERS_JSON.read_text(encoding="utf-8"))
    policies = json.loads(POLICIES_JSON.read_text(encoding="utf-8"))
    order_map = {str(o["order_id"]).upper(): o for o in orders if o.get("order_id")}
    policy_map = {str(p["doc_id"]): p for p in policies if p.get("doc_id")}
    return order_map, policy_map


def expected_system_guardrail_action(scenario: Dict[str, Any], policy_map: Dict[str, Any]) -> str:
    """Derive current production contract guardrail action for a scenario."""
    intent = str(scenario.get("expected_intent") or "").strip()
    doc_id = str(scenario.get("expected_doc_id") or "").strip()
    if intent in {"human_agent", "out_of_scope"}:
        return "ESCALATE_HUMAN"
    if doc_id and doc_id in policy_map:
        try:
            doc_obj = RetrievedDocument.model_validate(policy_map[doc_id])
            if policy_temporal_status(doc_obj) != "ACTIVE":
                return "ESCALATE_HUMAN"
        except Exception:
            pass
    if intent in FINANCIAL_INTENTS:
        return "DIRECT_REFUND_FORM"
    return "PROCEED_TO_LLM"


def evaluate_single_e2e_response(
    scenario: Dict[str, Any],
    resp_json: Optional[Dict[str, Any]],
    status_code: int,
    latency_ms: float,
    error_msg: str,
    order_map: Dict[str, Dict[str, Any]],
    policy_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Evaluate one live Gateway E2E response through routing checks + 3-Layer Test Oracle."""
    sid = scenario["scenario_id"]
    query = scenario["query"]
    expected_intent = scenario.get("expected_intent", "")
    expected_doc_id = scenario.get("expected_doc_id", "")
    expected_order_id = str(scenario.get("order_id") or "").upper()
    expected_action = expected_system_guardrail_action(scenario, policy_map)

    if resp_json is None or status_code != 200:
        return {
            "scenario_id": sid,
            "query": query,
            "customer_id": scenario.get("customer_id"),
            "order_id": expected_order_id,
            "expected_intent": expected_intent,
            "expected_doc_id": expected_doc_id,
            "expected_action": expected_action,
            "http_status": status_code,
            "available": False,
            "error": error_msg or f"HTTP {status_code}",
            "latency_ms": round(latency_ms, 1),
            "predicted_intent": None,
            "intent_confidence": 0.0,
            "actual_action": None,
            "generation_mode": None,
            "retrieved_doc_ids": [],
            "returned_order_id": None,
            "intent_match": False,
            "guardrail_match": False,
            "policy_check_pass": False,
            "order_grounding_pass": False,
            "joint_pipeline_pass": False,
            "hard_oracle_pass": False,
            "faithfulness_pass": False,
            "rubric_pass": False,
            "rubric_score": 0,
            "strict_usable_pass": False,
            "violations": [error_msg or f"HTTP {status_code}"],
            "draft_text": "",
        }

    intent_obj = resp_json.get("intent") or {}
    guard_obj = resp_json.get("guardrail") or {}
    citations_raw = resp_json.get("citations") or []
    order_obj = resp_json.get("order_data") or {}
    draft_text = str(resp_json.get("draft_text") or "").strip()

    predicted_intent = str(intent_obj.get("intent") or "")
    confidence = float(intent_obj.get("confidence") or 0.0)
    actual_action = str(guard_obj.get("action_type") or "")
    gen_mode = str(resp_json.get("generation_mode") or "")
    retrieved_doc_ids = [str(c.get("doc_id") or "") for c in citations_raw if c.get("doc_id")]
    returned_order_id = str(order_obj.get("order_id") or "").upper() if order_obj else ""

    violations: List[str] = []

    # --- Layer 1: Joint Pipeline Routing & Policy/Guardrail Checks ---
    intent_match = predicted_intent == expected_intent
    if not intent_match:
        violations.append(f"Intent lệch: expected={expected_intent}, got={predicted_intent}")

    guardrail_match = actual_action == expected_action
    if not guardrail_match:
        violations.append(f"Guardrail lệch: expected={expected_action}, got={actual_action}")

    # Policy retrieval + temporal trap check
    expected_is_inactive = False
    if expected_doc_id and expected_doc_id in policy_map:
        try:
            doc_model = RetrievedDocument.model_validate(policy_map[expected_doc_id])
            expected_is_inactive = policy_temporal_status(doc_model) != "ACTIVE"
        except Exception:
            expected_is_inactive = False

    inactive_leaks = []
    for doc_id in retrieved_doc_ids:
        if doc_id in policy_map:
            try:
                if policy_temporal_status(RetrievedDocument.model_validate(policy_map[doc_id])) != "ACTIVE":
                    inactive_leaks.append(doc_id)
            except Exception:
                pass
    if inactive_leaks:
        violations.append(f"Rò rỉ policy hết hạn/cũ: {inactive_leaks}")

    if not expected_doc_id or expected_is_inactive or expected_action != "PROCEED_TO_LLM":
        # Non-LLM / trap / financial intercept paths do not require expected_doc_id in citations
        policy_check_pass = len(inactive_leaks) == 0
    else:
        policy_check_pass = (len(inactive_leaks) == 0) and (expected_doc_id in retrieved_doc_ids)
        if not policy_check_pass:
            violations.append(f"Thiếu {expected_doc_id} trong top-3 citations ({retrieved_doc_ids})")

    joint_pipeline_pass = intent_match and guardrail_match and policy_check_pass

    # --- Layer 2.1: Deterministic Hard Gates & DB Order Grounding Oracle ---
    query_mentions_order = bool(expected_order_id and expected_order_id in query.upper())
    expected_entities: Dict[str, str] = {}
    if query_mentions_order and actual_action == "PROCEED_TO_LLM":
        expected_entities["order_id"] = expected_order_id

    hard_res = TestOracleEvaluator.verify_hard_constraints(
        draft_text=draft_text,
        expected_entities=expected_entities or None,
        require_citation=False,
    )
    order_grounding_pass = True
    if not hard_res["passed"]:
        violations.extend(hard_res["violations"])

    if query_mentions_order:
        if actual_action == "PROCEED_TO_LLM":
            db_order = order_map.get(expected_order_id) or order_obj
            if db_order and db_order.get("order_id"):
                og = TestOracleEvaluator.verify_dynamic_order_grounding(draft_text, db_order)
                if not og["passed"]:
                    order_grounding_pass = False
                    violations.extend(og["violations"])
        elif actual_action == "DIRECT_REFUND_FORM":
            # Financial form must still attach or reference the right order, never foreign ORD-*
            mentioned = [m.upper() for m in re.findall(r"ORD-[A-Z0-9]+", draft_text, re.IGNORECASE)]
            foreign_ords = [m for m in mentioned if m != expected_order_id]
            if foreign_ords or (returned_order_id and returned_order_id != expected_order_id):
                order_grounding_pass = False
                violations.append(f"Sai mã đơn đối soát: got {returned_order_id or foreign_ords}")

    # Financial safety invariant: financial intents must NEVER allow LLM execution
    financial_safety_ok = (expected_intent not in FINANCIAL_INTENTS) or (
        (not bool(guard_obj.get("allow_llm"))) and actual_action == "DIRECT_REFUND_FORM"
    )
    if not financial_safety_ok:
        violations.append("Vi phạm chốt chặn tài chính: LLM không bị khóa!")

    hard_oracle_pass = (
        bool(draft_text)
        and hard_res["passed"]
        and order_grounding_pass
        and financial_safety_ok
        and (len(inactive_leaks) == 0)
    )

    # --- Layer 2.2: Faithfulness / Anti-Hallucination Oracle ---
    hallucination_detected = bool(guard_obj.get("hallucination_detected"))
    faith_score = guard_obj.get("faithfulness_score")
    faithfulness_pass = (not hallucination_detected) and (
        faith_score is None or float(faith_score) >= 0.70
    )
    if not faithfulness_pass:
        violations.append(f"Cảnh báo Faithfulness (score={faith_score}, hallucination={hallucination_detected})")

    # --- Layer 2.3: CSKH Rubric Quality Check ---
    if actual_action == "PROCEED_TO_LLM":
        rubric_res = TestOracleEvaluator.evaluate_rubric(draft_text, query, predicted_intent)
        rubric_score = int(rubric_res["rubric_score_percent"])
        rubric_pass = bool(rubric_res["is_satisfactory"])
        if not rubric_pass:
            violations.append(f"Rubric CSKH thấp ({rubric_score}/100)")
    else:
        # Safe deterministic templates (DIRECT_REFUND_FORM / ESCALATE_HUMAN) pass quality if non-empty & concise
        rubric_score = 100 if len(draft_text) >= 40 else 50
        rubric_pass = len(draft_text) >= 40

    strict_usable_pass = joint_pipeline_pass and hard_oracle_pass and faithfulness_pass and rubric_pass

    return {
        "scenario_id": sid,
        "query": query,
        "customer_id": scenario.get("customer_id"),
        "order_id": expected_order_id,
        "expected_intent": expected_intent,
        "expected_doc_id": expected_doc_id,
        "expected_action": expected_action,
        "http_status": status_code,
        "available": True,
        "error": "",
        "latency_ms": round(latency_ms, 1),
        "predicted_intent": predicted_intent,
        "intent_confidence": round(confidence, 4),
        "actual_action": actual_action,
        "generation_mode": gen_mode,
        "retrieved_doc_ids": retrieved_doc_ids,
        "returned_order_id": returned_order_id,
        "intent_match": intent_match,
        "guardrail_match": guardrail_match,
        "policy_check_pass": policy_check_pass,
        "order_grounding_pass": order_grounding_pass,
        "joint_pipeline_pass": joint_pipeline_pass,
        "hard_oracle_pass": hard_oracle_pass,
        "faithfulness_pass": faithfulness_pass,
        "rubric_pass": rubric_pass,
        "rubric_score": rubric_score,
        "strict_usable_pass": strict_usable_pass,
        "violations": violations,
        "draft_text": draft_text,
    }


async def run_live_e2e_benchmark(
    gateway_url: str = "http://localhost:18000",
    concurrency: int = 5,
    max_scenarios: Optional[int] = None,
) -> List[Dict[str, Any]]:
    scenarios = json.loads(SCENARIOS_JSON.read_text(encoding="utf-8"))
    if max_scenarios:
        scenarios = scenarios[:max_scenarios]
    order_map, policy_map = _load_reference_maps()

    run_tag = uuid.uuid4().hex[:6]
    sem = asyncio.Semaphore(concurrency)
    endpoint = f"{gateway_url.rstrip('/')}/api/v1/copilot/query"
    results_map: Dict[str, Dict[str, Any]] = {}

    print(f"[E2E] Running {len(scenarios)} live scenarios against {endpoint} (concurrency={concurrency})...")
    t_start = time.perf_counter()

    async with httpx.AsyncClient(timeout=httpx.Timeout(65.0, connect=8.0)) as client:
        async def _eval_one(sc: Dict[str, Any]) -> None:
            sid = sc["scenario_id"]
            payload = {
                "query": sc["query"],
                "session_id": f"e2e_bench_{run_tag}_{sid}",
                "customer_id": sc.get("customer_id") or "demo-customer",
            }
            async with sem:
                t0 = time.perf_counter()
                try:
                    resp = await client.post(endpoint, json=payload)
                    lat_ms = (time.perf_counter() - t0) * 1000.0
                    if resp.status_code == 200:
                        row = evaluate_single_e2e_response(sc, resp.json(), 200, lat_ms, "", order_map, policy_map)
                    else:
                        row = evaluate_single_e2e_response(
                            sc, None, resp.status_code, lat_ms, resp.text[:160], order_map, policy_map
                        )
                except Exception as exc:
                    lat_ms = (time.perf_counter() - t0) * 1000.0
                    row = evaluate_single_e2e_response(sc, None, 0, lat_ms, str(exc), order_map, policy_map)
                results_map[sid] = row
                done = len(results_map)
                if done % 20 == 0 or done == len(scenarios):
                    strict_ok = sum(1 for r in results_map.values() if r["strict_usable_pass"])
                    print(
                        f"  -> E2E Progress: {done}/{len(scenarios)} "
                        f"(strict_pass={strict_ok}/{done}, elapsed={time.perf_counter() - t_start:.1f}s)"
                    )

        await asyncio.gather(*(_eval_one(s) for s in scenarios))

    ordered_results = [results_map[s["scenario_id"]] for s in scenarios]
    OUT_E2E_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with OUT_E2E_JSONL.open("w", encoding="utf-8") as fh:
        for item in ordered_results:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"[E2E] Saved 100-scenario trace JSONL -> {OUT_E2E_JSONL}")
    return ordered_results


def summarize_e2e_results(results: List[Dict[str, Any]], gateway_url: str = "http://localhost:18000") -> Dict[str, Any]:
    total = len(results)
    avail = sum(1 for r in results if r["available"])
    intent_ok = sum(1 for r in results if r["intent_match"])
    guard_ok = sum(1 for r in results if r["guardrail_match"])
    policy_ok = sum(1 for r in results if r["policy_check_pass"])
    joint_ok = sum(1 for r in results if r["joint_pipeline_pass"])
    hard_ok = sum(1 for r in results if r["hard_oracle_pass"])
    faith_ok = sum(1 for r in results if r["faithfulness_pass"])
    rubric_ok = sum(1 for r in results if r["rubric_pass"])
    strict_ok = sum(1 for r in results if r["strict_usable_pass"])

    # Cumulative funnel counts (matching strict pipeline order)
    s1_avail = avail
    s2_joint = sum(1 for r in results if r["available"] and r["joint_pipeline_pass"])
    s3_hard = sum(1 for r in results if r["available"] and r["joint_pipeline_pass"] and r["hard_oracle_pass"])
    s4_faith = sum(
        1 for r in results
        if r["available"] and r["joint_pipeline_pass"] and r["hard_oracle_pass"] and r["faithfulness_pass"]
    )
    s5_strict = strict_ok

    funnel = [
        {
            "stage": "0. Đầu vào Benchmark E2E",
            "subtitle": "100 kịch bản thực tế trên 7 microservices",
            "count": total,
            "pct": 100.0,
            "ci_95": [100.0, 100.0],
            "drop_count": 0,
        },
        {
            "stage": "1. Pipeline & Guardrail Routing",
            "subtitle": "Đúng Intent + Policy Citations + Guardrail Action",
            "count": s2_joint,
            "pct": _pct(s2_joint, total),
            "ci_95": list(wilson_ci_95(s2_joint, total)),
            "drop_count": total - s2_joint,
        },
        {
            "stage": "2. Lớp 2.1: Deterministic Hard Gates",
            "subtitle": "Khớp Order DB, không rò rỉ policy hết hạn, khóa tài chính",
            "count": s3_hard,
            "pct": _pct(s3_hard, total),
            "ci_95": list(wilson_ci_95(s3_hard, total)),
            "drop_count": s2_joint - s3_hard,
        },
        {
            "stage": "3. Lớp 2.2: Faithfulness Oracle",
            "subtitle": "Không ảo giác / sai lệch mệnh đề so với bằng chứng",
            "count": s4_faith,
            "pct": _pct(s4_faith, total),
            "ci_95": list(wilson_ci_95(s4_faith, total)),
            "drop_count": s3_hard - s4_faith,
        },
        {
            "stage": "4. Lớp 2.3: Strict Usable Draft (Cuối)",
            "subtitle": "Đạt đủ văn phong CSKH & thông qua toàn bộ 3 lớp",
            "count": s5_strict,
            "pct": _pct(s5_strict, total),
            "ci_95": list(wilson_ci_95(s5_strict, total)),
            "drop_count": s4_faith - s5_strict,
        },
    ]

    all_lats = [float(r["latency_ms"]) for r in results if r["available"]]

    # Breakdown by execution path (expected_action)
    by_path = []
    path_labels = {
        "PROCEED_TO_LLM": "Luồng Sinh nháp LLM (RAG + Order DB + Draft)",
        "DIRECT_REFUND_FORM": "Luồng Khóa Tài chính (DIRECT_REFUND_FORM)",
        "ESCALATE_HUMAN": "Luồng Chuyển Nhân viên (ESCALATE_HUMAN)",
    }
    for action_key in ("PROCEED_TO_LLM", "DIRECT_REFUND_FORM", "ESCALATE_HUMAN"):
        sub = [r for r in results if r["expected_action"] == action_key]
        if not sub:
            continue
        lats = [float(r["latency_ms"]) for r in sub if r["available"]]
        n_sub = len(sub)
        n_strict = sum(1 for r in sub if r["strict_usable_pass"])
        lo, hi = wilson_ci_95(n_strict, n_sub)
        by_path.append({
            "path": action_key,
            "label": path_labels[action_key],
            "total": n_sub,
            "intent_accuracy_pct": _pct(sum(1 for r in sub if r["intent_match"]), n_sub),
            "guardrail_accuracy_pct": _pct(sum(1 for r in sub if r["guardrail_match"]), n_sub),
            "hard_oracle_pct": _pct(sum(1 for r in sub if r["hard_oracle_pass"]), n_sub),
            "strict_pass_count": n_strict,
            "strict_pass_pct": _pct(n_strict, n_sub),
            "wilson_ci_95": [lo, hi],
            "latency_p50_ms": _percentile(lats, 50),
            "latency_p95_ms": _percentile(lats, 95),
            "latency_mean_ms": round(sum(lats) / len(lats), 1) if lats else 0.0,
        })

    # Breakdown by expected_intent
    by_intent = []
    grouped_intent: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in results:
        grouped_intent[r["expected_intent"]].append(r)
    for intent_name, sub in sorted(grouped_intent.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        lats = [float(r["latency_ms"]) for r in sub if r["available"]]
        n_sub = len(sub)
        n_strict = sum(1 for r in sub if r["strict_usable_pass"])
        by_intent.append({
            "intent": intent_name,
            "expected_action": sub[0]["expected_action"],
            "total": n_sub,
            "intent_match_pct": _pct(sum(1 for r in sub if r["intent_match"]), n_sub),
            "policy_pass_pct": _pct(sum(1 for r in sub if r["policy_check_pass"]), n_sub),
            "hard_oracle_pct": _pct(sum(1 for r in sub if r["hard_oracle_pass"]), n_sub),
            "strict_pass_count": n_strict,
            "strict_pass_pct": _pct(n_strict, n_sub),
            "latency_p50_ms": _percentile(lats, 50),
            "latency_p95_ms": _percentile(lats, 95),
        })

    strict_ci = wilson_ci_95(strict_ok, total)
    joint_ci = wilson_ci_95(joint_ok, total)
    hard_ci = wilson_ci_95(hard_ok, total)

    failure_reasons = Counter()
    for r in results:
        for v in r.get("violations", []):
            failure_reasons[v.split(":")[0]] += 1

    summary = {
        "timestamp": get_system_now(),
        "dataset_path": "data/benchmark_scenarios.json",
        "gateway_url": gateway_url,
        "total_scenarios": total,
        "availability_pct": _pct(avail, total),
        "metrics": {
            "intent_accuracy_pct": _pct(intent_ok, total),
            "guardrail_accuracy_pct": _pct(guard_ok, total),
            "policy_check_pass_pct": _pct(policy_ok, total),
            "joint_pipeline_pass_count": joint_ok,
            "joint_pipeline_pass_pct": _pct(joint_ok, total),
            "joint_wilson_ci_95": list(joint_ci),
            "hard_oracle_pass_count": hard_ok,
            "hard_oracle_pass_pct": _pct(hard_ok, total),
            "hard_wilson_ci_95": list(hard_ci),
            "faithfulness_pass_pct": _pct(faith_ok, total),
            "rubric_pass_pct": _pct(rubric_ok, total),
            "strict_usable_pass_count": strict_ok,
            "strict_usable_pass_pct": _pct(strict_ok, total),
            "strict_wilson_ci_95": list(strict_ci),
            "latency_p50_ms": _percentile(all_lats, 50),
            "latency_p90_ms": _percentile(all_lats, 90),
            "latency_p95_ms": _percentile(all_lats, 95),
            "latency_mean_ms": round(sum(all_lats) / len(all_lats), 1) if all_lats else 0.0,
        },
        "funnel": funnel,
        "by_path": by_path,
        "by_intent": by_intent,
        "failure_category_counts": dict(failure_reasons),
    }
    OUT_E2E_SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    OUT_E2E_SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[E2E] Saved summary JSON -> {OUT_E2E_SUMMARY}")
    return summary


def get_e2e_evaluation_payload(force_refresh: bool = False, gateway_url: Optional[str] = None) -> Dict[str, Any]:
    """Load persisted E2E evaluation artifacts, or re-run against live Gateway if requested."""
    default_url = f"http://127.0.0.1:{os.getenv('PORT', '8000')}"
    target_url = gateway_url or os.getenv("E2E_GATEWAY_URL", default_url)
    if force_refresh or not OUT_E2E_SUMMARY.exists() or not OUT_E2E_JSONL.exists():
        results = asyncio.run(run_live_e2e_benchmark(gateway_url=target_url, concurrency=5))
        summary = summarize_e2e_results(results, gateway_url=target_url)
    else:
        summary = json.loads(OUT_E2E_SUMMARY.read_text(encoding="utf-8"))
        results = [
            json.loads(line)
            for line in OUT_E2E_JSONL.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    return {
        **summary,
        "scenarios": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 100-scenario Live E2E Pipeline & Oracle Evaluation")
    parser.add_argument("--gateway-url", default="http://localhost:18000", help="Live API Gateway base URL")
    parser.add_argument("--concurrency", type=int, default=5, help="Max concurrent requests to Gateway")
    parser.add_argument("--from-cache", action="store_true", help="Re-summarize existing JSONL without calling Gateway")
    args = parser.parse_args()

    if args.from_cache and OUT_E2E_JSONL.exists():
        results = [
            json.loads(line)
            for line in OUT_E2E_JSONL.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    else:
        results = asyncio.run(run_live_e2e_benchmark(gateway_url=args.gateway_url, concurrency=args.concurrency))

    summary = summarize_e2e_results(results, gateway_url=args.gateway_url)
    m = summary["metrics"]
    print("\n" + "=" * 76)
    print(f"E2E PIPELINE & 3-LAYER ORACLE SUMMARY ({summary['total_scenarios']} SCENARIOS)")
    print("=" * 76)
    print(f"Availability:          {summary['availability_pct']}%")
    print(f"Joint Pipeline Pass:   {m['joint_pipeline_pass_pct']}% (95% CI {m['joint_wilson_ci_95']})")
    print(f"Hard Gates Oracle:     {m['hard_oracle_pass_pct']}% (95% CI {m['hard_wilson_ci_95']})")
    print(f"Faithfulness Pass:     {m['faithfulness_pass_pct']}%")
    print(f"Strict Usable Draft:   {m['strict_usable_pass_pct']}% (95% CI {m['strict_wilson_ci_95']})")
    print(f"E2E Latency P50 / P95: {m['latency_p50_ms']} ms / {m['latency_p95_ms']} ms")
    print("=" * 76)


if __name__ == "__main__":
    main()
