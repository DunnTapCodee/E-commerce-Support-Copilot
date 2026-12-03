"""Unified process supervisor for running all 6 FastAPI services in a Hugging Face Docker Space."""
from __future__ import annotations

from collections import deque
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Deque, Dict, List
import urllib.request

STORAGE_DIR = Path("/tmp/copilot_storage")
MAX_RESTARTS_PER_MINUTE = 5
HEALTH_TIMEOUT_SECONDS = 45.0


def build_base_env() -> Dict[str, str]:
    """Prepare shared non-secret environment defaults without overriding Space Secrets."""
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    defaults = {
        "PYTHONPATH": "/app",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "DB_PATH": str(STORAGE_DIR / "copilot_telemetry.sqlite3"),
        "CONVERSATIONS_DB_PATH": str(STORAGE_DIR / "copilot_conversations.sqlite3"),
        "RELEASE_REGISTRY_PATH": str(STORAGE_DIR / "release_config_registry.json"),
        "INTENT_MODEL_DIR": "/app/artifacts/models/intent",
        "POLICIES_PATH": "/app/data/knowledge_base/policies.json",
        "AUDIT_LOGS_PATH": "/app/data/knowledge_base/policy_audit_logs.json",
        "INDEX_PATH": "/app/artifacts/vector_store/policy_index.pkl",
        "MOCK_ORDERS_PATH": "/app/data/mock_orders.json",
        "RETRIEVAL_METHOD": "bm25",
        "INTENT_BACKEND": "llm",
        "INTENT_ROUTING_MODE": "router",
        "INTENT_CONFIDENCE_THRESHOLD": "0.60",
        "INTENT_SERVICE_URL": "http://127.0.0.1:8005",
        "RAG_SERVICE_URL": "http://127.0.0.1:8002",
        "TELEMETRY_SERVICE_URL": "http://127.0.0.1:8003",
        "DOCUMENT_SERVICE_URL": "http://127.0.0.1:8004",
        "CONVERSATION_SERVICE_URL": "http://127.0.0.1:8006",
    }
    for key, value in defaults.items():
        env.setdefault(key, value)
    return env


def spawn_service(name: str, module_app: str, host: str, port: int, base_env: Dict[str, str]) -> subprocess.Popen:
    """Spawn a single uvicorn FastAPI service with an explicit PORT override."""
    proc_env = dict(base_env)
    proc_env["PORT"] = str(port)
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        module_app,
        "--host",
        host,
        "--port",
        str(port),
    ]
    print(f"[hf-supervisor] Starting {name} on {host}:{port}", flush=True)
    return subprocess.Popen(cmd, cwd="/app", env=proc_env)


def wait_for_health(name: str, port: int, proc: subprocess.Popen, timeout_sec: float = HEALTH_TIMEOUT_SECONDS) -> None:
    """Block until a service responds HTTP 200 on /health or raise RuntimeError."""
    url = f"http://127.0.0.1:{port}/health"
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Service {name} exited early during startup with code {proc.returncode}")
        try:
            with urllib.request.urlopen(url, timeout=2.0) as resp:
                if resp.status == 200:
                    print(f"[hf-supervisor] {name} healthy on :{port}", flush=True)
                    return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {name} health check on {url}")


def main() -> int:
    base_env = build_base_env()
    gateway_port = int(base_env.get("PORT", "7860"))

    internal_specs = [
        ("intent_service", "services.intent_service.src.main:app", 8005),
        ("rag_service", "services.rag_service.src.main:app", 8002),
        ("telemetry_service", "services.telemetry_service.src.main:app", 8003),
        ("document_service", "services.document_service.src.main:app", 8004),
        ("conversation_service", "services.conversation_service.src.main:app", 8006),
    ]
    gateway_spec = ("gateway", "services.gateway.src.main:app", gateway_port)

    processes: Dict[str, subprocess.Popen] = {}
    restart_history: Dict[str, Deque[float]] = {name: deque() for name, _, _ in [*internal_specs, gateway_spec]}
    shutting_down = False

    def shutdown_all(signum=None, frame=None) -> None:
        nonlocal shutting_down
        if shutting_down:
            return
        shutting_down = True
        print(f"[hf-supervisor] Received signal {signum}; stopping all services...", flush=True)
        for name, proc in list(processes.items()):
            if proc.poll() is None:
                try:
                    proc.terminate()
                except Exception:
                    pass
        time.sleep(1.5)
        for name, proc in list(processes.items()):
            if proc.poll() is None:
                try:
                    proc.kill()
                except Exception:
                    pass

    signal.signal(signal.SIGINT, shutdown_all)
    signal.signal(signal.SIGTERM, shutdown_all)

    try:
        for name, module_app, port in internal_specs:
            proc = spawn_service(name, module_app, "127.0.0.1", port, base_env)
            processes[name] = proc

        for name, _, port in internal_specs:
            wait_for_health(name, port, processes[name])

        gw_name, gw_module, gw_port = gateway_spec
        processes[gw_name] = spawn_service(gw_name, gw_module, "0.0.0.0", gw_port, base_env)
        wait_for_health(gw_name, gw_port, processes[gw_name])
        print(f"[hf-supervisor] All 6 services online. Public Gateway listening on :{gw_port}", flush=True)

        all_specs: List[tuple[str, str, str, int]] = [
            (n, m, "127.0.0.1", p) for n, m, p in internal_specs
        ] + [(gw_name, gw_module, "0.0.0.0", gw_port)]

        while not shutting_down:
            time.sleep(2.0)
            now = time.monotonic()
            for name, module_app, host, port in all_specs:
                proc = processes[name]
                code = proc.poll()
                if code is None:
                    continue
                if shutting_down:
                    break

                history = restart_history[name]
                while history and now - history[0] > 60.0:
                    history.popleft()
                history.append(now)

                if len(history) > MAX_RESTARTS_PER_MINUTE:
                    print(
                        f"[hf-supervisor] {name} crashed {len(history)} times within 60s (last code={code}); exiting.",
                        flush=True,
                    )
                    shutdown_all()
                    return 1

                backoff = min(2 ** (len(history) - 1), 8)
                print(
                    f"[hf-supervisor] {name} exited with code {code}; restarting in {backoff}s...",
                    flush=True,
                )
                time.sleep(backoff)
                if shutting_down:
                    break
                processes[name] = spawn_service(name, module_app, host, port, base_env)
                try:
                    wait_for_health(name, port, processes[name], timeout_sec=30.0)
                except Exception as exc:
                    print(f"[hf-supervisor] Warning during {name} restart health check: {exc}", flush=True)

    except Exception as exc:
        print(f"[hf-supervisor] Fatal startup error: {exc}", flush=True)
        shutdown_all()
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
