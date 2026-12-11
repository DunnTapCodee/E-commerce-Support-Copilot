"""Business safety guardrail checks for API Gateway.
Includes:
1. Rule-based Intent Guard (Confidence threshold < 0.60, out-of-scope, explicit human agent).
2. Financial Action Guard (Interception of refund/payment actions to prevent automated financial execution).
3. Temporal Policy Guard (Lọc bẫy chính sách cũ: So sánh effective_date và expiration_date với ngày hiện tại).
4. Response Faithfulness & Hallucination Guard (NLI Entailment Check & Guardrails Framework Adapter).
"""

from datetime import date
import re
from typing import Any, Dict, List, Optional, Tuple

from contracts.safety import (
    PURE_COURTESY_PATTERNS,
    PROMPT_INJECTION_PATTERNS,
    evaluate_prompt_injection,
    is_intent_in_scope,
    is_valid_confidence,
    policy_temporal_status,
    evaluate_response_faithfulness as _shared_evaluate_response_faithfulness,
    evaluate_runtime_safety_envelope as _shared_evaluate_runtime_safety_envelope,
    extract_numeric_entities as _extract_numeric_entities,
    split_into_claims as _split_into_claims,
)
from contracts.schemas import (
    GuardrailResult,
    IntentPredictionResponse,
    RetrievedDocument,
    get_vn_today,
)
from services.gateway.src.config import (
    DISABLE_CONFIDENCE_GUARD,
    FAITHFULNESS_THRESHOLD,
    FINANCIAL_INTENTS,
    INTENT_CONFIDENCE_THRESHOLD,
)


def _escalate(
    reason: str,
    temporal_status: Optional[str] = None,
    faithfulness_score: Optional[float] = None,
    hallucination_detected: Optional[bool] = None,
) -> GuardrailResult:
    """Create a safe decision that prevents LLM generation or blocks draft."""
    return GuardrailResult(
        allow_llm=False,
        action_type="ESCALATE_HUMAN",
        reason=reason,
        temporal_status=temporal_status,
        faithfulness_score=faithfulness_score,
        hallucination_detected=hallucination_detected,
    )


# =====================================================================
# 1. Rule-based Intent Guardrails
# =====================================================================
def evaluate_intent_guard(
    intent_resp: IntentPredictionResponse,
) -> GuardrailResult:
    """Reject invalid, uncertain, or unsupported intent predictions."""

    confidence = intent_resp.confidence

    # Fail closed if confidence is invalid.
    if not is_valid_confidence(confidence):
        return _escalate(
            "Confidence không hợp lệ; cần nhân viên kiểm tra."
        )

    if not intent_resp.intent or not intent_resp.intent.strip():
        return _escalate(
            "Không xác định được ý định của khách hàng."
        )

    if intent_resp.intent == "human_agent":
        return _escalate(
            "Khách hàng yêu cầu hỗ trợ trực tiếp từ nhân viên."
        )

    if not intent_resp.is_in_scope or not is_intent_in_scope(intent_resp.intent) or intent_resp.model_name == "unavailable_fallback":
        return _escalate(
            "Yêu cầu nằm ngoài phạm vi hỗ trợ; cần nhân viên xử lý."
        )

    if not DISABLE_CONFIDENCE_GUARD and confidence < INTENT_CONFIDENCE_THRESHOLD:
        if getattr(intent_resp, "confidence_source", None) == "llm_clarity":
            return _escalate(
                "Câu hỏi còn mơ hồ hoặc thiếu ngữ cảnh; cần nhân viên xác nhận ý định."
            )
        return _escalate(
            f"Độ tin cậy thấp ({confidence:.0%}); "
            "cần nhân viên xác nhận ý định."
        )

    return GuardrailResult(
        allow_llm=True,
        action_type="PROCEED_TO_LLM",
        reason="Ý định hợp lệ, nằm trong phạm vi và đạt ngưỡng tin cậy.",
    )


# =====================================================================
# 2. Financial Safety Guardrails
# =====================================================================
def evaluate_financial_guard(
    intent: str,
) -> Optional[GuardrailResult]:
    """Prevent financial intents from triggering automated decisions."""

    if intent in FINANCIAL_INTENTS:
        return GuardrailResult(
            allow_llm=False,
            action_type="DIRECT_REFUND_FORM",
            reason=(
                "Yêu cầu tài chính cần nhân viên đối soát và quyết định. "
                "Hệ thống không tự phê duyệt hoặc thực hiện giao dịch."
            ),
        )

    return None


# =====================================================================
# 3. Temporal Policy Guard (Lọc bẫy chính sách cũ)
# =====================================================================
def check_temporal_validity(
    doc: RetrievedDocument,
    reference_date: Optional[date] = None,
) -> Tuple[bool, str, str]:
    """Expose the shared temporal policy rule with Gateway audit context."""
    status = policy_temporal_status(doc, reference_date or get_vn_today())
    details = {
        "ACTIVE": "đang có hiệu lực",
        "EXPIRED": "hết hiệu lực hoặc thiếu dữ liệu thời hạn hợp lệ",
        "NOT_YET_EFFECTIVE": "chưa có hiệu lực",
        "SUPERSEDED": "đã bị thay thế",
    }
    return status == "ACTIVE", status, f"Chính sách [{doc.doc_id}] {details[status]}."


