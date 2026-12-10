"""Real HTTP Load Capacity & Concurrency Benchmark for API Gateway.

Measures actual Throughput (RPS), p50/p95/p99 latency, and Error Rate across
multiple concurrency levels (10 / 25 / 50 CCU) and writes results to
reports/load_benchmark_summary.json.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, List
import uuid

import httpx

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from contracts.schemas import get_system_now

DEFAULT_OUTPUT_PATH = ROOT_DIR / "reports" / "load_benchmark_summary.json"


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_vals) - 1)))
    idx = max(0, min(len(sorted_vals) - 1, idx))
    return round(sorted_vals[idx], 1)


async def _run_concurrent_batch(
    client: httpx.AsyncClient,
    concurrency: int,
    total_requests: int,
    request_fn,
) -> Dict[str, Any]:
    sem = asyncio.Semaphore(concurrency)
    latencies: List[float] = []
    errors = 0
    error_samples: List[str] = []

    async def _one(idx: int) -> None:
        nonlocal errors
        async with sem:
            t0 = time.perf_counter()
            try:
                status_code = await request_fn(client, idx)
                dt = (time.perf_counter() - t0) * 1000.0
                if 200 <= status_code < 300:
                    latencies.append(dt)
                else:
                    errors += 1
                    if len(error_samples) < 3:
                        error_samples.append(f"HTTP {status_code}")
            except Exception as exc:
                errors += 1
                if len(error_samples) < 3:
                    error_samples.append(type(exc).__name__)

    t_start = time.perf_counter()
    await asyncio.gather(*(_one(i) for i in range(total_requests)))
    duration_sec = max(0.001, time.perf_counter() - t_start)

    sorted_lat = sorted(latencies)
    success_count = len(latencies)
    return {
        "concurrency": concurrency,
        "total_requests": total_requests,
        "success_count": success_count,
        "error_count": errors,
        "error_rate_pct": round((errors / total_requests) * 100.0, 2) if total_requests else 0.0,
        "duration_sec": round(duration_sec, 2),
        "throughput_rps": round(success_count / duration_sec, 2),
        "avg_ms": round(sum(sorted_lat) / success_count, 1) if success_count else 0.0,
        "p50_ms": _percentile(sorted_lat, 50),
        "p95_ms": _percentile(sorted_lat, 95),
        "p99_ms": _percentile(sorted_lat, 99),
        "sample_errors": error_samples,
    }


async def run_load_benchmark(base_url: str, include_e2e: bool = True) -> Dict[str, Any]:
    target = base_url.rstrip("/")
    limits = httpx.Limits(max_keepalive_connections=60, max_connections=120, keepalive_expiry=30.0)
    timeout = httpx.Timeout(45.0, connect=5.0)
    scenarios: List[Dict[str, Any]] = []

    async with httpx.AsyncClient(base_url=target, limits=limits, timeout=timeout) as client:
        # Scenario 1: Gateway Health & Telemetry Stats (Read + SQLite WAL + LRU Cache)
        s1_runs = []
        for ccu, total in [(10, 40), (25, 75), (50, 100)]:
            async def _req_stats(cl: httpx.AsyncClient, idx: int) -> int:
                ep = "/health" if idx % 2 == 0 else "/api/v1/copilot/stats"
                r = await cl.get(ep)
                return r.status_code

            s1_runs.append(await _run_concurrent_batch(client, ccu, total, _req_stats))
        scenarios.append({
            "id": "gateway_health_stats",
            "name": "Gateway + Telemetry Stats (Đọc SQLite WAL & Cache)",
            "endpoint": "GET /health, /api/v1/copilot/stats",
            "runs": s1_runs,
        })

        # Scenario 2: Fast Acknowledgement (Input Classify + SQLite Conversation WAL Write)
        s2_runs = []
        run_tag = uuid.uuid4().hex[:6]
        for ccu, total in [(10, 30), (25, 50), (50, 75)]:
            async def _req_ack(cl: httpx.AsyncClient, idx: int) -> int:
                r = await cl.post(
                    "/api/v1/copilot/fast_ack",
                    json={
                        "query": "Kiểm tra đơn ORD-1001 giúp mình với",
                        "session_id": f"load-ack-{run_tag}-{ccu}-{idx % ccu}",
                        "customer_id": "demo-customer",
                    },
                )
                return r.status_code

            s2_runs.append(await _run_concurrent_batch(client, ccu, total, _req_ack))
        scenarios.append({
            "id": "fast_ack_write",
            "name": "Fast Ack (Phân loại nhanh + Ghi SQLite WAL đồng thời)",
            "endpoint": "POST /api/v1/copilot/fast_ack",
            "runs": s2_runs,
        })

        # Scenario 3: Full E2E Copilot Query (/query through Intent + RAG + Draft + Guardrails)
        if include_e2e:
            s3_runs = []
            for ccu, total in [(5, 10), (10, 20)]:
                async def _req_e2e(cl: httpx.AsyncClient, idx: int) -> int:
                    r = await cl.post(
                        "/api/v1/copilot/query",
                        json={
                            "query": "Chính sách đổi trả hàng quy định bao nhiêu ngày?",
                            "session_id": f"load-e2e-{run_tag}-{ccu}-{idx % ccu}",
                            "customer_id": "demo-customer",
                        },
                    )
                    return r.status_code

                s3_runs.append(await _run_concurrent_batch(client, ccu, total, _req_e2e))
            scenarios.append({
                "id": "e2e_copilot_query",
                "name": "Toàn luồng AI Copilot (Intent + RAG + Draft + Guardrail)",
                "endpoint": "POST /api/v1/copilot/query",
                "runs": s3_runs,
            })

    report = {
        "timestamp": get_system_now(),
        "target_base_url": target,
        "scenarios": scenarios,
    }
    DEFAULT_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run real HTTP load benchmark against API Gateway.")
    parser.add_argument("--base-url", default="http://127.0.0.1:18000", help="Target Gateway base URL")
    parser.add_argument("--skip-e2e", action="store_true", help="Skip external-LLM E2E query scenario")
    args = parser.parse_args()

    report = asyncio.run(run_load_benchmark(args.base_url, include_e2e=not args.skip_e2e))
    print(f"[LoadBenchmark] Target={report['target_base_url']} @ {report['timestamp']}")
    for sc in report["scenarios"]:
        print(f"\nScenario: {sc['name']} ({sc['endpoint']})")
        for r in sc["runs"]:
            print(
                f"  CCU={r['concurrency']:>2} | {r['success_count']}/{r['total_requests']} ok "
                f"({r['error_rate_pct']}% err) | {r['throughput_rps']} RPS | "
                f"p50={r['p50_ms']}ms | p95={r['p95_ms']}ms | p99={r['p99_ms']}ms"
            )
    print(f"\n[LoadBenchmark] Saved JSON report -> {DEFAULT_OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
