"""Copilot Draft Engine (Phần 3: Bản thảo câu trả lời gợi ý của Copilot cho Nhân viên).
Assembles full 6-layer context (Input, Intent, Facts, Order Data, Memory, Policy Citations)
and generates a polite, grounded agent draft response ready for staff review and approval.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, AsyncGenerator, Dict, List, Optional

from contracts.llm_failover import (
    DEFAULT_OPENAI_BASE_URL,
    call_chat_completion_with_failover,
    get_available_api_keys,
    get_default_openai_model,
    stream_chat_completion_with_failover,
)
from contracts.safety import (
    redact_pii,
    sanitize_facts_for_external_llm,
    sanitize_order_for_external_llm,
)
from services.conversation_service.src.policies.offline_fallback import OfflineDraftFallback

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "openai_compatible").lower()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", DEFAULT_OPENAI_BASE_URL).rstrip("/")
OPENAI_MODEL = get_default_openai_model()


class GeneratedDraft(str):
    """Draft text with the backend that supplied it."""

    def __new__(cls, text: str, mode: str):
        draft = super().__new__(cls, text)
        draft.mode = mode
        return draft


class CopilotDraftEngine:
    """Full-Context Draft Engine generating ready-to-approve agent responses."""

    @classmethod
    async def _call_openai_compatible(cls, prompt: str, api_key: str = "") -> Optional[str]:
        """Generate response via OpenAI-compatible API endpoint with automatic multi-key failover."""
        model = os.getenv("OPENAI_MODEL", OPENAI_MODEL)
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Bạn là trợ lý AI Copilot CSKH Tiki. Trả lời bằng tiếng Việt chuẩn mực CSKH, "
                        "CHỈ dùng đúng số liệu/mốc thời gian có nguyên văn trong hồ sơ đơn hàng và chính sách được cấp, "
                        "không tự bịa số liệu ngoài và không tự hứa hoàn tiền/tặng voucher vượt thẩm quyền."
                    ),
                },
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.2,
            "max_tokens": 4096,
        }

        try:
            res_data = await call_chat_completion_with_failover(payload, timeout=25.0)
            if res_data and "choices" in res_data and res_data["choices"]:
                msg = res_data["choices"][0].get("message", {})
                content = (msg.get("content") or "").strip()
                if content:
                    return content
        except Exception as exc:
            print(f"[CopilotDraftEngine] OpenAI-compatible call error: {exc}")
        return None

    @classmethod
    async def _stream_openai_compatible(cls, prompt: str, api_key: str = "") -> AsyncGenerator[str, None]:
        """Stream response tokens via OpenAI-compatible API endpoint with automatic multi-key failover."""
        model = os.getenv("OPENAI_MODEL", OPENAI_MODEL)
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Bạn là trợ lý AI Copilot CSKH Tiki. Trả lời bằng tiếng Việt chuẩn mực CSKH, "
                        "CHỈ dùng đúng số liệu/mốc thời gian có nguyên văn trong hồ sơ đơn hàng và chính sách được cấp, "
                        "không tự bịa số liệu ngoài và không tự hứa hoàn tiền/tặng voucher vượt thẩm quyền."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 4096,
        }

        try:
            async for token in stream_chat_completion_with_failover(payload, timeout=30.0):
                yield token
        except Exception as exc:
            print(f"[CopilotDraftEngine] Stream error: {exc}")

    @staticmethod
    def _format_multi_order_candidates(multi_order_context: Optional[Dict[str, Any]], max_items: int = 15) -> str:
        """Format candidate orders (including payment, carrier, amount) for LLM prompt or fallback."""
        if not multi_order_context:
            return ""
        candidates = multi_order_context.get("candidates") or []
        if not candidates:
            return ""
        lines: List[str] = []
        for idx, o in enumerate(candidates[:max_items], 1):
            oid = o.get("order_id", "N/A")
            status = o.get("order_status") or o.get("status") or "Đang xử lý"
            items = ", ".join(f"{it.get('name')} (x{it.get('quantity', 1)})" for it in o.get("items", [])) or "Sản phẩm đặt mua"
            amount = f"{int(o.get('total_amount')):,.0f} VNĐ" if o.get("total_amount") else ""
            pm = o.get("payment_method") or ""
            carrier = o.get("carrier") or ""
            eta = o.get("promised_delivery_date") or o.get("estimated_delivery")
            meta_parts = [p for p in [amount, pm, carrier, f"Dự kiến: {eta}" if eta else ""] if p]
            meta_str = f" | {' | '.join(meta_parts)}" if meta_parts else ""
            lines.append(f"{idx}. #{oid} ({status}) — {items}{meta_str}")
        return "\n".join(lines)

    @staticmethod
    def build_full_context_prompt(
        user_query: str,
        intent: str,
        facts: Dict[str, Any],
        order_data: Optional[Dict[str, Any]],
        context_summary: Optional[str],
        recent_turns_text: str,
        citations: List[Any],
        multi_order_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Assemble all 6 context layers into a structured prompt."""
        # 1. Order details
        order_str = "Chưa có thông tin đơn hàng cụ thể."
        if multi_order_context and multi_order_context.get("candidates"):
            reason = multi_order_context.get("reason", "multiple_customer_orders")
            filter_label = multi_order_context.get("filter_label")
            candidates_str = CopilotDraftEngine._format_multi_order_candidates(multi_order_context)
            summary = multi_order_context.get("computed_summary")
            summary_str = ""
            if isinstance(summary, dict):
                summary_str = (
                    f"\nTỔNG HỢP HỆ THỐNG ĐÃ TÍNH SẴN: "
                    f"Tổng số đơn={summary.get('total_orders', 0)} | "
                    f"Số đơn tính tiền hợp lệ={summary.get('paid_order_count', 0)} | "
                    f"Tổng tiền đã thanh toán/hợp lệ={summary.get('total_paid_amount', 0):,} VNĐ | "
                    f"Số đơn hủy/lỗi thanh toán={summary.get('excluded_count', 0)}"
                )
            order_str = (
                f"KHÁCH HÀNG CÓ NHIỀU ĐƠN HÀNG PHÙ HỢP (Lý do: {reason}"
                f"{f', bộ lọc: {filter_label}' if filter_label else ''}):{summary_str}\n{candidates_str}"
            )
        elif order_data:
            safe_order = sanitize_order_for_external_llm(order_data) or {}
            order_id = safe_order.get("order_id", "N/A")
            status = safe_order.get("order_status") or safe_order.get("status", "N/A")
            amount = f"{safe_order.get('total_amount', 0):,} VNĐ" if safe_order.get("total_amount") else "N/A"
            payment_method = safe_order.get("payment_method", "N/A")
            carrier = safe_order.get("carrier") or safe_order.get("shipper_name") or "Đơn vị vận chuyển Tiki"
            tracking_code = safe_order.get("tracking_code", "")
            est_delivery = safe_order.get("promised_delivery_date") or safe_order.get("estimated_delivery") or "chưa có lịch hẹn cụ thể"
            customer_name = safe_order.get("customer_name", "Khách hàng")
            phone = safe_order.get("phone", "[REDACTED_PHONE]")
            items = ", ".join(f"{it.get('name')} (x{it.get('quantity', 1)})" for it in safe_order.get("items", [])) or "Sản phẩm đặt mua"
            order_str = (
                f"Mã đơn: {order_id} | Người nhận: {customer_name} (SĐT: {phone}) | Trạng thái: {status} | "
                f"Sản phẩm: {items} | Giá trị: {amount} | Thanh toán: {payment_method} | "
                f"Đơn vị giao: {carrier} (Vận đơn: {tracking_code}) | Dự kiến giao: {est_delivery}"
            )

        # 2. Policy citations
        docs_str = "\n".join(
            [f"--- [{d.doc_id}] {d.title} ---\n{d.content}" for d in citations if getattr(d, "is_active", True)]
        )
        if not docs_str:
            docs_str = "Không có tài liệu trích xuất."

        # 3. Facts (PII masked before sending to external LLM)
        safe_facts = sanitize_facts_for_external_llm(facts)
        facts_str = ", ".join([f"{k}: {v}" for k, v in safe_facts.items()]) if safe_facts else "Chưa có"
        safe_user_query = redact_pii(user_query)
        safe_ctx_summary = redact_pii(context_summary or "") or "Chưa có tóm tắt trước đó."
        safe_recent_turns = redact_pii(recent_turns_text or "") or "Lượt trao đổi đầu tiên."

        prompt = f"""Bạn là AI Copilot thông minh hỗ trợ nhân viên Chăm sóc Khách hàng (CSKH) của sàn thương mại điện tử Tiki.
Nhiệm vụ: Soạn sẵn một BẢN THẢO CÂU TRẢ LỜI HOÀN CHỈNH, LỊCH SỰ, CHUẨN XÁC để nhân viên CSKH duyệt và gửi cho khách hàng.

=== HỒ SƠ NGỮ CẢNH HỘI THOẠI ===
1. CÂU HỎI HIỆN TẠI CỦA KHÁCH:
"{safe_user_query}"

2. Ý ĐỊNH ĐÃ XÁC ĐỊNH:
{intent}

3. THỰC THỂ ĐÃ BÓC TÁCH (FACTS):
{facts_str}

4. DỮ LIỆU ĐƠN HÀNG HỆ THỐNG:
{order_str}

5. TÓM TẮT BỐI CẢNH PHIÊN CHAT:
{safe_ctx_summary}

6. LỊCH SỬ TRAO ĐỔI GẦN NHẤT:
{safe_recent_turns}

7. TÀI LIỆU CHÍNH SÁCH THAM CHIẾU (NẾU CÓ):
{docs_str}

=== QUY TẮC BẮT BUỘC KHI SOẠN THẢO BẢN THẢO CSKH ===
1. QUY TẮC XƯNG HÔ: Luôn xưng "em" và gọi khách hàng là "anh/chị" (hoặc "mình"). TUYỆT ĐỐI KHÔNG dùng từ "bạn" khi xưng hô với khách hàng. Luôn mở đầu tự nhiên bằng "Dạ em chào anh/chị [Tên khách nếu có]...".
2. TRẢ LỜI TRỰC DIỆN & HÀNH ĐỘNG NGAY: Đưa thông tin khách đang cần (trạng thái, ngày nhận hàng, số tiền, cách xử lý) ngay trong 1-2 câu đầu tiên.
3. TẬN DỤNG TRIỆT ĐỂ DỮ LIỆU ĐƠN HÀNG: Khi hồ sơ có thông tin đơn hàng cụ thể, BẮT BUỘC nêu rõ mã đơn, tên sản phẩm, trạng thái và ngày giao dự kiến. TUYỆT ĐỐI KHÔNG hướng dẫn khách "vào mục Đơn hàng của tôi trên App để tự kiểm tra", vì khách đang yêu cầu nhân viên tra cứu trực tiếp!
4. NẾU THIẾU MÃ ĐƠN HÀNG: Khi khách hỏi về đơn mà chưa có mã đơn trong hệ thống, hãy ân cần xin mã: "Dạ anh/chị cho em xin mã đơn hàng hoặc số điện thoại để em kiểm tra ngay giúp mình nhé ạ."
5. CĂN CỨ PHÁP LÝ & CHÍNH SÁCH: Khi nêu thời hạn đổi trả, điều kiện hoàn tiền hay voucher, BẮT BUỘC trích dẫn mã tài liệu ở cuối câu theo định dạng [POL-XXX].
6. ĐỘ DÀI & ĐỊNH DẠNG: Tối đa 150 từ, súc tích, mạch lạc (nếu là các bước thực hiện thì dùng tối đa 3 gạch đầu dòng rõ ràng).
7. NẾU KHÁCH HỎI ƯU ĐÃI/VOUCHER: Giải đáp các chương trình ưu đãi, mã giảm giá, voucher freeship (trích dẫn [POL-PROMO-001] hoặc liên quan). TUYỆT ĐỐI KHÔNG lạc đề sang bưu tá hay vận chuyển khi khách hỏi khuyến mãi!
8. CÂU HỎI NGOÀI PHẠM VI (Out of Scope): Nếu khách hỏi thời tiết, toán học, tin tức bên ngoài, hãy từ chối khéo léo, lịch sự và hỏi xem khách có cần hỗ trợ gì về mua sắm Tiki không.
9. NẾU HỒ SƠ CÓ DANH SÁCH NHIỀU ĐƠN HÀNG PHÙ HỢP: Hãy liệt kê ngắn gọn mã đơn, tên sản phẩm và trạng thái của từng đơn (tối đa 5 đơn), đồng thời mời anh/chị xác nhận chính xác mã đơn (ví dụ ORD-1026) muốn kiểm tra hoặc thao tác tiếp.
10. TUYỆT ĐỐI KHÔNG xuất ra tiêu đề, nhãn hệ thống (ví dụ: "**BẢN THẢO CÂU TRẢ LỜI**" hay "Dưới đây là bản thảo"). Hãy bắt đầu trực tiếp bằng lời chào lịch sự gửi cho khách hàng.
11. TRUNG THỰC SỐ LIỆU TUYỆT ĐỐI: Chỉ nêu các con số (số ngày, giờ, phần trăm `%`, số tiền, thời hạn, thông số pin/kỹ thuật) xuất hiện NGUYÊN VĂN trong mục `DỮ LIỆU ĐƠN HÀNG HỆ THỐNG` hoặc `TÀI LIỆU CHÍNH SÁCH THAM CHIẾU`. TUYỆT ĐỐI KHÔNG tự thêm số liệu ngoài như "100%", "70 ngày", "24h" khi tài liệu được cấp không ghi.
12. KHÔNG CAM KẾT VƯỢT THẨM QUYỀN: Tuyệt đối KHÔNG viết "sẽ hoàn tiền", "chắc chắn hoàn trả", "đã duyệt hoàn", "tặng voucher" hay "báo kho mở niêm phong" khi trạng thái đơn chưa ở `CANCELLED`/`RETURN_APPROVED`/`REFUND_PENDING`. Với yêu cầu hủy đơn, đổi trả hoặc khiếu nại cần xử lý tài chính, dùng câu trung lập: "em đã ghi nhận và chuyển bộ phận kiểm soát đơn hàng / nhân viên CSKH đối soát và xác nhận cho anh/chị".
"""
        return prompt

    @classmethod
    async def generate_draft(
        cls,
        user_query: str,
        intent: str,
        facts: Dict[str, Any],
        order_data: Optional[Dict[str, Any]],
        context_summary: Optional[str],
        recent_turns_text: str,
        citations: List[Any],
        is_live_chat: bool = False,
        multi_order_context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Generate response draft via hybrid AI generation + smart macro safety."""

        # Case 0: Live chat handover
        if intent == "human_agent" or is_live_chat:
            return (
                "Dạ em chào anh/chị, em là chuyên viên CSKH phụ trách hỗ trợ trực tiếp cho mình đây ạ. "
                "Em đã nắm được thông tin anh/chị đang cần hỗ trợ từ hệ thống. "
                "Anh/chị chia sẻ chi tiết giúp em vấn đề để em xử lý ngay cho mình nhé ạ!"
            )

        # Case 0b: Explicit out-of-scope from Intent Service when no order portfolio context applies
        if not multi_order_context and intent == "out_of_scope":
            return (
                "Dạ em chào anh/chị! Câu hỏi này hiện nằm ngoài phạm vi hỗ trợ thông tin đơn hàng và mua sắm của Tiki rồi ạ 😊. "
                "Anh/chị có cần em hỗ trợ thêm thông tin gì về đơn hàng, vận chuyển hay các chính sách mua sắm trên sàn Tiki không ạ?"
            )

        if intent in ("request_refund", "payment_issue"):
            return GeneratedDraft(
                "Em đã ghi nhận và sẽ chuyển nhân viên đối soát yêu cầu của anh/chị.",
                "blocked_financial",
            )

        # Case 2: LLM Generation with Full Multi-layer Context
        prompt = cls.build_full_context_prompt(
            user_query=user_query,
            intent=intent,
            facts=facts,
            order_data=order_data,
            context_summary=context_summary,
            recent_turns_text=recent_turns_text,
            citations=citations,
            multi_order_context=multi_order_context,
        )

        provider = os.getenv("LLM_PROVIDER", LLM_PROVIDER).lower()

        # 1. Primary: OpenAI-compatible (CKEY.VN with multi-key failover)
        if provider in ("openai_compatible", "openai", "auto") and get_available_api_keys():
            draft = await cls._call_openai_compatible(prompt)
            if draft:
                from contracts.safety import clean_draft_header
                return GeneratedDraft(clean_draft_header(draft), "openai_compatible")

        # 2. Grounded Semantic Fallback Draft when LLMs are unavailable
        return GeneratedDraft(cls._build_semantic_fallback_draft(
            user_query, intent, facts, order_data, citations, multi_order_context=multi_order_context
        ), "template_fallback")

    @classmethod
    async def generate_draft_stream(
        cls,
        user_query: str,
        intent: str,
        facts: Dict[str, Any],
        order_data: Optional[Dict[str, Any]],
        context_summary: Optional[str],
        recent_turns_text: str,
        citations: List[Any],
        is_live_chat: bool = False,
        multi_order_context: Optional[Dict[str, Any]] = None,
    ) -> AsyncGenerator[str, None]:
        """Stream drafted response tokens in real-time (~0.8s TTFT)."""
        # Case 0: Live chat handover
        if intent == "human_agent" or is_live_chat:
            yield (
                "Dạ em chào anh/chị, em là nhân viên CSKH Tiki trực tuyến đây ạ. "
                "Em đã tiếp nhận yêu cầu của mình và sẵn sàng hỗ trợ trực tiếp ngay bây giờ ạ!"
            )
            return

        # Case 1: Trivial closing/gratitude
        if intent in ("chitchat_greeting", "chitchat_farewell", "chitchat"):
            closing_res = (
                "Dạ em cảm ơn anh/chị! Nếu mình có bất kỳ thắc mắc hoặc cần hỗ trợ thêm thông tin nào khác về đơn hàng, "
                "anh/chị cứ nhắn lại cho em bất cứ lúc nào nhé. Chúc anh/chị một ngày mua sắm vui vẻ cùng Tiki ạ!"
            )
            yield closing_res
            return

        prompt = cls.build_full_context_prompt(
            user_query=user_query,
            intent=intent,
            facts=facts,
            order_data=order_data,
            context_summary=context_summary,
            recent_turns_text=recent_turns_text,
            citations=citations,
            multi_order_context=multi_order_context,
        )

        provider = os.getenv("LLM_PROVIDER", LLM_PROVIDER).lower()
        yielded_any = False
        if provider in ("openai_compatible", "openai", "auto") and get_available_api_keys():
            async for token in cls._stream_openai_compatible(prompt):
                yielded_any = True
                yield GeneratedDraft(token, "openai_compatible")

        if not yielded_any:
            # Fallback to static drafted text
            static_draft = await cls.generate_draft(
                user_query=user_query,
                intent=intent,
                facts=facts,
                order_data=order_data,
                context_summary=context_summary,
                recent_turns_text=recent_turns_text,
                citations=citations,
                is_live_chat=is_live_chat,
                multi_order_context=multi_order_context,
            )
            yield static_draft

    @classmethod
    def _build_semantic_fallback_draft(cls, user_query: str, intent: str, facts: Dict[str, Any], order_data: Optional[Dict[str, Any]], citations: List[Any], multi_order_context: Optional[Dict[str, Any]] = None) -> str:
        return OfflineDraftFallback.build_draft(user_query=user_query, intent=intent, facts=facts, order_data=order_data, citations=citations, multi_order_context=multi_order_context)
