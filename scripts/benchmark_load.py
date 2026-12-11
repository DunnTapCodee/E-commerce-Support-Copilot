"""Real HTTP Load Capacity & Realistic Virtual User Step-Load Benchmark.

Measures actual Throughput (RPS), Average (avg_ms), p50/p95/p99 latency, and Error Rate
across step-load concurrency levels until degradation/SLA ceiling, using strictly
Nginx-routed `/api/...` paths so results reflect either local or deployed VM hosts accurately.
"""
from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import os
import platform
import socket
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import httpx

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from contracts.schemas import get_system_now

DEFAULT_OUTPUT_PATH = ROOT_DIR / "reports" / "load_benchmark_summary.json"


def _detect_ram_gib() -> Optional[float]:
    """Detect total system RAM in GiB using stdlib (Linux /proc/meminfo or Windows API)."""
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        try:
            for line in meminfo.read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return round(kb / (1024.0 * 1024.0), 2)
        except Exception:
            pass
    if sys.platform == "win32":
        try:
            class _MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return round(stat.ullTotalPhys / (1024.0 ** 3), 2)
        except Exception:
            pass
    return None


def collect_host_spec() -> Dict[str, Any]:
    """Capture host CPU, RAM, OS, and hostname metadata for transparent reporting."""
    return {
        "hostname": socket.gethostname(),
        "os": f"{platform.system()} {platform.release()}".strip(),
        "arch": platform.machine() or "unknown",
        "cpu_cores": os.cpu_count() or 1,
        "ram_total_gib": _detect_ram_gib(),
    }


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_vals) - 1)))
    idx = max(0, min(len(sorted_vals) - 1, idx))
    return round(sorted_vals[idx], 1)