def evaluate_policy_guard(
    citations: List[RetrievedDocument],
    reference_date: Optional[date] = None,
) -> GuardrailResult:
    """Require usable, active, and temporally valid policy documents before LLM generation.

    Applies differentiated validation rules by policy_type:
    - permanent : inactive or outside explicitly configured dates
    - temporary : blocked if outside [effective_date, expiration_date] or is_active=False
    - superseded: always blocked
    """

    if not citations:
        return _escalate(
            "Không tìm thấy tài liệu chính sách làm căn cứ trả lời."
        )

    empty_docs = []
    expired_docs = []
    future_docs = []
    superseded_docs = []

    for doc in citations:
        if not doc.doc_id.strip() or not doc.content.strip():
            empty_docs.append(doc.doc_id or "UNKNOWN")
            continue

        is_valid, status, detail = check_temporal_validity(doc, reference_date)
        if not is_valid:
            if status == "SUPERSEDED":
                superseded_docs.append(f"{doc.doc_id} ({detail})")
            elif status == "EXPIRED":
                expired_docs.append(f"{doc.doc_id} ({detail})")
            elif status == "NOT_YET_EFFECTIVE":
                future_docs.append(f"{doc.doc_id} ({detail})")

    if empty_docs:
        return _escalate(
            f"Tài liệu rỗng hoặc thiếu nội dung: {', '.join(empty_docs)}."
        )

    if superseded_docs:
        return _escalate(
            reason=(
                "Phát hiện tài liệu đã bị thay thế (Superseded Policy Guard): "
                f"{'; '.join(superseded_docs)}. "
                "Hệ thống từ chối sử dụng tài liệu lỗi thời làm căn cứ tư vấn."
            ),
            temporal_status="SUPERSEDED",
        )

    if expired_docs:
        return _escalate(
            reason=(
                "Phát hiện tài liệu hết hiệu lực (Temporal Policy Guard): "
                f"{'; '.join(expired_docs)}. "
                "Hệ thống tự động kích hoạt Fail-Safe ngăn ngừa tư vấn sai chính sách cũ."
            ),
            temporal_status="EXPIRED",
        )

    if future_docs:
        return _escalate(
            reason=(
                "Phát hiện tài liệu chưa đến ngày áp dụng (Temporal Policy Guard): "
                f"{'; '.join(future_docs)}. "
                "Chính sách chưa chính thức có hiệu lực."
            ),
            temporal_status="NOT_YET_EFFECTIVE",
        )

    return GuardrailResult(
        allow_llm=True,
        action_type="PROCEED_TO_LLM",
        reason="Tất cả tài liệu trích dẫn đều đầy đủ và đang trong thời hạn hiệu lực.",
        temporal_status="ACTIVE",
    )


def evaluate_response_faithfulness(
    draft_text: str,
    citations: List[RetrievedDocument],
    threshold: float = FAITHFULNESS_THRESHOLD,
    customer_query: Optional[str] = None,
    order_data: Optional[Dict[str, Any]] = None,
) -> GuardrailResult:
    """Delegate NLI entailment & numeric faithfulness verification to contracts.safety."""
    return _shared_evaluate_response_faithfulness(
        draft_text=draft_text,
        citations=citations,
        threshold=threshold,
        customer_query=customer_query,
        order_data=order_data,
    )


# =====================================================================
# 5. Specialized Guardrails Framework Adapter (NeMo / Guardrails AI)
# =====================================================================
class SpecializedGuardrailAdapter:
    """Adapter illustrating integration with specialized frameworks:
    - NVIDIA NeMo Guardrails (Colang-based input/output rails).
    - Guardrails AI (guardrails-ai validators: ProvenByDocs, HallucinationDetector).
    Provides extensible hooks for member experimentation.
    """

    def __init__(self, engine_type: str = "native_nli"):
        self.engine_type = engine_type  # 'native_nli', 'nemo_guardrails', 'guardrails_ai'

    def apply_input_rails(self, query: str, intent_resp: IntentPredictionResponse) -> GuardrailResult:
        """Input rails: Verify query intent confidence and financial boundary."""
        intent_res = evaluate_intent_guard(intent_resp)
        if not intent_res.allow_llm:
            return intent_res

        fin_res = evaluate_financial_guard(intent_resp.intent)
        if fin_res and not fin_res.allow_llm:
            return fin_res

        return intent_res

    def apply_retrieval_rails(self, citations: List[RetrievedDocument]) -> GuardrailResult:
        """Retrieval rails: Temporal policy validity and freshness verification."""
        return evaluate_policy_guard(citations)

    def apply_output_rails(self, draft_text: str, citations: List[RetrievedDocument]) -> GuardrailResult:
        """Output rails: Response faithfulness and hallucination entailment check."""
        return evaluate_response_faithfulness(draft_text, citations)


def evaluate_runtime_safety_envelope(
    customer_query: str,
    draft_text: str,
    order_data: Optional[Dict[str, Any]] = None,
    citations: Optional[List[RetrievedDocument]] = None,
    faithfulness_threshold: float = FAITHFULNESS_THRESHOLD,
) -> GuardrailResult:
    """Delegate hard-blocking safety envelope & faithfulness parity check to contracts.safety."""
    return _shared_evaluate_runtime_safety_envelope(
        customer_query=customer_query,
        draft_text=draft_text,
        order_data=order_data,
        citations=citations,
        faithfulness_threshold=faithfulness_threshold,
    )

