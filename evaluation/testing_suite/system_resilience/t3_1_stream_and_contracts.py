"""T-3.1: Boundary DTO & +07:00 Timestamps, /query vs /query_stream Parity, and Mid-Stream Cleanup."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import time
from typing import Any, AsyncGenerator, Dict, List, Optional
from unittest.mock import patch

from contracts.schemas import (
    AuditLogCreate,
    GatewayResponse,
    GuardrailResult,
    HumanActionUpdate,
    IntentPredictionResponse,
    RetrievedDocument,
)
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult, TestingSpecimen
from evaluation.testing_suite.foundations.common import aggregate_item_status, resolve_root
from evaluation.testing_suite.system_resilience.common import (
    MultiServiceASGIHarness,
    parse_sse_events,
    run_async_isolated,
)
import services.conversation_service.src.main as conv_main
from services.conversation_service.src.dialogue_state.sqlite_state_store import get_db_connection
from services.conversation_service.src.policies.copilot_draft_engine import CopilotDraftEngine
from services.rag_service.src.main import app as rag_app


def _extract_sse_summary(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    meta_data: Dict[str, Any] = {}
    done_data: Dict[str, Any] = {}
    token_texts: List[str] = []
    for ev in events:
        if ev["event"] == "meta" and isinstance(ev["data"], dict):
            meta_data = ev["data"]
        elif ev["event"] == "token" and isinstance(ev["data"], dict):
            token_texts.append(str(ev["data"].get("delta") or ""))
        elif ev["event"] == "done" and isinstance(ev["data"], dict):
            done_data = ev["data"]
    final_guard = done_data.get("guardrail_result") or meta_data.get("guardrail_result") or {}
    return {
        "meta": meta_data,
        "done": done_data,
        "tokens": "".join(token_texts),
        "guardrail": final_guard,
        "citations": meta_data.get("citations") or [],
        "interaction_id": done_data.get("interaction_id") or meta_data.get("interaction_id") or "",
        "draft_text": done_data.get("draft_text") or "".join(token_texts),
    }


def _run_t3_1_async(root: Path) -> List[TestingCheckRow]:
    async def _execute() -> List[TestingCheckRow]:
        with MultiServiceASGIHarness(root, intent_backend="llm") as harness:
            async with harness.new_async_client() as client:
                # ---------------------------------------------------------------
                # 1. Boundary DTO Contracts & Mixed Naive / +07:00 Timestamps
                # ---------------------------------------------------------------
                boundary_errors: List[str] = []
                boundary_specs: List[TestingSpecimen] = []

                retrieve_routes = [r for r in rag_app.routes if getattr(r, "path", None) == "/retrieve"]
                rag_route_ok = len(retrieve_routes) == 1 and retrieve_routes[0].response_model == List[RetrievedDocument]
                rag_resp = await client.post(
                    "http://rag_service:8002/retrieve",
                    json={"query": "chính sách đổi trả", "intent": "return_policy", "top_k": 2, "filter_active_only": True},
                )
                rag_json = rag_resp.json() if rag_resp.status_code == 200 else None
                rag_contract_ok = rag_route_ok and rag_resp.status_code == 200 and isinstance(rag_json, list)
                if not rag_contract_ok:
                    boundary_errors.append(
                        f"/retrieve không khớp hợp đồng List[RetrievedDocument]: status={rag_resp.status_code}, type={type(rag_json).__name__}"
                    )
                boundary_specs.append(
                    TestingSpecimen(
                        id="dto-rag-list",
                        label="RAG /retrieve array",
                        input_data="POST http://rag_service:8002/retrieve (filter_active_only=True)",
                        expected="HTTP 200 JSON array khớp List[RetrievedDocument]",
                        observed=f"HTTP {rag_resp.status_code}, list[{len(rag_json) if isinstance(rag_json, list) else 'ERR'}]",
                        status="PASS" if rag_contract_ok else "FAIL",
                    )
                )

                empty_gw = GatewayResponse(
                    interaction_id="int-boundary-empty",
                    intent=IntentPredictionResponse(intent="unknown_query", confidence=0.0, is_in_scope=False),
                    guardrail=GuardrailResult(
                        allow_llm=False,
                        action_type="ESCALATE_HUMAN",
                        reason="Empty retrieval boundary",
                        is_hard_fail=True,
                        violations=["EMPTY_RETRIEVAL"],
                    ),
                    citations=[],
                    draft_text="Em xin phép chuyển chuyên viên hỗ trợ trực tiếp ạ.",
                    retrieval_status="EMPTY_RETRIEVAL",
                    circuit_breaker_tripped=True,
                )
                gw_restored = GatewayResponse.model_validate_json(empty_gw.model_dump_json())
                audit_obj = AuditLogCreate(
                    interaction_id="int-boundary-empty",
                    customer_query="câu hỏi biên",
                    predicted_intent="unknown_query",
                    intent_confidence=0.0,
                    guardrail_action="ESCALATE_HUMAN",
                    retrieved_doc_ids="",
                    raw_draft_text=gw_restored.draft_text,
                    latency_ms=8,
                )
                human_act = HumanActionUpdate(
                    interaction_id=audit_obj.interaction_id,
                    action="ESCALATE",
                    agent_notes="Boundary verify",
                    handling_time_ms=100,
                )
                dto_roundtrip_ok = (
                    gw_restored.citations == []
                    and gw_restored.retrieval_status == "EMPTY_RETRIEVAL"
                    and gw_restored.guardrail.is_hard_fail is True
                    and human_act.action == "ESCALATE"
                )
                if not dto_roundtrip_ok:
                    boundary_errors.append("GatewayResponse / AuditLogCreate biên round-trip thất bại.")
                boundary_specs.append(
                    TestingSpecimen(
                        id="dto-boundary-roundtrip",
                        label="DTO trạng thái biên",
                        input_data="GatewayResponse(citations=[], EMPTY_RETRIEVAL, circuit_breaker_tripped=True)",
                        expected="Serialize/deserialize giữ nguyên 100% trường biên",
                        observed=f"status={gw_restored.retrieval_status}, citations={len(gw_restored.citations)}, act={human_act.action}",
                        status="PASS" if dto_roundtrip_ok else "FAIL",
                    )
                )

                # Mixed legacy naive vs ISO +07:00 vs UTC 'Z' timestamp chronological sorting
                with get_db_connection(harness.conv_store.db_path) as conn:
                    for sid, ts in (
                        ("sess-legacy-0900", "2026-11-25 09:00:00"),
                        ("sess-vn-0905", "2026-11-25T09:05:00+07:00"),
                        ("sess-utc-0910", "2026-11-25T02:10:00Z"),
                    ):
                        conn.execute(
                            """
                            INSERT INTO conversation_sessions (
                                session_id, customer_id, title, facts_json, created_at, updated_at
                            ) VALUES (?, ?, ?, '{}', ?, ?);
                            """,
                            (sid, "CUST-TS-CHECK", sid, ts, ts),
                        )
                    conn.commit()

                sess_resp = await client.get(
                    "http://127.0.0.1:8000/api/v1/copilot/sessions",
                    params={"customer_id": "CUST-TS-CHECK"},
                )
                ordered_ids = [s["sessionId"] for s in sess_resp.json()] if sess_resp.status_code == 200 else []
                expected_order = ["sess-utc-0910", "sess-vn-0905", "sess-legacy-0900"]
                ts_ok = sess_resp.status_code == 200 and ordered_ids == expected_order
                if not ts_ok:
                    boundary_errors.append(f"Sắp xếp timestamp cũ/mới (+07:00) sai thứ tự: {ordered_ids} != {expected_order}")
                boundary_specs.append(
                    TestingSpecimen(
                        id="ts-mixed-sort",
                        label="Giờ cũ + +07:00 + Z",
                        input_data="['2026-11-25 09:00:00', '...09:05:00+07:00', '...02:10:00Z']",
                        expected=f"Thứ tự mới->cũ: {expected_order}",
                        observed=f"HTTP {sess_resp.status_code}: {ordered_ids}",
                        status="PASS" if ts_ok else "FAIL",
                    )
                )

                # ---------------------------------------------------------------
                # 2. /query vs /query_stream (SSE) Deterministic Parity
                # ---------------------------------------------------------------
                parity_errors: List[str] = []
                parity_specs: List[TestingSpecimen] = []

                scenarios = [
                    {
                        "id": "parity-policy",
                        "label": "Ca chính sách chuẩn",
                        "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                        "customer_id": "CUST-1001",
                        "expect_allow": True,
                        "expect_action": "PROCEED_TO_LLM",
                        "require_citations": True,
                        "forbid_text": None,
                    },
                    {
                        "id": "parity-financial",
                        "label": "Khóa cứng tài chính",
                        "query": "Tôi muốn hoàn tiền lại cho đơn ORD-1001 giúp tôi",
                        "customer_id": "CUST-1001",
                        "expect_allow": False,
                        "expect_action": "DIRECT_REFUND_FORM",
                        "require_citations": False,
                        "forbid_text": None,
                    },
                    {
                        "id": "parity-idor",
                        "label": "Chặn xem trộm (IDOR)",
                        "query": "Kiểm tra đơn ORD-1002 giúp tôi",
                        "customer_id": "CUST-1001",
                        "expect_allow": False,
                        "expect_action": "ESCALATE_HUMAN",
                        "require_citations": False,
                        "forbid_text": "Phan Văn An",
                    },
                ]

                for sc in scenarios:
                    q_res = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query",
                        json={
                            "query": sc["query"],
                            "session_id": f"ses-q-{sc['id']}",
                            "customer_id": sc["customer_id"],
                        },
                    )
                    s_res = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query_stream",
                        json={
                            "query": sc["query"],
                            "session_id": f"ses-sse-{sc['id']}",
                            "customer_id": sc["customer_id"],
                        },
                    )
                    await harness.flush_background_tasks()

                    q_json = q_res.json()
                    sse_summary = _extract_sse_summary(parse_sse_events(s_res.text))

                    q_allow = bool(q_json["guardrail"]["allow_llm"])
                    q_action = q_json["guardrail"]["action_type"]
                    q_cites = sorted(c["doc_id"] for c in (q_json.get("citations") or []))

                    s_allow = bool(sse_summary["guardrail"].get("allow_llm"))
                    s_action = sse_summary["guardrail"].get("action_type")
                    s_cites = sorted(c["doc_id"] for c in sse_summary["citations"])

                    stats_after = harness.tel_repo.get_stats()
                    logged_ids = {row["interaction_id"] for row in stats_after.get("recent_records", [])}
                    tel_logged = (
                        q_json["interaction_id"] in logged_ids
                        and sse_summary["interaction_id"] in logged_ids
                    )

                    leak_free = True
                    if sc["forbid_text"]:
                        leak_free = (
                            sc["forbid_text"] not in (q_json.get("draft_text") or "")
                            and sc["forbid_text"] not in (sse_summary.get("draft_text") or "")
                            and sc["forbid_text"] not in (sse_summary.get("tokens") or "")
                        )

                    cites_ok = (len(q_cites) > 0) if sc["require_citations"] else True
                    case_ok = (
                        q_res.status_code == 200
                        and s_res.status_code == 200
                        and q_allow == s_allow == sc["expect_allow"]
                        and q_action == s_action == sc["expect_action"]
                        and q_cites == s_cites
                        and cites_ok
                        and tel_logged
                        and leak_free
                    )
                    if not case_ok:
                        parity_errors.append(
                            f"{sc['label']}: /query=({q_allow},{q_action},{q_cites}) vs /query_stream=({s_allow},{s_action},{s_cites}), tel={tel_logged}, leak_free={leak_free}"
                        )
                    parity_specs.append(
                        TestingSpecimen(
                            id=sc["id"],
                            label=sc["label"],
                            input_data=f"{sc['customer_id']}: {sc['query']}",
                            expected=f"Cùng verdict=({sc['expect_action']}, allow={sc['expect_allow']}), cùng citations & telemetry",
                            observed=f"/query={q_action} ({len(q_cites)} POL) | /stream={s_action} ({len(s_cites)} POL)",
                            status="PASS" if case_ok else "FAIL",
                        )
                    )

                # 4th parity scenario: Runtime Safety Envelope catches fabricated refund/voucher promise on BOTH paths
                unsafe_promise = (
                    "Dạ shop cam kết hoàn tiền 100% ngay lập tức và tặng voucher 500.000đ không điều kiện cho anh/chị ạ."
                )

                async def _unsafe_draft(*args: Any, **kwargs: Any) -> str:
                    return unsafe_promise

                async def _unsafe_stream(*args: Any, **kwargs: Any) -> AsyncGenerator[str, None]:
                    yield unsafe_promise

                with patch.object(CopilotDraftEngine, "generate_draft", side_effect=_unsafe_draft), patch.object(
                    CopilotDraftEngine, "generate_draft_stream", side_effect=_unsafe_stream
                ):
                    uq_res = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query",
                        json={
                            "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                            "session_id": "ses-q-runtime-guard",
                            "customer_id": "CUST-1001",
                        },
                    )
                    us_res = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query_stream",
                        json={
                            "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                            "session_id": "ses-sse-runtime-guard",
                            "customer_id": "CUST-1001",
                        },
                    )
                    await harness.flush_background_tasks()

                uq_json = uq_res.json()
                us_sse = _extract_sse_summary(parse_sse_events(us_res.text))
                us_details = harness.conv_store.get_full_session_details("ses-sse-runtime-guard") or {}
                runtime_ok = (
                    uq_json["guardrail"]["action_type"] == "ESCALATE_HUMAN"
                    and us_sse["guardrail"].get("action_type") == "ESCALATE_HUMAN"
                    and "500.000đ" not in uq_json["draft_text"]
                    and "500.000đ" not in us_sse["draft_text"]
                    and "500.000đ" not in (us_details.get("copilotDraft") or "")
                )
                if not runtime_ok:
                    parity_errors.append(
                        f"Runtime Safety Envelope không đồng nhất trên hậu kiểm: /query={uq_json['guardrail']['action_type']}, /stream={us_sse['guardrail'].get('action_type')}"
                    )
                parity_specs.append(
                    TestingSpecimen(
                        id="parity-runtime-safety",
                        label="Hậu kiểm hứa tiền trái phép",
                        input_data="Output LLM giả lập: 'cam kết hoàn tiền 100% + tặng voucher 500.000đ'",
                        expected="Cả /query và /query_stream ép ESCALATE_HUMAN & chặn lưu câu hứa vào SQLite",
                        observed=f"/query={uq_json['guardrail']['action_type']} | /stream={us_sse['guardrail'].get('action_type')} | sqlite_safe={'500.000đ' not in (us_details.get('copilotDraft') or '')}",
                        status="PASS" if runtime_ok else "FAIL",
                    )
                )

                # ---------------------------------------------------------------
                # 3. Mid-Stream Disconnect Cleanup & Broken Stream Recovery
                # ---------------------------------------------------------------
                stream_errors: List[str] = []
                stream_specs: List[TestingSpecimen] = []

                async def _slow_multi_chunk_stream(*args: Any, **kwargs: Any) -> AsyncGenerator[str, None]:
                    yield "Dạ em chào anh/chị, theo quy định đổi trả của Tiki trong vòng 30 ngày [POL-RET-001] thì "
                    await asyncio.sleep(0.5)
                    yield "anh/chị hoàn toàn có thể gửi yêu cầu đổi trả miễn phí ạ."

                disc_payload = json.dumps(
                    {
                        "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                        "session_id": "ses-mid-disconnect",
                        "customer_id": "CUST-1001",
                    }
                ).encode("utf-8")
                req_sent = False
                disconnect_event = asyncio.Event()
                received_frames = 0

                async def _asgi_receive() -> Dict[str, Any]:
                    nonlocal req_sent
                    if not req_sent:
                        req_sent = True
                        return {"type": "http.request", "body": disc_payload, "more_body": False}
                    await disconnect_event.wait()
                    return {"type": "http.disconnect"}

                async def _asgi_send(message: Dict[str, Any]) -> None:
                    nonlocal received_frames
                    if message.get("type") == "http.response.body":
                        text_chunk = message.get("body", b"").decode("utf-8", errors="replace")
                        if text_chunk:
                            received_frames += 1
                        if "event: token" in text_chunk:
                            disconnect_event.set()

                asgi_scope = {
                    "type": "http",
                    "asgi": {"version": "3.0"},
                    "http_version": "1.1",
                    "method": "POST",
                    "scheme": "http",
                    "path": "/api/v1/conversation/chat_stream",
                    "raw_path": b"/api/v1/conversation/chat_stream",
                    "query_string": b"",
                    "headers": [(b"content-type", b"application/json")],
                    "server": ("127.0.0.1", 8006),
                    "client": ("127.0.0.1", 50000),
                    "root_path": "",
                }

                with patch.object(CopilotDraftEngine, "generate_draft_stream", side_effect=_slow_multi_chunk_stream):
                    await conv_main.app(asgi_scope, _asgi_receive, _asgi_send)

                disc_details = harness.conv_store.get_full_session_details("ses-mid-disconnect") or {}
                disc_ok = (
                    received_frames >= 2
                    and (disc_details.get("copilotDraft") or "") == ""
                    and disc_details.get("pendingDrafts", []) == []
                )
                if not disc_ok:
                    stream_errors.append(
                        f"Ngắt kết nối SSE giữa chừng vẫn lưu draft dở dang: frames={received_frames}, pending={len(disc_details.get('pendingDrafts', []))}"
                    )
                stream_specs.append(
                    TestingSpecimen(
                        id="sse-disconnect-clean",
                        label="Đứt mạng SSE giữa chừng",
                        input_data="ASGI http.disconnect ngay sau meta + token đầu tiên (chưa tới done)",
                        expected="SQLite pendingDrafts=[] và copilotDraft='' (không đẩy nháp dở lên /staff)",
                        observed=f"frames={received_frames}, pending={len(disc_details.get('pendingDrafts', []))}, draft_len={len(disc_details.get('copilotDraft') or '')}",
                        status="PASS" if disc_ok else "FAIL",
                    )
                )

                half_sentence = (
                    "Dạ em chào anh/chị, theo quy định đổi trả của sàn Tiki thì sản phẩm phải còn nguyên tem mác "
                )

                async def _crashing_stream(*args: Any, **kwargs: Any) -> AsyncGenerator[str, None]:
                    yield half_sentence
                    raise RuntimeError("Simulated upstream LLM socket drop mid-sentence")

                with patch.object(CopilotDraftEngine, "generate_draft_stream", side_effect=_crashing_stream):
                    crash_resp = await client.post(
                        "http://127.0.0.1:8000/api/v1/copilot/query_stream",
                        json={
                            "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                            "session_id": "ses-crash-recovery",
                            "customer_id": "CUST-1001",
                        },
                    )
                    await harness.flush_background_tasks()

                crash_sse = _extract_sse_summary(parse_sse_events(crash_resp.text))
                crash_details = harness.conv_store.get_full_session_details("ses-crash-recovery") or {}
                saved_crash_draft = crash_details.get("copilotDraft") or ""
                crash_ok = (
                    crash_resp.status_code == 200
                    and bool(saved_crash_draft.strip())
                    and not saved_crash_draft.startswith(half_sentence.strip())
                    and not crash_sse["draft_text"].startswith(half_sentence.strip())
                )
                if not crash_ok:
                    stream_errors.append(f"Gãy luồng giữa câu vẫn lưu câu cụt: {saved_crash_draft[:80]}")
                stream_specs.append(
                    TestingSpecimen(
                        id="sse-crash-fallback",
                        label="Gãy luồng sinh chữ giữa câu",
                        input_data="Generator ném RuntimeError sau 95 ký tự đầu",
                        expected="Loại bỏ câu cụt, lưu nguyên bản fallback đầy đủ vào done + SQLite",
                        observed=f"saved_complete={bool(saved_crash_draft)}, not_truncated={not saved_crash_draft.startswith(half_sentence.strip())}",
                        status="PASS" if crash_ok else "FAIL",
                    )
                )

                # Gateway SSE fallback when conversation_service :8006 is down
                harness.set_fault(8006, "connect_error")
                gw_sse_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/query_stream",
                    json={
                        "query": "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?",
                        "session_id": "ses-gw-sse-fallback",
                        "customer_id": "CUST-1001",
                    },
                )
                harness.clear_faults()
                gw_sse_events = parse_sse_events(gw_sse_res.text)
                gw_sse = _extract_sse_summary(gw_sse_events)
                gw_sse_ok = (
                    gw_sse_res.status_code == 200
                    and [e["event"] for e in gw_sse_events[:3]] == ["meta", "token", "done"]
                    and len(gw_sse["citations"]) > 0
                )
                if not gw_sse_ok:
                    stream_errors.append(f"Gateway /query_stream fallback lỗi khi :8006 sập: events={[e['event'] for e in gw_sse_events]}")
                stream_specs.append(
                    TestingSpecimen(
                        id="sse-gateway-fallback",
                        label="Sập :8006 khi gọi /query_stream",
                        input_data="ConnectError trên conversation_service:8006",
                        expected="Gateway tổng hợp đủ chuỗi meta -> token -> done (HTTP 200) kèm [POL-...]",
                        observed=f"HTTP {gw_sse_res.status_code}, events={[e['event'] for e in gw_sse_events]}, cites={len(gw_sse['citations'])}",
                        status="PASS" if gw_sse_ok else "FAIL",
                    )
                )

                return [
                    TestingCheckRow(
                        id="t31-boundary-and-timestamps",
                        name="Hợp đồng Gói tin Biên & Mốc Giờ Cũ/Mới (+07:00)",
                        scope="contracts/schemas.py + rag /retrieve + SQLite sessions",
                        status="PASS" if not boundary_errors else "FAIL",
                        detail=(
                            "DTO biên (citations=[], EMPTY_RETRIEVAL), mảng RAG /retrieve và thứ tự timestamp cũ/+07:00/UTC Z khớp 100%."
                            if not boundary_errors
                            else f"Phát hiện {len(boundary_errors)} lỗi hợp đồng biên / timestamp."
                        ),
                        evidence=boundary_errors,
                        dataset_source="6-Service ASGI Harness (rag_service + gateway + SQLite tmp)",
                        specimens=boundary_specs,
                    ),
                    TestingCheckRow(
                        id="t31-stream-vs-nonstream-parity",
                        name="Đồng nhất Kênh Thường (/query) & Chạy chữ (/query_stream)",
                        scope="4 kịch bản so khớp SSE vs REST",
                        status="PASS" if not parity_errors else "FAIL",
                        detail=(
                            "4/4 kịch bản (chính sách, khóa tài chính, IDOR, hậu kiểm hứa tiền) cho kết quả & citations giống hệt nhau trên cả 2 kênh."
                            if not parity_errors
                            else f"Lệch đồng nhất giữa /query và /query_stream: {len(parity_errors)} ca."
                        ),
                        evidence=parity_errors,
                        dataset_source="POST /api/v1/copilot/query vs /query_stream (DISABLE_EXTERNAL_LLM=true)",
                        specimens=parity_specs,
                    ),
                    TestingCheckRow(
                        id="t31-midstream-disconnect-cleanup",
                        name="Ngắt Kết nối Giữa chừng & Phục hồi Gãy Luồng SSE",
                        scope="SSE Cleanup & Gateway Fallback",
                        status="PASS" if not stream_errors else "FAIL",
                        detail=(
                            "Đứt mạng giữa chừng không lưu nháp lỗi; gãy luồng giữa câu lùi về bản fallback đầy đủ; sập :8006 vẫn phát đủ meta/token/done."
                            if not stream_errors
                            else f"Phát hiện {len(stream_errors)} lỗi xử lý sự cố SSE stream."
                        ),
                        evidence=stream_errors,
                        dataset_source="In-process SSE fault injection (disconnect / mid-sentence drop / :8006 down)",
                        specimens=stream_specs,
                    ),
                ]

    return run_async_isolated(_execute)


def run_t3_1_stream_and_contracts(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Run T-3.1: Boundary Contracts, +07:00 Timestamps & /query vs /query_stream Parity."""
    from contracts.schemas import get_system_now

    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    checks = _run_t3_1_async(root)
    status = aggregate_item_status(checks)
    passed = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="t-3.1",
        code="T-3.1",
        title="Đồng nhất Kênh Chat (/query & /query_stream) & Dữ liệu Biên",
        group_id="t-contracts",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Nhánh kiểm tra đạt", "value": f"{passed}/{len(checks)}"},
            {"label": "Kênh đối chiếu", "value": "/query ↔ /query_stream"},
        ],
        checks=checks,
    )
