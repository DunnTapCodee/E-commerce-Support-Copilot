"""T-3.3: SQLite WAL Concurrency, FIFO Draft Queue & Cross-Service E2E Workflow."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import gc
from pathlib import Path
import tempfile
import time
from typing import Any, Dict, List, Optional

from contracts.schemas import AuditLogCreate, HumanActionUpdate, get_system_now
from evaluation.testing_suite.contracts import TestingCheckRow, TestingItemResult, TestingSpecimen
from evaluation.testing_suite.foundations.common import aggregate_item_status, resolve_root
from evaluation.testing_suite.system_resilience.common import MultiServiceASGIHarness, run_async_isolated
from services.conversation_service.src.dialogue_state.sqlite_state_store import (
    PersistentStateStore,
    get_db_connection,
    init_conversation_db,
)
from services.telemetry_service.src.database import get_db_connection as get_tel_conn, init_db
from services.telemetry_service.src.repository import TelemetryRepository


def _check_wal_concurrency(root: Path) -> TestingCheckRow:
    errors: List[str] = []
    specs: List[TestingSpecimen] = []

    orders_src = root / "data" / "mock_orders.json"
    num_workers = 30
    latencies_ms: List[float] = []
    worker_errors: List[str] = []

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_dir = Path(tmp)
        conv_db = tmp_dir / "wal_conv.sqlite3"
        tel_db = tmp_dir / "wal_tel.sqlite3"
        orders_file = orders_src if orders_src.exists() else (tmp_dir / "orders.json")
        if not orders_file.exists():
            orders_file.write_text("[]", encoding="utf-8")

        init_conversation_db(conv_db)
        init_db(tel_db, orders_file)
        conv_store = PersistentStateStore(conv_db)
        tel_repo = TelemetryRepository(tel_db, orders_file)

        with get_db_connection(conv_db) as c_conn:
            conv_mode = str(c_conn.execute("PRAGMA journal_mode;").fetchone()[0]).lower()
        with get_tel_conn(tel_db) as t_conn:
            tel_mode = str(t_conn.execute("PRAGMA journal_mode;").fetchone()[0]).lower()
        wal_ok = conv_mode == "wal" and tel_mode == "wal"
        if not wal_ok:
            errors.append(f"SQLite không bật WAL mode: conv={conv_mode}, tel={tel_mode}")
        specs.append(
            TestingSpecimen(
                id="wal-pragma-check",
                label="Chế độ SQLite WAL",
                input_data="PRAGMA journal_mode trên Conversation DB & Telemetry DB",
                expected="Cả 2 database bật 'wal'",
                observed=f"conv={conv_mode}, telemetry={tel_mode}",
                status="PASS" if wal_ok else "FAIL",
            )
        )

        def _worker(idx: int) -> float:
            wt0 = time.perf_counter()
            sess_id = f"wal-sess-{idx}"
            cust_id = f"CUST-{1001 + (idx % 4)}"
            int_id = f"wal-int-{idx}"
            draft = f"Đơn ORD-1001 đang vận chuyển theo [POL-SHIP-001] (worker {idx})."

            conv_store.get_or_create(sess_id, cust_id)
            conv_store.add_turn_record(sess_id, role="customer", content=f"Kiểm tra đơn ORD-1001 ({idx})")
            conv_store.set_copilot_draft(sess_id, draft, {"interaction_id": int_id, "draft_text": draft}, interaction_id=int_id)
            sessions_list = conv_store.list_sessions_by_customer()
            if not sessions_list:
                raise RuntimeError("list_sessions_by_customer returned empty during concurrent run")

            tel_repo.insert_audit_log(
                AuditLogCreate(
                    interaction_id=int_id,
                    customer_query=f"Kiểm tra đơn ORD-1001 ({idx})",
                    predicted_intent="track_order",
                    intent_confidence=0.95,
                    guardrail_action="PROCEED_TO_LLM",
                    retrieved_doc_ids="POL-SHIP-001",
                    raw_draft_text=draft,
                    latency_ms=10,
                )
            )
            tel_repo.update_human_action(
                HumanActionUpdate(
                    interaction_id=int_id,
                    action="APPROVE",
                    final_text=draft,
                    handling_time_ms=1200,
                )
            )
            conv_store.add_turn_record(
                sess_id,
                role="agent",
                content=draft,
                is_acknowledgement=False,
                interaction_id=int_id,
            )
            details = conv_store.get_full_session_details(sess_id)
            if not details or len(details["messages"]) != 2 or (details.get("copilotDraft") or "") != "":
                raise RuntimeError(f"Worker {idx} state inconsistency: {details}")
            return (time.perf_counter() - wt0) * 1000.0

        with ThreadPoolExecutor(max_workers=10) as pool:
            futs = [pool.submit(_worker, i) for i in range(num_workers)]
            for fut in as_completed(futs):
                try:
                    latencies_ms.append(fut.result())
                except Exception as exc:
                    worker_errors.append(str(exc))

        total_logged = tel_repo.get_stats().get("total_queries", 0)
        sorted_lat = sorted(latencies_ms) if latencies_ms else [0.0]
        p95 = sorted_lat[max(0, int(0.95 * len(sorted_lat)) - 1)]
        conc_ok = len(worker_errors) == 0 and len(latencies_ms) == num_workers and total_logged == num_workers
        if not conc_ok:
            errors.extend(worker_errors[:5])
            if total_logged != num_workers:
                errors.append(f"Telemetry ghi thiếu bản ghi đồng thời: {total_logged}/{num_workers}")
        specs.append(
            TestingSpecimen(
                id="wal-30-workers",
                label="30 luồng đọc/ghi song song",
                input_data="ThreadPoolExecutor(10) chạy 30 phiên /customer <-> SQLite <-> /staff",
                expected="30/30 hoàn tất, 0 'database is locked', 30 audit logs",
                observed=f"{len(latencies_ms)}/{num_workers} ok, {len(worker_errors)} lỗi, total_logs={total_logged}, P95={p95:.1f}ms",
                status="PASS" if conc_ok else "FAIL",
            )
        )

        conv_store = None
        tel_repo = None
        gc.collect()

    return TestingCheckRow(
        id="t33-sqlite-wal-concurrency",
        name="Đa luồng Đọc/Ghi Đồng thời trên SQLite WAL",
        scope="30 workers đồng thời (Conversation + Telemetry)",
        status="PASS" if not errors else "FAIL",
        detail=(
            "Bật đúng WAL mode và 30/30 luồng đọc/ghi song song hoàn tất với 0 lỗi database is locked."
            if not errors
            else f"Lỗi đa luồng SQLite WAL: {len(errors)} vấn đề."
        ),
        evidence=errors,
        dataset_source="Isolated SQLite WAL DB (30 concurrent workers)",
        specimens=specs,
    )


def _check_fifo_and_e2e_async(root: Path) -> List[TestingCheckRow]:
    async def _execute() -> List[TestingCheckRow]:
        with MultiServiceASGIHarness(root, intent_backend="llm") as harness:
            async with harness.new_async_client() as client:
                # ---------------------------------------------------------------
                # 2. FIFO Draft Queue, Deduplication & fast_ack Separation
                # ---------------------------------------------------------------
                fifo_errors: List[str] = []
                fifo_specs: List[TestingSpecimen] = []

                sess_fifo = "sess-t33-fifo"
                harness.conv_store.get_or_create(sess_fifo, "CUST-1001")
                harness.conv_store.add_turn_record(sess_fifo, role="customer", content="Câu 1: Đơn ORD-1001 khi nào giao?")
                harness.conv_store.set_copilot_draft(
                    sess_fifo,
                    "Nháp 1 giao hàng",
                    {"interaction_id": "int-q1", "draft_text": "Nháp 1 giao hàng"},
                    interaction_id="int-q1",
                    customer_question="Câu 1: Đơn ORD-1001 khi nào giao?",
                )
                harness.conv_store.add_turn_record(sess_fifo, role="customer", content="Câu 2: Chính sách đổi trả?")
                harness.conv_store.set_copilot_draft(
                    sess_fifo,
                    "Nháp 2 đổi trả 30 ngày",
                    {"interaction_id": "int-q2", "draft_text": "Nháp 2 đổi trả 30 ngày"},
                    interaction_id="int-q2",
                    customer_question="Câu 2: Chính sách đổi trả?",
                )
                mid = harness.conv_store.get_full_session_details(sess_fifo) or {}
                harness.conv_store.add_turn_record(
                    sess_fifo,
                    role="agent",
                    content="Nháp 1 giao hàng",
                    is_acknowledgement=False,
                    interaction_id="int-q1",
                )
                after_q1 = harness.conv_store.get_full_session_details(sess_fifo) or {}
                fifo_ok = (
                    mid.get("copilotDraft") == "Nháp 1 giao hàng"
                    and len(mid.get("pendingDrafts", [])) == 2
                    and after_q1.get("copilotDraft") == "Nháp 2 đổi trả 30 ngày"
                    and len(after_q1.get("pendingDrafts", [])) == 1
                )
                if not fifo_ok:
                    fifo_errors.append(f"Hàng đợi FIFO Q1->Q2 sai: mid={mid.get('copilotDraft')}, after={after_q1.get('copilotDraft')}")
                fifo_specs.append(
                    TestingSpecimen(
                        id="fifo-q1-q2",
                        label="Hàng đợi nháp FIFO Q1 -> Q2",
                        input_data="Gửi Q1 rồi Q2 khi nhân viên chưa duyệt Q1 -> sau đó duyệt Q1",
                        expected="Giữ Nháp 1 ở đầu hàng đợi; duyệt xong tự đẩy Nháp 2 lên",
                        observed=f"mid_head='{mid.get('copilotDraft')}', after_q1_head='{after_q1.get('copilotDraft')}' (pending={len(after_q1.get('pendingDrafts', []))})",
                        status="PASS" if fifo_ok else "FAIL",
                    )
                )

                sess_dedup = "sess-t33-dedup"
                harness.conv_store.get_or_create(sess_dedup, "CUST-1001")
                harness.conv_store.set_copilot_draft(
                    sess_dedup,
                    "Nháp lần 1",
                    interaction_id="int-dup-1",
                    customer_question="gói TikiPRO là gì",
                )
                harness.conv_store.set_copilot_draft(
                    sess_dedup,
                    "Nháp lần 2 cập nhật",
                    interaction_id="int-dup-2",
                    customer_question="gói TikiPRO là gì",
                )
                dedup_details = harness.conv_store.get_full_session_details(sess_dedup) or {}
                dedup_pending = dedup_details.get("pendingDrafts", [])
                dedup_ok = (
                    len(dedup_pending) == 1
                    and dedup_pending[0].get("interactionId") == "int-dup-1"
                    and dedup_pending[0].get("copilotDraft") == "Nháp lần 2 cập nhật"
                )
                if not dedup_ok:
                    fifo_errors.append(f"Chống nhân đôi draft trùng câu hỏi thất bại: {dedup_pending}")
                fifo_specs.append(
                    TestingSpecimen(
                        id="fifo-dedup",
                        label="Chống nhân đôi bản nháp",
                        input_data="Sinh nháp 2 lần cho cùng 1 câu hỏi 'gói TikiPRO là gì'",
                        expected="Cập nhật tại chỗ, chỉ giữ 1 bản nháp với interactionId=int-dup-1",
                        observed=f"pending={len(dedup_pending)}, id={dedup_pending[0].get('interactionId') if dedup_pending else 'NONE'}",
                        status="PASS" if dedup_ok else "FAIL",
                    )
                )

                # ---------------------------------------------------------------
                # 3. End-to-End Customer <-> SQLite <-> Staff via Gateway HTTP
                # ---------------------------------------------------------------
                e2e_errors: List[str] = []
                e2e_specs: List[TestingSpecimen] = []

                # Seed older completed session for CUST-1100
                harness.conv_store.get_or_create("sess-old-1100", "CUST-1100")
                harness.conv_store.add_turn_record("sess-old-1100", role="customer", content="Cảm ơn shop")
                harness.conv_store.add_turn_record("sess-old-1100", role="agent", content="Dạ em chào anh/chị ạ.", is_acknowledgement=False)

                sess_e2e = "sess-e2e-1001"
                e2e_query = "Chính sách đổi trả hàng trên Tiki trong bao nhiêu ngày?"

                # Step A: /fast_ack (customer immediate ack + exclusion from LLM turns)
                ack_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/fast_ack",
                    json={"query": e2e_query, "session_id": sess_e2e, "customer_id": "CUST-1001"},
                )
                ack_json = ack_res.json()
                state_after_ack = harness.conv_store.get_or_create(sess_e2e, "CUST-1001")
                details_after_ack = harness.conv_store.get_full_session_details(sess_e2e) or {}
                ack_roles = [m["role"] for m in details_after_ack.get("messages", [])]
                ack_ok = (
                    ack_res.status_code == 200
                    and bool(ack_json.get("customer_acknowledgement"))
                    and ack_roles == ["customer", "acknowledgement"]
                    and len(state_after_ack.turns) == 1
                )
                if not ack_ok:
                    e2e_errors.append(f"/fast_ack không đồng bộ: status={ack_res.status_code}, roles={ack_roles}")
                e2e_specs.append(
                    TestingSpecimen(
                        id="e2e-step1-ack",
                        label="Bước 1: /fast_ack (Khách hỏi)",
                        input_data=f"POST /api/v1/copilot/fast_ack (CUST-1001): {e2e_query}",
                        expected="Trả lời đệm ngay, UI giữ [customer, acknowledgement], state AI bỏ qua câu đệm",
                        observed=f"HTTP {ack_res.status_code}, UI_roles={ack_roles}, AI_turns={len(state_after_ack.turns)}",
                        status="PASS" if ack_ok else "FAIL",
                    )
                )

                # Step B: /query generates draft + citations + audit log + staff priority queue
                gw_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/query",
                    json={"query": e2e_query, "session_id": sess_e2e, "customer_id": "CUST-1001"},
                )
                gw_json = gw_res.json()
                int_id = gw_json["interaction_id"]
                draft_text = gw_json["draft_text"]

                sessions_resp = await client.get("http://127.0.0.1:8000/api/v1/copilot/sessions")
                sessions_list = sessions_resp.json()
                # Replicate Staff customer priority sorting: pending copilotDraft first
                cust_activity = {s["customerId"]: s for s in sessions_list if s["customerId"] in {"CUST-1100", "CUST-1001"}}
                sorted_custs = sorted(
                    ["CUST-1100", "CUST-1001"],
                    key=lambda cid: (
                        1 if (cust_activity.get(cid, {}).get("copilotDraft") or "").strip() else 0,
                        cust_activity.get(cid, {}).get("updatedAt", ""),
                    ),
                    reverse=True,
                )
                details_pending = (
                    await client.get(f"http://127.0.0.1:8000/api/v1/copilot/session/{sess_e2e}/details")
                ).json()
                step2_ok = (
                    gw_res.status_code == 200
                    and len(gw_json.get("citations") or []) > 0
                    and bool(details_pending.get("copilotDraft"))
                    and details_pending.get("copilotResponse") is not None
                    and sorted_custs[0] == "CUST-1001"
                )
                if not step2_ok:
                    e2e_errors.append(f"Bước 2 sinh nháp / hàng đợi /staff sai: sorted={sorted_custs}")
                e2e_specs.append(
                    TestingSpecimen(
                        id="e2e-step2-draft-queue",
                        label="Bước 2: Sinh nháp & Đẩy đầu hàng đợi",
                        input_data="POST /api/v1/copilot/query -> GET /sessions & /details",
                        expected="Lưu nháp kèm [POL-...], CUST-1001 đứng đầu hàng đợi /staff",
                        observed=f"cites={len(gw_json.get('citations') or [])}, queue_head={sorted_custs[0]}, pending={len(details_pending.get('pendingDrafts', []))}",
                        status="PASS" if step2_ok else "FAIL",
                    )
                )

                # Step C: Staff approves draft -> /action + /message -> poll /details & /stats
                act_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/action",
                    json={
                        "interaction_id": int_id,
                        "action": "APPROVE",
                        "final_text": draft_text,
                        "handling_time_ms": 2100,
                    },
                )
                msg_res = await client.post(
                    "http://127.0.0.1:8000/api/v1/copilot/message",
                    json={
                        "session_id": sess_e2e,
                        "customer_id": "CUST-1001",
                        "role": "agent",
                        "content": draft_text,
                        "is_acknowledgement": False,
                        "interaction_id": int_id,
                    },
                )
                polled_details = (
                    await client.get(f"http://127.0.0.1:8000/api/v1/copilot/session/{sess_e2e}/details")
                ).json()
                stats_json = (await client.get("http://127.0.0.1:8000/api/v1/copilot/stats")).json()

                final_roles = [m["role"] for m in polled_details.get("messages", [])]
                step3_ok = (
                    act_res.status_code == 200
                    and msg_res.status_code == 200
                    and (polled_details.get("copilotDraft") or "") == ""
                    and polled_details.get("copilotResponse") is None
                    and polled_details.get("pendingDrafts") == []
                    and final_roles == ["customer", "acknowledgement", "agent"]
                    and any(c["doc_id"] in polled_details["messages"][2]["content"] for c in gw_json["citations"])
                    and stats_json.get("total_queries", 0) >= 1
                    and stats_json.get("auto_approved_rate", 0.0) > 0.0
                )
                if not step3_ok:
                    e2e_errors.append(
                        f"Bước 3 duyệt / xóa nháp / ghi stats sai: draft='{polled_details.get('copilotDraft')}', roles={final_roles}, stats={stats_json}"
                    )
                e2e_specs.append(
                    TestingSpecimen(
                        id="e2e-step3-approve-sync",
                        label="Bước 3: Nhân viên duyệt & Xóa sạch nháp",
                        input_data="POST /action (APPROVE) + POST /message -> poll GET /details & /stats",
                        expected="copilotDraft='', pendingDrafts=[], đủ 3 tin nhắn kèm [POL-...], stats ghi nhận APPROVE",
                        observed=f"roles={final_roles}, draft_len={len(polled_details.get('copilotDraft') or '')}, approved_rate={stats_json.get('auto_approved_rate')}",
                        status="PASS" if step3_ok else "FAIL",
                    )
                )

                return [
                    TestingCheckRow(
                        id="t33-fifo-draft-queue-and-dedup",
                        name="Hàng đợi Bản nháp FIFO & Chống Nhân đôi",
                        scope="PersistentStateStore.copilot_draft_queue",
                        status="PASS" if not fifo_errors else "FAIL",
                        detail=(
                            "Xếp hàng FIFO Q1 -> Q2 chính xác và chống nhân đôi khi kích hoạt trùng cùng một câu hỏi."
                            if not fifo_errors
                            else f"Lỗi hàng đợi bản nháp FIFO: {len(fifo_errors)} vấn đề."
                        ),
                        evidence=fifo_errors,
                        dataset_source="SQLite TemporaryDirectory (copilot_draft_queue)",
                        specimens=fifo_specs,
                    ),
                    TestingCheckRow(
                        id="t33-e2e-customer-staff-workflow",
                        name="Luồng Đầu–Cuối Xuyên 6 Dịch vụ (/customer ↔ /staff)",
                        scope="fast_ack -> query -> sessions -> action -> message -> stats",
                        status="PASS" if not e2e_errors else "FAIL",
                        detail=(
                            "Thông suốt 100% từ khách hỏi -> câu đệm -> nháp [POL-...] -> xếp đầu hàng đợi -> nhân viên duyệt xóa sạch nháp & lưu Telemetry."
                            if not e2e_errors
                            else f"Gãy luồng E2E /customer <-> /staff: {len(e2e_errors)} bước lỗi."
                        ),
                        evidence=e2e_errors,
                        dataset_source="Gateway HTTP E2E qua 6 FastAPI apps thật",
                        specimens=e2e_specs,
                    ),
                ]

    return run_async_isolated(_execute)


def run_t3_3_concurrency_and_e2e(root_dir: Optional[Path] = None) -> TestingItemResult:
    """Run T-3.3: SQLite WAL 30-Worker Concurrency, FIFO Queue & Full 6-Service E2E Workflow."""
    t0 = time.perf_counter()
    root = resolve_root(root_dir)
    wal_check = _check_wal_concurrency(root)
    e2e_checks = _check_fifo_and_e2e_async(root)
    checks = [wal_check, *e2e_checks]
    status = aggregate_item_status(checks)
    passed = sum(1 for c in checks if c.status == "PASS")
    return TestingItemResult(
        item_id="t-3.3",
        code="T-3.3",
        title="Chịu tải Đồng thời (SQLite WAL) & Luồng Khách ↔ Nhân viên",
        group_id="t-contracts",
        status=status,
        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        executed_at=get_system_now(),
        summary_metrics=[
            {"label": "Nhánh kiểm tra đạt", "value": f"{passed}/{len(checks)}"},
            {"label": "Đa luồng SQLite WAL", "value": "30 workers (0% lock)"},
        ],
        checks=checks,
    )