def _summarize_latencies(
    concurrency: int,
    total_requests: int,
    latencies: List[float],
    errors: int,
    duration_sec: float,
    error_samples: List[str],
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    sorted_lat = sorted(latencies)
    success_count = len(latencies)
    dur = max(0.001, duration_sec)
    row: Dict[str, Any] = {
        "concurrency": concurrency,
        "total_requests": total_requests,
        "success_count": success_count,
        "error_count": errors,
        "error_rate_pct": round((errors / total_requests) * 100.0, 2) if total_requests else 0.0,
        "duration_sec": round(dur, 2),
        "throughput_rps": round(success_count / dur, 2),
        "avg_ms": round(sum(sorted_lat) / success_count, 1) if success_count else 0.0,
        "p50_ms": _percentile(sorted_lat, 50),
        "p95_ms": _percentile(sorted_lat, 95),
        "p99_ms": _percentile(sorted_lat, 99),
        "sample_errors": error_samples[:5],
    }
    if extra:
        row.update(extra)
    return row


async def _run_concurrent_batch(
    client: httpx.AsyncClient,
    concurrency: int,
    total_requests: int,
    request_fn: Callable[[httpx.AsyncClient, int], Awaitable[int]],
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
                    if len(error_samples) < 5:
                        error_samples.append(f"HTTP {status_code}")
            except Exception as exc:
                errors += 1
                if len(error_samples) < 5:
                    error_samples.append(type(exc).__name__)

    t_start = time.perf_counter()
    await asyncio.gather(*(_one(i) for i in range(total_requests)))
    return _summarize_latencies(
        concurrency=concurrency,
        total_requests=total_requests,
        latencies=latencies,
        errors=errors,
        duration_sec=time.perf_counter() - t_start,
        error_samples=error_samples,
    )


async def _run_virtual_user_step(
    client: httpx.AsyncClient,
    ccu: int,
    rounds_per_vu: int,
    think_time_sec: float,
    run_tag: str,
    per_vu_ip: bool,
) -> Dict[str, Any]:
    """Simulate `ccu` concurrent real portal users with session query + read + think-time."""
    latencies: List[float] = []
    errors = 0
    error_samples: List[str] = []
    queries = (
        "Chính sách đổi trả hàng Tiki Trading quy định bao nhiêu ngày?",
        "Đơn hàng ORD-1001 của mình hiện đang ở đâu rồi?",
        "Phí giao hàng tiêu chuẩn của Tiki tính như thế nào?",
    )

    async def _virtual_user(vu_idx: int) -> None:
        nonlocal errors
        # Stagger initial connection slightly to mimic real arrivals rather than a 0ms thundering herd
        if ccu > 1:
            await asyncio.sleep(min(0.8, (vu_idx / max(ccu, 1)) * 0.5))

        headers = {"X-Forwarded-For": f"10.24.{ccu % 250}.{(vu_idx % 250) + 1}"} if per_vu_ip else {}
        sess_id = f"load-vu-{run_tag}-{ccu}-{vu_idx}"

        for rnd in range(rounds_per_vu):
            q = queries[(vu_idx + rnd) % len(queries)]
            t0 = time.perf_counter()
            try:
                resp = await client.post(
                    "/api/v1/copilot/query",
                    json={"query": q, "session_id": sess_id, "customer_id": "demo-customer"},
                    headers=headers,
                )
                dt = (time.perf_counter() - t0) * 1000.0
                if 200 <= resp.status_code < 300:
                    latencies.append(dt)
                else:
                    errors += 1
                    if len(error_samples) < 5:
                        error_samples.append(f"HTTP {resp.status_code}")
            except Exception as exc:
                errors += 1
                if len(error_samples) < 5:
                    error_samples.append(type(exc).__name__)

            if rnd + 1 < rounds_per_vu and think_time_sec > 0:
                await asyncio.sleep(think_time_sec)

    t_start = time.perf_counter()
    await asyncio.gather(*(_virtual_user(i) for i in range(ccu)))
    return _summarize_latencies(
        concurrency=ccu,
        total_requests=ccu * rounds_per_vu,
        latencies=latencies,
        errors=errors,
        duration_sec=time.perf_counter() - t_start,
        error_samples=error_samples,
        extra={"think_time_sec": think_time_sec, "rounds_per_vu": rounds_per_vu},
    )


def compute_capacity_summary(
    scenarios: List[Dict[str, Any]],
    sla_p95_e2e_ms: float = 15000.0,
    sla_max_error_pct: float = 1.0,
    e2e_stop_reason: str = "completed_all_steps",
) -> Dict[str, Any]:
    """Compute highest sustainable CCU meeting error-rate and latency SLAs for each scenario."""
    by_id = {sc.get("id"): sc for sc in scenarios}

    def _best_run(sc_id: str, max_p95: Optional[float]) -> Optional[Dict[str, Any]]:
        runs = (by_id.get(sc_id) or {}).get("runs") or []
        passing = [
            r for r in runs
            if r.get("success_count", 0) > 0
            and float(r.get("error_rate_pct", 100.0)) <= sla_max_error_pct
            and (max_p95 is None or float(r.get("p95_ms", 0.0)) <= max_p95)
        ]
        if not passing:
            return None
        return max(passing, key=lambda r: int(r.get("concurrency", 0)))

    best_e2e = _best_run("e2e_copilot_query", sla_p95_e2e_ms)
    best_ack = _best_run("fast_ack_write", 6000.0)
    best_stats = _best_run("gateway_health_stats", 8000.0)
    e2e_runs = (by_id.get("e2e_copilot_query") or {}).get("runs") or []

    return {
        "sla_p95_e2e_ms": sla_p95_e2e_ms,
        "sla_max_error_pct": sla_max_error_pct,
        "max_sustainable_ccu_e2e": best_e2e["concurrency"] if best_e2e else 0,
        "avg_ms_at_max_e2e": best_e2e["avg_ms"] if best_e2e else None,
        "p95_ms_at_max_e2e": best_e2e["p95_ms"] if best_e2e else None,
        "peak_tested_ccu_e2e": max((int(r["concurrency"]) for r in e2e_runs), default=0),
        "max_sustainable_ccu_fast_ack": best_ack["concurrency"] if best_ack else 0,
        "avg_ms_at_max_fast_ack": best_ack["avg_ms"] if best_ack else None,
        "max_sustainable_ccu_stats": best_stats["concurrency"] if best_stats else 0,
        "avg_ms_at_max_stats": best_stats["avg_ms"] if best_stats else None,
        "e2e_stop_reason": e2e_stop_reason,
    }


def _parse_steps(raw: str, default: Tuple[int, ...]) -> List[int]:
    vals = []
    for tok in (raw or "").split(","):
        tok = tok.strip()
        if tok.isdigit() and int(tok) > 0:
            vals.append(int(tok))
    return vals or list(default)


async def run_load_benchmark(
    base_url: str,
    include_e2e: bool = True,
    stats_steps: Optional[List[int]] = None,
    ack_steps: Optional[List[int]] = None,
    e2e_steps: Optional[List[int]] = None,
    rounds_per_vu: int = 2,
    think_time_sec: float = 3.0,
    per_vu_ip: bool = True,
    max_error_stop_pct: float = 5.0,
    sla_p95_e2e_ms: float = 15000.0,
) -> Dict[str, Any]:
    target = base_url.rstrip("/")
    limits = httpx.Limits(max_keepalive_connections=120, max_connections=200, keepalive_expiry=30.0)
    timeout = httpx.Timeout(45.0, connect=8.0)
    scenarios: List[Dict[str, Any]] = []
    run_tag = uuid.uuid4().hex[:6]
    e2e_stop_reason = "skipped" if not include_e2e else "completed_all_steps"

    s1_steps = stats_steps or [10, 25, 50, 75, 100]
    s2_steps = ack_steps or [10, 25, 50, 75]
    s3_steps = e2e_steps or [5, 10, 15, 20, 30, 40, 50]

    async with httpx.AsyncClient(base_url=target, limits=limits, timeout=timeout) as client:
        # Scenario 1: Gateway API Read + Telemetry Stats (Nginx-safe /api/ routes only)
        s1_runs: List[Dict[str, Any]] = []
        for ccu in s1_steps:
            total = max(ccu * 2, 40)

            async def _req_stats(cl: httpx.AsyncClient, idx: int, _ccu: int = ccu) -> int:
                ep = "/api/v1/copilot/ops/security-capacity" if idx % 2 == 0 else "/api/v1/copilot/stats"
                headers = {"X-Forwarded-For": f"10.21.{_ccu % 250}.{(idx % _ccu) % 250 + 1}"} if per_vu_ip else {}
                r = await cl.get(ep, headers=headers)
                return r.status_code

            res = await _run_concurrent_batch(client, ccu, total, _req_stats)
            s1_runs.append(res)
            if res["error_rate_pct"] > max_error_stop_pct:
                break
        scenarios.append({
            "id": "gateway_health_stats",
            "name": "Gateway + Telemetry Stats (Đọc SQLite WAL & Cache)",
            "endpoint": "GET /api/v1/copilot/ops/security-capacity, /stats",
            "runs": s1_runs,
        })

        # Scenario 2: Fast Acknowledgement (Input Classify + SQLite Conversation WAL Write)
        s2_runs: List[Dict[str, Any]] = []
        for ccu in s2_steps:
            total = max(int(ccu * 1.5), 30)

            async def _req_ack(cl: httpx.AsyncClient, idx: int, _ccu: int = ccu) -> int:
                headers = {"X-Forwarded-For": f"10.22.{_ccu % 250}.{(idx % _ccu) % 250 + 1}"} if per_vu_ip else {}
                r = await cl.post(
                    "/api/v1/copilot/fast_ack",
                    json={
                        "query": "Kiểm tra đơn ORD-1001 giúp mình với",
                        "session_id": f"load-ack-{run_tag}-{_ccu}-{idx % _ccu}",
                        "customer_id": "demo-customer",
                    },
                    headers=headers,
                )
                return r.status_code

            res = await _run_concurrent_batch(client, ccu, total, _req_ack)
            s2_runs.append(res)
            if res["error_rate_pct"] > max_error_stop_pct:
                break
        scenarios.append({
            "id": "fast_ack_write",
            "name": "Fast Ack (Phân loại nhanh + Ghi SQLite WAL đồng thời)",
            "endpoint": "POST /api/v1/copilot/fast_ack",
            "runs": s2_runs,
        })

        # Scenario 3: Realistic Virtual Users Step-Load on Full E2E Copilot Query
        if include_e2e:
            s3_runs: List[Dict[str, Any]] = []
            for ccu in s3_steps:
                res = await _run_virtual_user_step(
                    client,
                    ccu=ccu,
                    rounds_per_vu=rounds_per_vu,
                    think_time_sec=think_time_sec,
                    run_tag=run_tag,
                    per_vu_ip=per_vu_ip,
                )
                s3_runs.append(res)
                if res["error_rate_pct"] > max_error_stop_pct:
                    e2e_stop_reason = f"stopped_at_ccu_{ccu}_error_{res['error_rate_pct']}pct"
                    break
                if res["p95_ms"] > sla_p95_e2e_ms * 1.75:
                    e2e_stop_reason = f"stopped_at_ccu_{ccu}_latency_p95_{res['p95_ms']}ms"
                    break
            scenarios.append({
                "id": "e2e_copilot_query",
                "name": f"Virtual Users E2E (Think-time {think_time_sec}s, {rounds_per_vu} lượt/user)",
                "endpoint": "POST /api/v1/copilot/query",
                "runs": s3_runs,
            })

    host_spec = collect_host_spec()
    capacity_summary = compute_capacity_summary(
        scenarios,
        sla_p95_e2e_ms=sla_p95_e2e_ms,
        sla_max_error_pct=1.0,
        e2e_stop_reason=e2e_stop_reason,
    )
    report = {
        "timestamp": get_system_now(),
        "target_base_url": target,
        "methodology": {
            "mode": "step_load_virtual_users",
            "think_time_sec": think_time_sec,
            "rounds_per_vu": rounds_per_vu,
            "per_vu_ip_simulation": per_vu_ip,
        },
        "host_spec": host_spec,
        "capacity_summary": capacity_summary,
        "scenarios": scenarios,
    }
    DEFAULT_OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_OUTPUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run step-load & realistic virtual-user HTTP benchmark.")
    parser.add_argument("--base-url", default="http://127.0.0.1:18000", help="Target Gateway or Nginx URL")
    parser.add_argument("--skip-e2e", action="store_true", help="Skip external-LLM E2E query scenario")
    parser.add_argument("--stats-steps", default="10,25,50,75,100", help="Comma-separated CCU steps for stats read")
    parser.add_argument("--ack-steps", default="10,25,50,75", help="Comma-separated CCU steps for fast_ack")
    parser.add_argument("--e2e-steps", default="5,10,15,20,30,40,50", help="Comma-separated CCU steps for E2E VUs")
    parser.add_argument("--rounds", type=int, default=2, help="Number of turns per Virtual User in E2E step")
    parser.add_argument("--think-time", type=float, default=3.0, help="Think-time seconds between VU turns")
    parser.add_argument("--no-per-vu-ip", action="store_true", help="Disable per-VU X-Forwarded-For simulation")
    parser.add_argument("--sla-p95-ms", type=float, default=15000.0, help="E2E P95 SLA threshold in ms")
    args = parser.parse_args()

    report = asyncio.run(
        run_load_benchmark(
            args.base_url,
            include_e2e=not args.skip_e2e,
            stats_steps=_parse_steps(args.stats_steps, (10, 25, 50, 75, 100)),
            ack_steps=_parse_steps(args.ack_steps, (10, 25, 50, 75)),
            e2e_steps=_parse_steps(args.e2e_steps, (5, 10, 15, 20, 30, 40, 50)),
            rounds_per_vu=max(1, args.rounds),
            think_time_sec=max(0.0, args.think_time),
            per_vu_ip=not args.no_per_vu_ip,
            sla_p95_e2e_ms=args.sla_p95_ms,
        )
    )
    hs = report["host_spec"]
    cs = report["capacity_summary"]
    print(
        f"[LoadBenchmark] Target={report['target_base_url']} | Host={hs['hostname']} "
        f"({hs['cpu_cores']} vCPU, {hs['ram_total_gib']} GiB RAM, {hs['os']}) @ {report['timestamp']}"
    )
    for sc in report["scenarios"]:
        print(f"\nScenario: {sc['name']} ({sc['endpoint']})")
        for r in sc["runs"]:
            print(
                f"  CCU={r['concurrency']:>3} | {r['success_count']}/{r['total_requests']} ok "
                f"({r['error_rate_pct']}% err) | {r['throughput_rps']} RPS | "
                f"avg={r['avg_ms']}ms | p50={r['p50_ms']}ms | p95={r['p95_ms']}ms | p99={r['p99_ms']}ms"
            )
    print(
        f"\n[CapacitySummary] Max E2E CCU={cs['max_sustainable_ccu_e2e']} "
        f"(avg={cs['avg_ms_at_max_e2e']}ms, p95={cs['p95_ms_at_max_e2e']}ms, stop={cs['e2e_stop_reason']})"
    )
    print(f"[LoadBenchmark] Saved JSON report -> {DEFAULT_OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
