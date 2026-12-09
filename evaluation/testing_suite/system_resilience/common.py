"""Shared isolated 6-service ASGI harness and helpers for Part 3 (T-3.1..T-3.3)."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gc
import json
from pathlib import Path
import shutil
import tempfile
from typing import Any, Callable, Coroutine, Dict, List, Optional, Tuple, TypeVar
from unittest.mock import patch

import httpx

import services.conversation_service.src.dialogue_state as conv_dialogue_state
import services.conversation_service.src.dialogue_state.state as conv_state_mod
import services.conversation_service.src.main as conv_main
import services.conversation_service.src.memory.async_worker as conv_memory_worker
import services.document_service.src.main as doc_main
import services.document_service.src.policy_filter as doc_policy_filter
import services.document_service.src.policy_manager as doc_policy_manager_mod
import services.document_service.src.routers.document_router as doc_router
import services.gateway.src.main as gateway_main
import services.intent_service.src.main as intent_main
import services.rag_service.src.main as rag_main
import services.telemetry_service.src.main as telemetry_main

from evaluation.testing_suite.behavioral.common import temporary_env
from services.conversation_service.src.clients.intent_client import IntentServiceClient
from services.conversation_service.src.clients.rag_client import RAGServiceClient
from services.conversation_service.src.dialogue_state.sqlite_state_store import PersistentStateStore
from services.document_service.src.policy_manager import PolicyManager
from services.intent_service.src.predictor import IntentPredictor
from services.rag_service.src.indexer import PolicyVectorIndexer
from services.rag_service.src.ingestion import load_policy_documents
from services.rag_service.src.retriever import PolicyRetriever
from services.telemetry_service.src.database import init_db
from services.telemetry_service.src.repository import TelemetryRepository

T = TypeVar("T")

SERVICE_APPS: Dict[int, Any] = {
    8000: gateway_main.app,
    8002: rag_main.app,
    8003: telemetry_main.app,
    8004: doc_main.app,
    8005: intent_main.app,
    8006: conv_main.app,
}

HOST_PORT_MAP: Dict[str, int] = {
    "gateway": 8000,
    "rag_service": 8002,
    "telemetry_service": 8003,
    "document_service": 8004,
    "intent_service": 8005,
    "conversation_service": 8006,
}

INTERNAL_HOSTS = set(HOST_PORT_MAP.keys()) | {"127.0.0.1", "localhost", "testserver"}


def run_async_isolated(coro_fn: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Execute an async coroutine safely on a private event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro_fn())
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(coro_fn())).result()


def parse_sse_events(raw_text: str) -> List[Dict[str, Any]]:
    """Parse raw text/event-stream payload into structured {event, data} frames."""
    events: List[Dict[str, Any]] = []
    current_event = "message"
    data_lines: List[str] = []

    for line in raw_text.splitlines():
        if line == "":
            if data_lines:
                raw_data = "\n".join(data_lines)
                try:
                    parsed: Any = json.loads(raw_data)
                except Exception:
                    parsed = raw_data
                events.append({"event": current_event, "data": parsed})
                current_event = "message"
                data_lines = []
            continue
        if line.startswith("event:"):
            current_event = line[len("event:") :].strip()
        elif line.startswith("data:"):
            data_lines.append(line[len("data:") :].strip())

    if data_lines:
        raw_data = "\n".join(data_lines)
        try:
            parsed = json.loads(raw_data)
        except Exception:
            parsed = raw_data
        events.append({"event": current_event, "data": parsed})

    return events


class MultiServiceASGITransport(httpx.AsyncBaseTransport):
    """Route internal microservice HTTP calls in-process across all 6 FastAPI apps."""

    def __init__(self) -> None:
        self._transports: Dict[int, httpx.ASGITransport] = {
            port: httpx.ASGITransport(app=app) for port, app in SERVICE_APPS.items()
        }
        self.faults: Dict[int, str] = {}
        self.call_counts: Dict[int, int] = {port: 0 for port in SERVICE_APPS}
        self.outbound_calls: List[str] = []

    def resolve_port(self, url: httpx.URL) -> Optional[int]:
        host = (url.host or "").lower()
        if host not in INTERNAL_HOSTS:
            return None
        if url.port in self._transports:
            return url.port
        return HOST_PORT_MAP.get(host, 8000)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        port = self.resolve_port(request.url)
        if port is None:
            self.outbound_calls.append(str(request.url))
            raise httpx.ConnectError(
                f"Blocked external outbound HTTP call in offline harness: {request.url}",
                request=request,
            )

        self.call_counts[port] = self.call_counts.get(port, 0) + 1
        fault = self.faults.get(port)
        if fault == "connect_error":
            raise httpx.ConnectError(f"Simulated connection error on port {port}", request=request)
        if fault == "timeout":
            raise httpx.ReadTimeout(f"Simulated read timeout on port {port}", request=request)
        if fault == "http_503":
            return httpx.Response(
                503,
                json={"detail": f"Simulated service unavailable on port {port}"},
                request=request,
            )

        return await self._transports[port].handle_async_request(request)

    async def aclose(self) -> None:
        for transport in self._transports.values():
            await transport.aclose()


class MultiServiceASGIHarness:
    """Isolated 6-service ASGI + temporary SQLite/KB environment for Part 3 checks."""

    def __init__(self, root: Path, intent_backend: str = "llm") -> None:
        self.root = root
        self.intent_backend = intent_backend
        self.transport = MultiServiceASGITransport()
        self._stack = ExitStack()
        self._tmp_dir_obj: Optional[tempfile.TemporaryDirectory] = None
        self.tmp_dir: Optional[Path] = None
        self.conv_store: Optional[PersistentStateStore] = None
        self.tel_repo: Optional[TelemetryRepository] = None
        self.policy_mgr: Optional[PolicyManager] = None
        self.rag_indexer: Optional[PolicyVectorIndexer] = None
        self.rag_retriever: Optional[PolicyRetriever] = None
        self.intent_predictor: Optional[IntentPredictor] = None
        self.mock_orders_path: Optional[Path] = None
        self.outbound_sync_calls: List[str] = []

    @property
    def call_counts(self) -> Dict[int, int]:
        return self.transport.call_counts

    @property
    def outbound_calls(self) -> List[str]:
        return [*self.transport.outbound_calls, *self.outbound_sync_calls]

    def set_fault(self, port: int, mode: Optional[str]) -> None:
        if mode is None:
            self.transport.faults.pop(port, None)
        else:
            self.transport.faults[port] = mode
        IntentServiceClient._client = None
        RAGServiceClient._client = None

    def clear_faults(self) -> None:
        self.transport.faults.clear()
        IntentServiceClient._client = None
        RAGServiceClient._client = None

    def new_async_client(self, **kwargs: Any) -> httpx.AsyncClient:
        clean_kwargs = {k: v for k, v in kwargs.items() if k != "transport"}
        return self._real_async_client(transport=self.transport, **clean_kwargs)

    async def flush_background_tasks(self, settle_seconds: float = 0.08) -> None:
        """Yield and settle any asyncio tasks spawned by streaming endpoints on current loop."""
        current = asyncio.current_task()
        await asyncio.sleep(settle_seconds)
        pending = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
        if pending:
            await asyncio.wait(pending, timeout=0.5)

    def _prepare_temp_data(self, tmp_dir: Path) -> Tuple[Path, Path, Path]:
        src_policies = self.root / "data" / "knowledge_base" / "policies.json"
        dst_policies = tmp_dir / "policies.json"
        if src_policies.exists():
            shutil.copyfile(src_policies, dst_policies)
        else:
            dst_policies.write_text(
                json.dumps(
                    [
                        {
                            "doc_id": "POL-RET-001",
                            "category": "return_refund",
                            "title": "Chính sách đổi trả tiêu chuẩn 30 ngày",
                            "content": "Khách hàng được đổi trả sản phẩm nguyên tem trong vòng 30 ngày kể từ khi nhận hàng.",
                            "version": "1.0",
                            "is_active": True,
                            "policy_type": "permanent",
                            "tags": ["đổi trả", "30 ngày"],
                        },
                        {
                            "doc_id": "POL-SHIP-001",
                            "category": "shipping",
                            "title": "Thời gian giao hàng tiêu chuẩn",
                            "content": "Thời gian giao hàng tiêu chuẩn từ 1 đến 3 ngày làm việc.",
                            "version": "1.0",
                            "is_active": True,
                            "policy_type": "permanent",
                            "tags": ["giao hàng", "thời gian"],
                        },
                    ],
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

        dst_audit = tmp_dir / "policy_audit_logs.json"
        dst_audit.write_text("[]", encoding="utf-8")

        src_orders = self.root / "data" / "mock_orders.json"
        dst_orders = tmp_dir / "mock_orders.json"
        if src_orders.exists():
            shutil.copyfile(src_orders, dst_orders)
        else:
            dst_orders.write_text(
                json.dumps(
                    [
                        {
                            "order_id": "ORD-1001",
                            "customer_id": "CUST-1001",
                            "customer_name": "Bùi Thị An",
                            "phone": "0912345678",
                            "order_status": "Shipping",
                            "total_amount": 450000,
                            "payment_method": "MOMO",
                            "items": [{"product_id": "P-1", "name": "Bình giữ nhiệt", "quantity": 1, "price": 450000}],
                        },
                        {
                            "order_id": "ORD-1002",
                            "customer_id": "CUST-1002",
                            "customer_name": "Phan Văn An",
                            "phone": "0987654321",
                            "order_status": "Shipping",
                            "total_amount": 550000,
                            "payment_method": "COD",
                            "items": [{"product_id": "P-2", "name": "Chuột không dây", "quantity": 1, "price": 550000}],
                        },
                    ],
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        return dst_policies, dst_audit, dst_orders

    def __enter__(self) -> "MultiServiceASGIHarness":
        self._stack.__enter__()
        self._stack.enter_context(
            temporary_env(
                {
                    "DISABLE_EXTERNAL_LLM": "true",
                    "DISABLE_CONTINUAL_LEARNING_CSV_EXPORT": "true",
                }
            )
        )
        self._tmp_dir_obj = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.tmp_dir = Path(self._tmp_dir_obj.name)

        policies_path, audit_path, orders_path = self._prepare_temp_data(self.tmp_dir)
        self.mock_orders_path = orders_path

        conv_db = self.tmp_dir / "conv.sqlite3"
        tel_db = self.tmp_dir / "tel.sqlite3"
        self.conv_store = PersistentStateStore(conv_db)
        init_db(tel_db, orders_path)
        self.tel_repo = TelemetryRepository(tel_db, orders_path)
        self.policy_mgr = PolicyManager(policies_path=str(policies_path), audit_logs_path=str(audit_path))

        docs = load_policy_documents(policies_path)
        self.rag_indexer = PolicyVectorIndexer()
        self.rag_indexer.fit_and_save(docs, self.tmp_dir / "policy_index.pkl")
        self.rag_retriever = PolicyRetriever(self.rag_indexer, method="bm25")

        intent_dir = self.root / "artifacts" / "models" / "intent"
        self.intent_predictor = IntentPredictor(model_source=str(intent_dir), intent_backend=self.intent_backend)

        self._real_async_client = httpx.AsyncClient
        transport = self.transport

        def _client_factory(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
            clean_kwargs = {k: v for k, v in kwargs.items() if k != "transport"}
            return self._real_async_client(transport=transport, **clean_kwargs)

        def _blocked_sync_post(url: str, *args: Any, **kwargs: Any) -> Any:
            self.outbound_sync_calls.append(str(url))
            raise RuntimeError(f"Blocked external sync POST in offline harness: {url}")

        # Swap module singletons cleanly
        self._stack.enter_context(patch.object(conv_main, "state_store", self.conv_store))
        self._stack.enter_context(patch.object(conv_dialogue_state, "state_store", self.conv_store))
        self._stack.enter_context(patch.object(conv_dialogue_state, "persistent_state_store", self.conv_store))
        self._stack.enter_context(patch.object(conv_state_mod, "state_store", self.conv_store))
        self._stack.enter_context(patch.object(conv_memory_worker, "state_store", self.conv_store))
        self._stack.enter_context(
            patch.object(conv_main, "append_single_interaction_to_csv", lambda *a, **kw: None)
        )

        self._stack.enter_context(patch.object(telemetry_main, "repo_instance", self.tel_repo))
        self._stack.enter_context(patch.object(doc_main, "policy_manager", self.policy_mgr))
        self._stack.enter_context(patch.object(doc_policy_manager_mod, "policy_manager", self.policy_mgr))
        self._stack.enter_context(patch.object(doc_policy_filter, "policy_manager", self.policy_mgr))
        self._stack.enter_context(patch.object(doc_router, "policy_manager", self.policy_mgr))

        self._stack.enter_context(patch.object(rag_main, "POLICIES_PATH", policies_path))
        self._stack.enter_context(patch.object(rag_main, "INDEX_PATH", self.tmp_dir / "policy_index.pkl"))
        self._stack.enter_context(patch.object(rag_main, "RETRIEVAL_METHOD", "bm25"))
        self._stack.enter_context(patch.object(rag_main, "indexer_instance", self.rag_indexer))
        self._stack.enter_context(patch.object(rag_main, "retriever_instance", self.rag_retriever))
        self._stack.enter_context(patch.object(intent_main, "predictor_instance", self.intent_predictor))
        self._stack.enter_context(patch.object(intent_main, "load_error", None))

        self._stack.enter_context(patch("httpx.AsyncClient", side_effect=_client_factory))
        self._stack.enter_context(patch("contracts.llm_failover.requests.post", side_effect=_blocked_sync_post))

        IntentServiceClient._client = None
        RAGServiceClient._client = None
        gateway_main.conversation_circuit_breaker.reset()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        try:
            gateway_main.conversation_circuit_breaker.reset()
            IntentServiceClient._client = None
            RAGServiceClient._client = None
            self.conv_store = None
            self.tel_repo = None
            self._stack.__exit__(exc_type, exc, tb)
            gc.collect()
        finally:
            if self._tmp_dir_obj is not None:
                self._tmp_dir_obj.cleanup()
