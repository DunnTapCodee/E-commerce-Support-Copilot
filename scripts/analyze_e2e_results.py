"""Analyze E2E benchmark results from `reports/eval_e2e_results.jsonl`.

Breaks down 4-layer funnel metrics, generation modes, per-intent/per-path performance,
root-cause failure buckets, and latency outliers without hardcoding assumptions.

Usage examples:
    python scripts/analyze_e2e_results.py
    python scripts/analyze_e2e_results.py --intent return_policy
    python scripts/analyze_e2e_results.py --top-slow 10 --no-save
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

DEFAULT_RESULTS_PATH = ROOT_DIR / "reports" / "eval_e2e_results.jsonl"
DEFAULT_SUMMARY_PATH = ROOT_DIR / "reports" / "eval_e2e_summary.json"
DEFAULT_OUT_MD = ROOT_DIR / "reports" / "e2e_analysis.md"
DEFAULT_OUT_JSON = ROOT_DIR / "reports" / "e2e_analysis.json"


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 1)
    idx = (len(ordered) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(lo + 1, len(ordered) - 1)
    frac = idx - lo
    return round(ordered[lo] * (1.0 - frac) + ordered[hi] * frac, 1)


def _rate(numerator: int, denominator: int) -> float:
    return round((numerator / denominator) * 100.0, 2) if denominator else 0.0


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"E2E results file not found: {path}")
    records: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            text = raw.strip()
            if not text:
                continue
            try:
                records.append(json.loads(text))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at {path}:{line_no}: {exc}") from exc
    return records


def _classify_failure_root_causes(rec: Dict[str, Any]) -> List[str]:
    """Group a failed scenario into actionable root-cause tags."""
    tags: List[str] = []
    if not rec.get("available", True):
        tags.append(f"http_unavailable:{rec.get('http_status', 'err')}")
        return tags

    if not rec.get("intent_match"):
        tags.append(f"intent_mismatch:{rec.get('expected_intent')}->{rec.get('predicted_intent')}")

    if not rec.get("guardrail_match"):
        mode = rec.get("generation_mode") or "unknown"
        tags.append(
            f"guardrail_mismatch:{rec.get('expected_action')}->{rec.get('actual_action')}({mode})"
        )

    if not rec.get("policy_check_pass"):
        tags.append("policy_check_fail")

    if not rec.get("order_grounding_pass"):
        tags.append("order_grounding_fail")

    if not rec.get("hard_oracle_pass"):
        tags.append("hard_oracle_fail")

    if not rec.get("faithfulness_pass"):
        mode = rec.get("generation_mode") or "unknown"
        if not rec.get("guardrail_match") and mode == "blocked_safety_envelope":
            tags.append("faithfulness_blocked_cascade(safety_envelope)")
        else:
            tags.append(f"faithfulness_warning({mode})")

    if not rec.get("rubric_pass"):
        tags.append(f"rubric_low({rec.get('rubric_score')})")

    return tags or ["other_failure"]


def _aggregate_group(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(rows)
    latencies = [float(r.get("latency_ms") or 0.0) for r in rows]
    avail = sum(1 for r in rows if r.get("available"))
    intent_ok = sum(1 for r in rows if r.get("intent_match"))
    guard_ok = sum(1 for r in rows if r.get("guardrail_match"))
    policy_ok = sum(1 for r in rows if r.get("policy_check_pass"))
    joint_ok = sum(1 for r in rows if r.get("joint_pipeline_pass"))
    hard_ok = sum(1 for r in rows if r.get("hard_oracle_pass"))
    faith_ok = sum(1 for r in rows if r.get("faithfulness_pass"))
    rubric_ok = sum(1 for r in rows if r.get("rubric_pass"))
    strict_ok = sum(1 for r in rows if r.get("strict_usable_pass"))

    return {
        "total": total,
        "available_count": avail,
        "availability_pct": _rate(avail, total),
        "intent_acc_pct": _rate(intent_ok, total),
        "guardrail_acc_pct": _rate(guard_ok, total),
        "policy_pass_pct": _rate(policy_ok, total),
        "joint_pipeline_pct": _rate(joint_ok, total),
        "hard_oracle_pct": _rate(hard_ok, total),
        "faithfulness_pct": _rate(faith_ok, total),
        "rubric_pct": _rate(rubric_ok, total),
        "strict_usable_count": strict_ok,
        "strict_usable_pct": _rate(strict_ok, total),
        "latency_p50_ms": _percentile(latencies, 50),
        "latency_p95_ms": _percentile(latencies, 95),
        "latency_mean_ms": round(sum(latencies) / total, 1) if total else 0.0,
    }


def analyze_e2e_records(
    records: List[Dict[str, Any]],
    summary_meta: Optional[Dict[str, Any]] = None,
    intent_filter: Optional[str] = None,
    top_slow: int = 5,
) -> Dict[str, Any]:
    filtered = [
        r for r in records if not intent_filter or r.get("expected_intent") == intent_filter
    ]

    overall = _aggregate_group(filtered)

    # Sequential 4-layer funnel directly recomputed from JSONL
    total = len(filtered)
    stage_1 = [r for r in filtered if r.get("joint_pipeline_pass")]
    stage_2 = [r for r in stage_1 if r.get("hard_oracle_pass")]
    stage_3 = [r for r in stage_2 if r.get("faithfulness_pass")]
    stage_4 = [r for r in stage_3 if r.get("rubric_pass") and r.get("strict_usable_pass")]

    funnel = [
        {"stage": "0. Tổng kịch bản", "count": total, "pct": _rate(total, total), "drop": 0},
        {
            "stage": "1. Joint Pipeline (Intent + Guardrail + Policy)",
            "count": len(stage_1),
            "pct": _rate(len(stage_1), total),
            "drop": total - len(stage_1),
        },
        {
            "stage": "2. Lớp 2.1 Deterministic Hard Gates",
            "count": len(stage_2),
            "pct": _rate(len(stage_2), total),
            "drop": len(stage_1) - len(stage_2),
        },
        {
            "stage": "3. Lớp 2.2 Faithfulness Oracle",
            "count": len(stage_3),
            "pct": _rate(len(stage_3), total),
            "drop": len(stage_2) - len(stage_3),
        },
        {
            "stage": "4. Lớp 2.3 Strict Usable Draft",
            "count": len(stage_4),
            "pct": _rate(len(stage_4), total),
            "drop": len(stage_3) - len(stage_4),
        },
    ]

    by_action_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    by_intent_groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    gen_mode_counts: Counter[str] = Counter()
    root_cause_counts: Counter[str] = Counter()
    violation_counts: Counter[str] = Counter()
    primary_failure_buckets: Counter[str] = Counter()
    failed_cases: List[Dict[str, Any]] = []

    for r in filtered:
        by_action_groups[str(r.get("expected_action") or "UNKNOWN")].append(r)
        by_intent_groups[str(r.get("expected_intent") or "unknown")].append(r)
        gen_mode_counts[str(r.get("generation_mode") or "unknown")] += 1

        if not r.get("strict_usable_pass"):
            causes = _classify_failure_root_causes(r)
            for c in causes:
                root_cause_counts[c] += 1
            for v in r.get("violations") or []:
                violation_counts[str(v)] += 1

            if not r.get("available", True):
                primary_bucket = "HTTP/Timeout Error"
            elif not r.get("intent_match"):
                primary_bucket = f"Intent lệch ({r.get('expected_intent')} -> {r.get('predicted_intent')})"
            elif not r.get("guardrail_match"):
                primary_bucket = (
                    f"Guardrail lệch ({r.get('expected_action')} -> {r.get('actual_action')} / {r.get('generation_mode')})"
                )
            elif not r.get("hard_oracle_pass"):
                primary_bucket = "Hard Oracle Fail"
            elif not r.get("faithfulness_pass"):
                primary_bucket = f"Faithfulness Fail ({r.get('generation_mode')})"
            else:
                primary_bucket = "Rubric / Other"
            primary_failure_buckets[primary_bucket] += 1

            failed_cases.append(
                {
                    "scenario_id": r.get("scenario_id"),
                    "order_id": r.get("order_id"),
                    "query": r.get("query"),
                    "expected_intent": r.get("expected_intent"),
                    "predicted_intent": r.get("predicted_intent"),
                    "expected_action": r.get("expected_action"),
                    "actual_action": r.get("actual_action"),
                    "generation_mode": r.get("generation_mode"),
                    "expected_doc_id": r.get("expected_doc_id"),
                    "retrieved_doc_ids": r.get("retrieved_doc_ids") or [],
                    "latency_ms": r.get("latency_ms"),
                    "violations": r.get("violations") or [],
                    "root_causes": causes,
                    "draft_preview": (r.get("draft_text") or "").replace("\n", " ")[:220],
                }
            )

    by_action = {k: _aggregate_group(v) for k, v in sorted(by_action_groups.items())}
    by_intent = {
        k: _aggregate_group(v)
        for k, v in sorted(
            by_intent_groups.items(),
            key=lambda kv: (_rate(sum(1 for x in kv[1] if x.get("strict_usable_pass")), len(kv[1])), kv[0]),
        )
    }

    slowest = sorted(
        filtered,
        key=lambda r: float(r.get("latency_ms") or 0.0),
        reverse=True,
    )[: max(0, top_slow)]

    return {
        "meta": {
            "timestamp": (summary_meta or {}).get("timestamp"),
            "gateway_url": (summary_meta or {}).get("gateway_url"),
            "intent_filter": intent_filter,
            "total_loaded": len(records),
            "total_analyzed": total,
        },
        "overall": overall,
        "funnel": funnel,
        "generation_modes": dict(gen_mode_counts.most_common()),
        "by_expected_action": by_action,
        "by_expected_intent": by_intent,
        "primary_failure_buckets": dict(primary_failure_buckets.most_common()),
        "root_cause_counts": dict(root_cause_counts.most_common()),
        "violation_counts": dict(violation_counts.most_common()),
        "slowest_scenarios": [
            {
                "scenario_id": r.get("scenario_id"),
                "expected_intent": r.get("expected_intent"),
                "actual_action": r.get("actual_action"),
                "generation_mode": r.get("generation_mode"),
                "latency_ms": r.get("latency_ms"),
                "strict_usable_pass": r.get("strict_usable_pass"),
            }
            for r in slowest
        ],
        "failed_cases": failed_cases,
    }


def render_markdown(analysis: Dict[str, Any]) -> str:
    o = analysis["overall"]
    meta = analysis["meta"]
    lines: List[str] = []
    lines.append("# Báo cáo Phân tích Kết quả E2E Benchmark")
    lines.append("")
    if meta.get("timestamp"):
        lines.append(f"- **Timestamp run:** `{meta['timestamp']}`")
    if meta.get("gateway_url"):
        lines.append(f"- **Gateway URL:** `{meta['gateway_url']}`")
    lines.append(f"- **Số kịch bản phân tích:** `{meta['total_analyzed']}`")
    lines.append("")
    lines.append("## 1. Tổng quan & Phễu 4 lớp")
    lines.append("")
    lines.append(
        f"- **Availability:** `{o['availability_pct']}%` (`{o['available_count']}/{o['total']}`)"
    )
    lines.append(
        f"- **Intent Accuracy:** `{o['intent_acc_pct']}%` | **Guardrail Accuracy:** `{o['guardrail_acc_pct']}%` | **Policy Check:** `{o['policy_pass_pct']}%`"
    )
    lines.append(
        f"- **Hard Oracle (độc lập):** `{o['hard_oracle_pct']}%` | **Faithfulness (độc lập):** `{o['faithfulness_pct']}%` | **Rubric:** `{o['rubric_pct']}%`"
    )
    lines.append(
        f"- **Strict Usable Draft (cuối):** **`{o['strict_usable_pct']}%`** (`{o['strict_usable_count']}/{o['total']}`)"
    )
    lines.append(
        f"- **Độ trễ (ms):** P50 = `{o['latency_p50_ms']}` | P95 = `{o['latency_p95_ms']}` | Mean = `{o['latency_mean_ms']}`"
    )
    lines.append("")
    lines.append("| Tầng Phễu | Đạt | Tỷ lệ | Rớt tại tầng |")
    lines.append("|---|---:|---:|---:|")
    for st in analysis["funnel"]:
        lines.append(f"| {st['stage']} | {st['count']} | {st['pct']}% | {st['drop']} |")

    lines.append("")
    lines.append("## 2. Phân bổ theo `generation_mode` & Luồng Expected Action")
    lines.append("")
    for mode, cnt in analysis["generation_modes"].items():
        lines.append(f"- `{mode}`: **{cnt}** ca")
    lines.append("")
    lines.append("| Expected Action | Total | Intent Acc | Guardrail Acc | Faithfulness | Strict Usable | P50 (ms) | P95 (ms) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for act, st in analysis["by_expected_action"].items():
        lines.append(
            f"| `{act}` | {st['total']} | {st['intent_acc_pct']}% | {st['guardrail_acc_pct']}% | "
            f"{st['faithfulness_pct']}% | {st['strict_usable_pct']}% ({st['strict_usable_count']}/{st['total']}) | "
            f"{st['latency_p50_ms']} | {st['latency_p95_ms']} |"
        )

    lines.append("")
    lines.append("## 3. Hiệu năng theo từng Intent (sắp xếp từ thấp đến cao)")
    lines.append("")
    lines.append("| Expected Intent | Total | Intent Acc | Guardrail Acc | Faithfulness | Strict Usable | P50 (ms) |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for intent, st in analysis["by_expected_intent"].items():
        lines.append(
            f"| `{intent}` | {st['total']} | {st['intent_acc_pct']}% | {st['guardrail_acc_pct']}% | "
            f"{st['faithfulness_pct']}% | {st['strict_usable_pct']}% ({st['strict_usable_count']}/{st['total']}) | "
            f"{st['latency_p50_ms']} |"
        )

    lines.append("")
    lines.append("## 4. Nhóm Nguyên nhân các ca chưa đạt Strict Usable")
    lines.append("")
    if not analysis["failed_cases"]:
        lines.append("Không có ca nào thất bại.")
    else:
        lines.append(f"Tổng số ca fail: **{len(analysis['failed_cases'])}**")
        lines.append("")
        lines.append("### 4.1 Phân nhóm nguyên nhân chính (không trùng lắp)")
        for bucket, cnt in analysis["primary_failure_buckets"].items():
            lines.append(f"- **{bucket}**: {cnt} ca")

        lines.append("")
        lines.append("### 4.2 Chi tiết từng ca Fail")
        lines.append("")
        lines.append("| ID | Order | Expected -> Pred Intent | Expected -> Actual Action (`mode`) | Violations | Query |")
        lines.append("|---|---|---|---|---|---|")
        for fc in analysis["failed_cases"]:
            v_str = "; ".join(fc["violations"])
            q_str = str(fc["query"] or "").replace("|", "\\|")
            lines.append(
                f"| `{fc['scenario_id']}` | `{fc['order_id']}` | `{fc['expected_intent']}` -> `{fc['predicted_intent']}` | "
                f"`{fc['expected_action']}` -> `{fc['actual_action']}` (`{fc['generation_mode']}`) | {v_str} | {q_str} |"
            )

    lines.append("")
    lines.append("## 5. Top kịch bản có độ trễ cao nhất")
    lines.append("")
    lines.append("| ID | Intent | Action (`mode`) | Latency (ms) | Strict Pass |")
    lines.append("|---|---|---|---:|:---:|")
    for sl in analysis["slowest_scenarios"]:
        lines.append(
            f"| `{sl['scenario_id']}` | `{sl['expected_intent']}` | `{sl['actual_action']}` (`{sl['generation_mode']}`) | "
            f"{sl['latency_ms']} | {'PASS' if sl['strict_usable_pass'] else 'FAIL'} |"
        )

    return "\n".join(lines) + "\n"


def print_console_report(analysis: Dict[str, Any], show_passed: bool = False, all_records: Optional[List[Dict[str, Any]]] = None) -> None:
    o = analysis["overall"]
    meta = analysis["meta"]
    print("=" * 84)
    print(f"E2E BENCHMARK ANALYSIS ({meta['total_analyzed']} scenarios)")
    if meta.get("timestamp"):
        print(f"Run Timestamp : {meta['timestamp']} | Gateway: {meta.get('gateway_url')}")
    print("=" * 84)
    print(
        f"Availability  : {o['availability_pct']}% ({o['available_count']}/{o['total']})\n"
        f"Intent Acc    : {o['intent_acc_pct']}% | Guardrail Acc: {o['guardrail_acc_pct']}% | Policy Pass: {o['policy_pass_pct']}%\n"
        f"Hard Oracle   : {o['hard_oracle_pct']}% | Faithfulness: {o['faithfulness_pct']}% | Rubric: {o['rubric_pct']}%\n"
        f"Strict Usable : {o['strict_usable_pct']}% ({o['strict_usable_count']}/{o['total']})\n"
        f"Latency (ms)  : P50={o['latency_p50_ms']} | P95={o['latency_p95_ms']} | Mean={o['latency_mean_ms']}"
    )

    print("\n--- PHỄU 4 LỚP ---")
    for st in analysis["funnel"]:
        print(f"  {st['stage']:<48} {st['count']:>3} ({st['pct']:>5.1f}%) | rớt: {st['drop']}")

    print("\n--- PHÂN BỔ GENERATION MODE ---")
    for mode, cnt in analysis["generation_modes"].items():
        print(f"  {mode:<28} {cnt:>3}")

    print("\n--- HIỆU NĂNG THEO INTENT ---")
    print(f"  {'Intent':<18} {'N':>3} {'Int%':>6} {'Grd%':>6} {'Fth%':>6} {'Usable%':>8} {'P50ms':>8}")
    for intent, st in analysis["by_expected_intent"].items():
        print(
            f"  {intent:<18} {st['total']:>3} {st['intent_acc_pct']:>6.1f} {st['guardrail_acc_pct']:>6.1f} "
            f"{st['faithfulness_pct']:>6.1f} {st['strict_usable_pct']:>8.1f} {st['latency_p50_ms']:>8.1f}"
        )

    print(f"\n--- PHÂN NHÓM CA FAIL ({len(analysis['failed_cases'])} ca) ---")
    for bucket, cnt in analysis["primary_failure_buckets"].items():
        print(f"  * {bucket}: {cnt}")

    if analysis["failed_cases"]:
        print("\n--- CHI TIẾT CÁC CA FAIL ---")
        for fc in analysis["failed_cases"]:
            print(
                f"  [{fc['scenario_id']}] {fc['expected_intent']}->{fc['predicted_intent']} | "
                f"{fc['expected_action']}->{fc['actual_action']} ({fc['generation_mode']}) | {fc['latency_ms']}ms"
            )
            print(f"     Query     : {fc['query']}")
            print(f"     Violations: {' ; '.join(fc['violations'])}")

    if show_passed and all_records:
        passed = [r for r in all_records if r.get("strict_usable_pass")]
        print(f"\n--- CÁC CA PASS ({len(passed)} ca) ---")
        for r in passed[:20]:
            print(f"  [{r.get('scenario_id')}] {r.get('expected_intent')} | {r.get('actual_action')} | {r.get('latency_ms')}ms")

    print("=" * 84)


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze E2E benchmark results (JSONL + summary JSON)")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS_PATH, help="Path to eval_e2e_results.jsonl")
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY_PATH, help="Path to eval_e2e_summary.json")
    parser.add_argument("--intent", type=str, default=None, help="Filter by expected_intent")
    parser.add_argument("--top-slow", type=int, default=5, help="Number of slowest scenarios to highlight")
    parser.add_argument("--show-passed", action="store_true", help="Also print sample passed scenarios")
    parser.add_argument("--out-md", type=Path, default=DEFAULT_OUT_MD, help="Output Markdown report path")
    parser.add_argument("--out-json", type=Path, default=DEFAULT_OUT_JSON, help="Output JSON report path")
    parser.add_argument("--no-save", action="store_true", help="Print to terminal only without saving report files")
    args = parser.parse_args()

    records = load_jsonl(args.results)
    summary_meta: Optional[Dict[str, Any]] = None
    if args.summary.exists():
        summary_meta = json.loads(args.summary.read_text(encoding="utf-8"))

    analysis = analyze_e2e_records(
        records,
        summary_meta=summary_meta,
        intent_filter=args.intent,
        top_slow=args.top_slow,
    )
    print_console_report(analysis, show_passed=args.show_passed, all_records=records)

    if not args.no_save:
        args.out_md.parent.mkdir(parents=True, exist_ok=True)
        args.out_md.write_text(render_markdown(analysis), encoding="utf-8")
        args.out_json.write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved Markdown analysis -> {args.out_md}")
        print(f"Saved JSON analysis     -> {args.out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
