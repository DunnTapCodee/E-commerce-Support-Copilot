"""HTTP client wrappers for asynchronous inter-service communication."""
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional
import httpx

from contracts.schemas import (
    AuditLogCreate,
    HumanActionUpdate,
    IntentPredictionRequest,
    IntentPredictionResponse,
    OrderCancelRequest,
    RAGGenerateRequest,
    RAGGenerateResponse,
    RAGRetrieveRequest,
    RetrievedDocument,
    RawPolicyFilterRequest,
    PolicyCreateRequest,
    PolicyRollbackRequest,
)
from services.gateway.src.config import (
    CONVERSATION_SERVICE_URL,
    DOCUMENT_SERVICE_URL,
    INTENT_SERVICE_URL,
    RAG_SERVICE_URL,
    TELEMETRY_SERVICE_URL,
)

_REAL_HTTPX_ASYNC_CLIENT = httpx.AsyncClient


class MicroserviceClients:
    """Manages persistent pooled HTTP connections to downstream services."""

    _shared_pool: Optional[httpx.AsyncClient] = None

    def __init__(self):
        self.timeout = httpx.Timeout(10.0, connect=3.0)
        self.llm_timeout = httpx.Timeout(35.0, connect=5.0)

    @asynccontextmanager
    async def _client(self, timeout: Optional[httpx.Timeout] = None):
        """Reuse shared connection pool in runtime while honoring test mocks on httpx.AsyncClient."""
        req_timeout = timeout or self.timeout
        if httpx.AsyncClient is not _REAL_HTTPX_ASYNC_CLIENT:
            async with httpx.AsyncClient(timeout=req_timeout) as mocked_client:
                yield mocked_client
            return

        if self.__class__._shared_pool is None or self.__class__._shared_pool.is_closed:
            limits = httpx.Limits(max_keepalive_connections=50, max_connections=200, keepalive_expiry=30.0)
            self.__class__._shared_pool = _REAL_HTTPX_ASYNC_CLIENT(timeout=req_timeout, limits=limits)
        yield self.__class__._shared_pool

    async def predict_intent(self, query: str) -> IntentPredictionResponse:
        """Call intent_service:8005/predict."""
        async with self._client(self.timeout) as client:
            resp = await client.post(
                f"{INTENT_SERVICE_URL}/predict",
                json=IntentPredictionRequest(query=query).model_dump(),
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return IntentPredictionResponse(**resp.json())

    async def retrieve_policies(
        self, query: str, intent: Optional[str] = None, top_k: int = 3, filter_active_only: bool = False
    ) -> List[RetrievedDocument]:
        """Call rag_service:8002/retrieve."""
        async with self._client(self.timeout) as client:
            req_data = RAGRetrieveRequest(
                query=query, intent=intent, top_k=top_k, filter_active_only=filter_active_only
            )
            resp = await client.post(
                f"{RAG_SERVICE_URL}/retrieve",
                json=req_data.model_dump(),
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list):
                docs = data
            elif isinstance(data, dict):
                docs = data.get("documents", [])
                if not isinstance(docs, list):
                    raise ValueError(
                        f"Unexpected 'documents' payload type from RAG retrieve: {type(docs).__name__}"
                    )
            else:
                raise ValueError(
                    f"Unexpected JSON payload type from RAG retrieve: {type(data).__name__}"
                )
            return [RetrievedDocument(**doc) for doc in docs]

    async def generate_draft(
        self, query: str, citations: List[RetrievedDocument]
    ) -> RAGGenerateResponse:
        """Call rag_service:8002/generate."""
        async with self._client(self.llm_timeout) as client:
            req_data = RAGGenerateRequest(
                query=query,
                citations=citations,
            )
            resp = await client.post(
                f"{RAG_SERVICE_URL}/generate",
                json=req_data.model_dump(),
                timeout=self.llm_timeout,
            )
            resp.raise_for_status()
            return RAGGenerateResponse(**resp.json())

    async def lookup_orders_by_phone(self, phone: str) -> List[Dict[str, Any]]:
        """Call telemetry_service:8003/orders/phone/{phone}."""
        async with self._client(self.timeout) as client:
            try:
                digits = "".join(c for c in phone if c.isdigit())
                phone_param = digits if len(digits) >= 9 else phone.strip()
                resp = await client.get(f"{TELEMETRY_SERVICE_URL}/orders/phone/{phone_param}", timeout=self.timeout)
                if resp.status_code == 200:
                    return resp.json().get("orders", [])
                single = await self.lookup_order(phone)
                return [single] if single else []
            except Exception:
                return []

    async def lookup_order(
        self, identifier: str, customer_id: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        """Call telemetry_service:8003/orders/{identifier}."""
        params = {"customer_id": customer_id} if customer_id else None
        async with self._client(self.timeout) as client:
            try:
                resp = await client.get(
                    f"{TELEMETRY_SERVICE_URL}/orders/{identifier}",
                    params=params,
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    return resp.json()
                return None
            except httpx.HTTPError:
                return None

    async def cancel_order(self, order_id: str, reason: str = "Khách hàng yêu cầu hủy đơn") -> Dict[str, Any]:
        """Call telemetry_service:8003/orders/{order_id}/cancel."""
        async with self._client(self.timeout) as client:
            try:
                req_data = OrderCancelRequest(reason=reason)
                resp = await client.post(
                    f"{TELEMETRY_SERVICE_URL}/orders/{order_id}/cancel",
                    json=req_data.model_dump(),
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    return resp.json()
                return {"success": False, "order_id": order_id, "message": resp.text}
            except Exception as e:
                return {"success": False, "order_id": order_id, "message": str(e)}

    async def get_customer_orders(self, customer_id: str) -> List[Dict[str, Any]]:
        """Call telemetry_service:8003/orders/customer/{customer_id}."""
        async with self._client(self.timeout) as client:
            try:
                resp = await client.get(
                    f"{TELEMETRY_SERVICE_URL}/orders/customer/{customer_id}",
                    timeout=self.timeout,
                )
                if resp.status_code == 200:
                    return resp.json().get("orders", [])
                return []
            except httpx.HTTPError:
                return []

    async def log_telemetry(self, log_record: AuditLogCreate) -> None:
        """Fire-and-forget asynchronous audit log call to telemetry_service:8003/audit/log."""
        async with self._client(self.timeout) as client:
            try:
                await client.post(
                    f"{TELEMETRY_SERVICE_URL}/audit/log",
                    json=log_record.model_dump(),
                    timeout=self.timeout,
                )
            except httpx.HTTPError as exc:
                print(f"[Gateway] Failed to record audit log: {exc}")

    record_audit_log = log_telemetry

    async def record_human_action(self, action_payload: HumanActionUpdate) -> bool:
        """Send CS Agent review action to telemetry_service:8003/audit/action."""
        async with self._client(self.timeout) as client:
            try:
                resp = await client.post(
                    f"{TELEMETRY_SERVICE_URL}/audit/action",
                    json=action_payload.model_dump(),
                    timeout=self.timeout,
                )
                return resp.status_code == 200
            except httpx.HTTPError as exc:
                print(f"[Gateway] Failed to record human action: {exc}")
                return False

    async def get_audit_stats(self) -> Dict[str, Any]:
        """Fetch dashboard telemetry KPIs from telemetry_service:8003/audit/stats."""
        async with self._client(self.timeout) as client:
            resp = await client.get(f"{TELEMETRY_SERVICE_URL}/audit/stats", timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()

    async def handover_session(self, session_id: str, is_live_chat: bool, agent_id: str = "agent_01") -> Dict[str, Any]:
        """Forward live chat handover toggle to conversation service."""
        async with self._client(self.timeout) as client:
            resp = await client.post(
                f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/handover",
                params={"session_id": session_id, "enable_live_chat": is_live_chat},
                json={
                    "session_id": session_id,
                    "is_live_chat": is_live_chat,
                    "enable_live_chat": is_live_chat,
                    "agent_id": agent_id,
                },
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json()

    async def get_session_state(self, session_id: str) -> Dict[str, Any]:
        """Fetch conversation session state from conversation service."""
        async with self._client(self.timeout) as client:
            resp = await client.get(
                f"{CONVERSATION_SERVICE_URL}/api/v1/conversation/session/{session_id}",
                timeout=self.timeout,
            )
            resp.raise_for_status()
            return resp.json()

    # =====================================================================
    # Document Service Client Calls (Port 8004)
    # =====================================================================
    async def filter_policy(self, request: RawPolicyFilterRequest) -> Dict[str, Any]:
        """Call document_service:8004/api/v1/documents/filter-preview."""
        t = httpx.Timeout(35.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.post(
                f"{DOCUMENT_SERVICE_URL}/api/v1/documents/filter-preview",
                json=request.model_dump(),
                timeout=t,
            )
            resp.raise_for_status()
            return resp.json()

    async def filter_bulk_policy(self, request: RawPolicyFilterRequest) -> List[Dict[str, Any]]:
        """Call document_service:8004/api/v1/documents/filter-bulk-preview."""
        t = httpx.Timeout(45.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.post(
                f"{DOCUMENT_SERVICE_URL}/api/v1/documents/filter-bulk-preview",
                json=request.model_dump(),
                timeout=t,
            )
            resp.raise_for_status()
            return resp.json()

    async def parse_file(self, filename: str, content: bytes, content_type: Optional[str] = None) -> Dict[str, Any]:
        """Call document_service:8004/api/v1/documents/parse-file."""
        t = httpx.Timeout(30.0, connect=3.0)
        async with self._client(t) as client:
            files = {"file": (filename, content, content_type or "application/octet-stream")}
            resp = await client.post(
                f"{DOCUMENT_SERVICE_URL}/api/v1/documents/parse-file",
                files=files,
                timeout=t,
            )
            resp.raise_for_status()
            return resp.json()

    async def create_policy(self, request: PolicyCreateRequest) -> Dict[str, Any]:
        """Call document_service:8004/api/v1/documents/policies."""
        t = httpx.Timeout(20.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.post(
                f"{DOCUMENT_SERVICE_URL}/api/v1/documents/policies",
                json=request.model_dump(),
                timeout=t,
            )
            resp.raise_for_status()
            return resp.json()

    async def list_policies(self) -> List[Dict[str, Any]]:
        """Call document_service:8004/api/v1/documents/policies."""
        t = httpx.Timeout(15.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.get(f"{DOCUMENT_SERVICE_URL}/api/v1/documents/policies", timeout=t)
            resp.raise_for_status()
            return resp.json()

    async def get_policy(self, doc_id: str) -> Dict[str, Any]:
        """Call document_service:8004/api/v1/documents/policies/{doc_id}."""
        t = httpx.Timeout(15.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.get(f"{DOCUMENT_SERVICE_URL}/api/v1/documents/policies/{doc_id}", timeout=t)
            resp.raise_for_status()
            return resp.json()

    async def update_policy(self, doc_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Call document_service:8004/api/v1/documents/policies/{doc_id}."""
        t = httpx.Timeout(20.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.put(
                f"{DOCUMENT_SERVICE_URL}/api/v1/documents/policies/{doc_id}",
                json=updates,
                timeout=t,
            )
            resp.raise_for_status()
            return resp.json()

    async def delete_policy(self, doc_id: str, performed_by: str = "Admin", reason: Optional[str] = None) -> Dict[str, Any]:
        """Call document_service:8004/api/v1/documents/policies/{doc_id}."""
        t = httpx.Timeout(20.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.delete(
                f"{DOCUMENT_SERVICE_URL}/api/v1/documents/policies/{doc_id}",
                params={"performed_by": performed_by, "reason": reason or ""},
                timeout=t,
            )
            resp.raise_for_status()
            return resp.json()

    async def list_policy_audit_logs(self) -> List[Dict[str, Any]]:
        """Call document_service:8004/api/v1/documents/policies/audit-logs."""
        t = httpx.Timeout(15.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.get(f"{DOCUMENT_SERVICE_URL}/api/v1/documents/policies/audit-logs", timeout=t)
            resp.raise_for_status()
            return resp.json()

    async def rollback_policy(self, request: PolicyRollbackRequest) -> Dict[str, Any]:
        """Call document_service:8004/api/v1/documents/policies/rollback."""
        t = httpx.Timeout(20.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.post(
                f"{DOCUMENT_SERVICE_URL}/api/v1/documents/policies/rollback",
                json=request.model_dump(),
                timeout=t,
            )
            resp.raise_for_status()
            return resp.json()

    async def sync_active_status(self) -> Dict[str, Any]:
        """Call document_service:8004/api/v1/documents/policies/sync-active-status."""
        t = httpx.Timeout(15.0, connect=3.0)
        async with self._client(t) as client:
            resp = await client.post(f"{DOCUMENT_SERVICE_URL}/api/v1/documents/policies/sync-active-status", timeout=t)
            resp.raise_for_status()
            return resp.json()
