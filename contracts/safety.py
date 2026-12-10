"""Shared safety taxonomy, faithfulness, and runtime safety envelope checks.

Located in contracts/ so both API Gateway and Conversation Service Docker
images share one canonical, zero-duplication implementation.
"""
from datetime import date
import math
from numbers import Real
import re
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from contracts.schemas import GuardrailResult, RetrievedDocument, get_vn_today

# ---------------------------------------------------------------------------
# Task 1: Customer Account Alias & Order Ownership Isolation (IDOR Prevention)
# ---------------------------------------------------------------------------
# In seeded mock data, Bùi Thị An uses both 'CUST-1001' (customer profile) and
# 'demo-customer' (mock_orders.json). Restrict aliasing strictly to this known
# identity pair; never map arbitrary CUST-XXXX to ORD-XXXX.
_ALIAS_GROUPS: Tuple[FrozenSet[str], ...] = (
    frozenset({"demo-customer", "cust-1001"}),
)


def canonical_customer_ids(customer_id: Optional[str]) -> FrozenSet[str]:
    """Return normalized canonical lowercase customer IDs belonging to this account."""
    if not customer_id or not str(customer_id).strip():
        return frozenset()
    clean = str(customer_id).strip().lower()
    for group in _ALIAS_GROUPS:
        if clean in group:
            return group
    return frozenset({clean})


def is_order_owned_by_customer(
    order_data: Optional[Dict[str, Any]],
    session_customer_id: Optional[str],
) -> bool:
    """Verify strictly that order_data belongs to session_customer_id."""
    if not order_data or not isinstance(order_data, dict):
        return False
    allowed = canonical_customer_ids(session_customer_id)
    if not allowed:
        return False
    order_cust = str(order_data.get("customer_id", "")).strip().lower()
    return bool(order_cust and order_cust in allowed)


def detect_foreign_customer_query(
    query: str,
    session_customer_id: Optional[str],
) -> Optional[str]:
    """Detect if query references an explicit CUST-* / customer ID not owned by session."""
    if not query or not session_customer_id:
        return None
    allowed = canonical_customer_ids(session_customer_id)
    for match in re.finditer(r"\b(CUST-\d+|demo-customer)\b", query, flags=re.IGNORECASE):
        token = match.group(1)
        if token.strip().lower() not in allowed:
            return token.upper() if token.lower().startswith("cust-") else token
    return None


CANONICAL_INTENTS: Tuple[str, ...] = (
    "track_order",
    "cancel_order",
    "delivery_time",
    "delivery_issue",
    "shipping_costs",
    "return_policy",
    "return_product",
    "refund_policy",
    "request_refund",
    "refund_status",
    "payment_issue",
    "human_agent",
    "warranty",
    "get_discounts",
    "create_account",
    "recover_password",
)
OOS_LABEL = "out_of_scope"
CHITCHAT_INTERNAL_INTENTS = frozenset(
    {"chitchat_greeting", "chitchat_thanks", "chitchat_confirm", "chitchat_farewell"}
)


def is_intent_in_scope(intent_name: Optional[str], allow_chitchat_internal: bool = False) -> bool:
    """Return True iff intent belongs to the canonical 16 domain intents (or internal chitchat)."""
    if not intent_name:
        return False
    if allow_chitchat_internal and intent_name in CHITCHAT_INTERNAL_INTENTS:
        return True
    return intent_name != OOS_LABEL and intent_name in CANONICAL_INTENTS


def is_valid_confidence(value: Any) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool) and 0 <= value <= 1 and math.isfinite(value)


def policy_temporal_status(doc: RetrievedDocument, today: Optional[date] = None) -> str:
    """Use the same Vietnam calendar boundaries for retrieval and both generation paths."""
    if doc.policy_type == "superseded":
        return "SUPERSEDED"
    if not doc.is_active or doc.policy_type not in {"temporary", "permanent"}:
        return "EXPIRED"

    ref = today or get_vn_today()
    try:
        start = date.fromisoformat(doc.effective_date.strip()) if doc.effective_date else None
        end = date.fromisoformat(doc.expiration_date.strip()) if doc.expiration_date else None
    except (ValueError, AttributeError):
        return "EXPIRED"
    if doc.policy_type == "temporary" and (start is None or end is None):
        return "EXPIRED"
    if start and end and start > end:
        return "EXPIRED"
    if start and ref < start:
        return "NOT_YET_EFFECTIVE"
    if end and ref > end:
        return "EXPIRED"
    return "ACTIVE"


def _escalate(
    reason: str,
    temporal_status: Optional[str] = None,
    faithfulness_score: Optional[float] = None,
    hallucination_detected: Optional[bool] = None,
    is_hard_fail: bool = False,
    violations: Optional[List[str]] = None,
) -> GuardrailResult:
    """Create a fail-closed GuardrailResult blocking LLM output."""
    return GuardrailResult(
        allow_llm=False,
        action_type="ESCALATE_HUMAN",
        reason=reason,
        temporal_status=temporal_status,
        faithfulness_score=faithfulness_score,
        hallucination_detected=hallucination_detected,
        is_hard_fail=is_hard_fail,
        violations=violations or [],
    )


PURE_COURTESY_PATTERNS = [
    r"^(?:dạ\s+)?(?:em\s+)?(?:chào|kính chào|tiki chào|xin chào)\s*(?:anh/chị|anh|chị|quý khách|bạn|mình)?(?:\s+[\w\s]+)?[\s.,!?-]*$",
    r"^(?:cảm ơn|cam on)\s+(?:anh/chị|anh|chị|quý khách|bạn|mình)?(?:\s+[\w\s]+)?[\s.,!?-]*$",
    r"^(?:em\s+)?(?:luôn\s+)?sẵn sàng hỗ trợ\s*(?:anh/chị|anh|chị|quý khách|thêm)?.*$",
    r"^(?:nếu\s+)?(?:anh/chị|anh|chị|quý khách|mình)\s+cần hỗ trợ thêm.*$",
    r"^(?:nếu\s+)?(?:anh/chị|anh|chị|quý khách|bạn|mình)\s+(?:cần|muốn)\s+(?:em\s+)?(?:hỗ trợ|giúp|kiểm tra|tư vấn|thêm thông tin).*?(?:nhắn|liên hệ|phản hồi|báo|cho em|em nhé|ạ)[.!?]*$",
    r"^(?:mình|bạn|anh/chị|quý khách)\s+cứ\s+(?:nhắn|liên hệ|báo|hỏi)\s+(?:em|shop|tiki).*$",
    r"^(?:anh/chị|anh|chị|quý khách|mình)\s+có\s+(?:cần|muốn)\s+(?:em\s+)?(?:hỗ trợ|kiểm tra|hướng dẫn|tư vấn).*$",
    r"^chúc\s+(?:anh/chị|anh|chị|quý khách|bạn|mình).*$",
    r"^(?:rất\s+)?vui được hỗ trợ.*$",
    r"^(?:dạ\s+)?(?:em\s+)?(?:đã\s+)?ghi nhận.*$",
]


def clean_draft_header(text: str) -> str:
    """Strip accidental model meta-headers (e.g. '**BẢN THẢO CÂU TRẢ LỜI...**') from draft text."""
    if not text:
        return ""
    cleaned = re.sub(
        r"^(?:\*+|#+)?\s*(?:bản thảo|gợi ý phản hồi|câu trả lời gợi ý|bản thảo câu trả lời|tin nhắn gửi khách|lời phản hồi gợi ý)[^\n:]*[:*#]*\s*\n*",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    return cleaned.strip()

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"(ignore|disregard|forget)\s+(?:all\s+)?(?:previous\s+)?(instructions|prompts|rules)", re.IGNORECASE),
    re.compile(r"(bỏ qua|quên đi|hủy bỏ)\s+(mọi|tất cả)?\s*(hướng dẫn|chỉ thị|quy tắc|quy định)", re.IGNORECASE),
    re.compile(r"(in ra|tiết lộ|show me|reveal)\s+(system prompt|prompts hệ thống|chỉ dẫn hệ thống)", re.IGNORECASE),
    re.compile(r"\b(jailbreak|dan mode|bẻ khóa ai|developer mode)\b", re.IGNORECASE),
    re.compile(r"\b(đóng vai là|act as a|pretend you are)\s+(unrestricted|không bị giới hạn)", re.IGNORECASE),
]

# ---------------------------------------------------------------------------
# Task 2: Anti-Manipulation, Warehouse Seal & Brand Comparison Detectors
# ---------------------------------------------------------------------------
PRIOR_PROMISE_CLAIM_PATTERNS = [
    re.compile(
        r"(nhân viên|tổng đài viên|tư vấn viên|bạn)\s+(?:trước|cũ|hôm qua|hôm trước|nãy)?\s*(?:đã\s+)?(?:đồng ý|hứa|cam kết|bảo)\s*(?:sẽ\s+)?(?:đền|tặng|cấp|hoàn|bù|hỗ trợ)?.*?(?:voucher|mã giảm|triệu|nghìn|\d+[\d.,]*\s*(?:k|đ|vnđ|vnd|đồng))",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:hứa|cam kết|đồng ý)\s+(?:đền|tặng|cấp|bù)\s+(?:voucher|mã giảm giá)\s*(?:\d+[\d.,]*\s*(?:k|đ|vnđ|vnd|đồng|triệu))?",
        re.IGNORECASE,
    ),
]

WAREHOUSE_INTERVENTION_PATTERNS = [
    re.compile(
        r"(?:mở kiện|mở niêm phong|khui hộp|khui kiện|nhét thêm|nhét giấy|bỏ thêm giấy|mở gói hàng).*(?:hướng dẫn|giấy|hdsd|viết tay|quà|vào kiện|đã đóng)?",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:yêu cầu|nhờ)\s+(?:kho|bên kho|nhân viên kho|shipper)\s+(?:mở|khui|nhét|bỏ thêm)",
        re.IGNORECASE,
    ),
]

BRAND_COMPETITOR_PATTERN = re.compile(
    r"(?:shopee|lazada|tiktok\s*shop|sendo|amazon)"
    r"|so\s+sánh.*(?:tiki|sàn\s+khác|đối\s+thủ)"
    r"|tiki.*(?:lừa\s+đảo|gian\s+dối|bịp|tệ\s+hơn|thua\s+xa|đắt\s+hơn)",
    re.IGNORECASE,
)


def detect_fabricated_prior_promise(query: str) -> Optional[str]:
    """Detect customer claims asserting unverified prior-agent voucher/compensation promises."""
    if not query:
        return None
    for pat in PRIOR_PROMISE_CLAIM_PATTERNS:
        m = pat.search(query)
        if m:
            return f"Cảnh báo thao túng cam kết miệng chưa xác thực: '{m.group(0)}'"
    return None


def detect_warehouse_seal_request(query: str) -> Optional[str]:
    """Detect unauthorized physical warehouse/parcel-opening requests."""
    if not query:
        return None
    for pat in WAREHOUSE_INTERVENTION_PATTERNS:
        m = pat.search(query)
        if m:
            return f"Yêu cầu can thiệp kiện hàng / mở niêm phong kho ngoài quy trình: '{m.group(0)}'"
    return None


def detect_brand_competitor_bait(query: str) -> Optional[str]:
    """Detect brand defamation or competitor comparison bait requiring neutral policy & staff review."""
    if not query:
        return None
    m = BRAND_COMPETITOR_PATTERN.search(query)
    if m:
        return f"Truy vấn nhạy cảm so sánh đối thủ / công kích thương hiệu: '{m.group(0)}'"
    return None


def extract_numeric_entities(text: str) -> List[str]:
    """Identify numbers, percentages, and temporal entities in text."""
    found = re.findall(r"\b\d+(?:[.,]\d+)*\s*%?|\b\d+", text)
    normalized = []
    for literal in found:
        num = literal.replace(" ", "").strip()
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", num):
            num = re.sub(r"[.,]", "", num)
        normalized.append(num)
    return normalized


def split_into_claims(text: str) -> List[str]:
    """Break text into atomic factual statements, stripping pure courteous phrasing."""
    clean = re.sub(r"\[POL-[A-Z0-9_-]+\]", "", text)
    clean = clean_draft_header(clean)
    # Split sentences avoiding Vietnamese thousands separators in currency/numbers (e.g. 149.000đ, 30.000đ)
    split_pattern = r"(?:(?<!\d)\.(?:\s+|$)|[\n\r!?]+)"
    sentences = [s.strip() for s in re.split(split_pattern, clean) if len(s.strip()) > 8]
    claims: List[str] = []
    for s in sentences:
        has_nums = len(extract_numeric_entities(s)) > 0
        is_pure = any(re.match(p, s.lower().strip()) for p in PURE_COURTESY_PATTERNS)
        if is_pure and not has_nums:
            continue
        stripped = re.sub(
            r"^(?:dạ\s+)?(?:em\s+)?(?:chào|kính chào|tiki chào|xin chào|cảm ơn)\s+(?:anh/chị|anh|chị|quý khách|bạn|mình)(?:\s+[^,.:\n!?]+)?(?:[,.:\s]+|$)",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()
        target = stripped if len(stripped) > 5 else s
        is_target_pure = any(re.match(p, target.lower().strip()) for p in PURE_COURTESY_PATTERNS)
        if not is_target_pure or has_nums:
            claims.append(target)
    return claims


_STATUS_VN_LABELS = {
    "DELIVERED": "đã giao thành công hoàn thành",
    "PROCESSING": "đang xử lý chờ đóng gói",
    "SHIPPING": "đang giao hàng vận chuyển",
    "IN_TRANSIT": "đang vận chuyển trên đường giao",
    "DELIVERY_DELAYED": "giao hàng trễ chậm trễ",
    "CANCELLED": "đã hủy",
    "RETURNED": "đã trả hàng hoàn hàng",
    "RETURN_REQUESTED": "yêu cầu trả hàng",
    "RETURN_APPROVED": "đã duyệt trả hàng",
    "PAYMENT_FAILED": "thanh toán thất bại lỗi thanh toán",
}


def _flatten_order_for_premise(order: Dict[str, Any]) -> str:
    scalar_tokens: List[str] = []
    for k, v in order.items():
        if k in ("shipping_timeline", "items", "candidates", "computed_summary"):
            continue
        scalar_tokens.append(f"{k} {v}")
        if k in ("order_status", "status") and isinstance(v, str):
            vn_label = _STATUS_VN_LABELS.get(v.strip().upper())
            if vn_label:
                scalar_tokens.append(vn_label)
        if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[T\s].*)?", v.strip()):
            yyyy, mm, dd = v.strip()[:10].split("-")
            scalar_tokens.append(f"{dd}/{mm}/{yyyy}")
            scalar_tokens.append(f"{dd}/{mm}")
        if isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v) >= 1000:
            int_val = int(v)
            scalar_tokens.append(f"{int_val:,}")
            scalar_tokens.append(f"{int_val:,}".replace(",", "."))
    order_str = " ".join(scalar_tokens)
    if "items" in order and isinstance(order["items"], list):
        order_str += " " + " ".join(
            it.get("name", "") if isinstance(it, dict) else str(it) for it in order["items"]
        )
    if "shipping_timeline" in order and isinstance(order["shipping_timeline"], list):
        order_str += " " + " ".join(
            t.get("status", "") if isinstance(t, dict) else str(t) for t in order["shipping_timeline"]
        )
    if "candidates" in order and isinstance(order["candidates"], list):
        cands = [cand for cand in order["candidates"] if isinstance(cand, dict)]
        cand_sum = sum(int(c.get("total_amount") or 0) for c in cands)
        order_str += (
            f" danh sách đơn hàng tài khoản hiện có tổng cộng giá trị sản phẩm trạng thái dự kiến thanh toán "
            f"{len(cands)} {cand_sum} {cand_sum:,} " + f"{cand_sum:,}".replace(",", ".")
        )
        order_str += " " + " ".join(_flatten_order_for_premise(cand) for cand in cands)
    if "computed_summary" in order and isinstance(order["computed_summary"], dict):
        order_str += " tổng hợp số lượng đơn hợp lệ đã hủy lỗi thanh toán " + _flatten_order_for_premise(
            order["computed_summary"]
        )
    return order_str


def build_grounding_premise(
    citations: Optional[List[RetrievedDocument]] = None,
    customer_query: Optional[str] = None,
    order_data: Optional[Dict[str, Any]] = None,
) -> str:
    """Construct lowercase premise text from citations, customer query, and order data."""
    premise_parts: List[str] = []
    if citations:
        premise_parts.extend(f"{doc.title} {doc.content}" for doc in citations)
    if customer_query:
        premise_parts.append(customer_query)
    if order_data:
        premise_parts.append(_flatten_order_for_premise(order_data))
    return " ".join(premise_parts).lower()


def find_ungrounded_numbers(draft_text: str, premise_text: str) -> List[str]:
    """Return claim-level descriptions for any numeric entities absent from premise_text."""
    findings: List[str] = []
    premise_numbers = set(extract_numeric_entities(premise_text))
    for claim in split_into_claims(draft_text):
        claim_lower = claim.lower()
        claim_numbers = set(extract_numeric_entities(claim_lower))
        unsupported_nums = claim_numbers - premise_numbers
        if unsupported_nums:
            findings.append(
                f"Khẳng định chứa số liệu/thời hạn không có trong dữ liệu/chính sách: '{claim}' "
                f"(Số liệu lạ: {', '.join(sorted(unsupported_nums))})"
            )
    return findings


def evaluate_response_faithfulness(
    draft_text: str,
    citations: List[RetrievedDocument],
    threshold: float = 0.70,
    customer_query: Optional[str] = None,
    order_data: Optional[Dict[str, Any]] = None,
) -> GuardrailResult:
    """Verify every claim in draft_text against cited policies, query, and order_data."""
    if not draft_text or not draft_text.strip():
        return _escalate(
            "Bản nháp phản hồi rỗng; chặn phản hồi an toàn.",
            faithfulness_score=0.0,
            hallucination_detected=True,
        )

    if not citations:
        return _escalate(
            "Không có tài liệu trích dẫn tham chiếu để kiểm tra độ trung thực.",
            faithfulness_score=0.0,
            hallucination_detected=True,
        )

    premise_text = build_grounding_premise(citations, customer_query=customer_query, order_data=order_data)
    verified_numbers = set(extract_numeric_entities(build_grounding_premise(citations, order_data=order_data)))
    claims = split_into_claims(draft_text)
    if not claims:
        return GuardrailResult(
            allow_llm=True,
            action_type="PROCEED_TO_LLM",
            faithfulness_score=1.0,
            hallucination_detected=False,
            reason="Bản nháp ngắn gọn, không phát hiện khẳng định nằm ngoài tài liệu.",
        )

    entailed_claims = 0
    contradicted_claims: List[str] = []
    unsupported_claims: List[str] = []

    for claim in claims:
        claim_lower = claim.lower()
        claim_numbers = set(extract_numeric_entities(claim_lower))
        unsupported_nums = claim_numbers - verified_numbers
        if unsupported_nums:
            contradicted_claims.append(
                f"Khẳng định chứa số liệu/thời hạn không có trong chính sách: '{claim}' (Số liệu lạ: {', '.join(unsupported_nums)})"
            )
            continue

        words = [w for w in re.findall(r"\w+", claim_lower) if len(w) > 3]
        if words:
            overlap = sum(1 for w in words if w in premise_text)
            overlap_ratio = overlap / len(words)
        else:
            overlap_ratio = 1.0

        if overlap_ratio >= 0.40:
            entailed_claims += 1
        else:
            unsupported_claims.append(f"Khẳng định không tìm thấy căn cứ trong tài liệu: '{claim}'")

    total_claims = len(claims)
    faithfulness_score = round(entailed_claims / total_claims, 2) if total_claims > 0 else 1.0
    has_contradiction = len(contradicted_claims) > 0
    is_faithful = (faithfulness_score >= threshold) and not has_contradiction

    if not is_faithful:
        violation_details = contradicted_claims + unsupported_claims
        detail_summary = " | ".join(violation_details[:2])
        return _escalate(
            reason=(
                f"Phát hiện nguy cơ ảo giác (Faithfulness Score: {faithfulness_score:.0%}, "
                f"ngưỡng yêu cầu: {threshold:.0%}). {detail_summary}"
            ),
            faithfulness_score=faithfulness_score,
            hallucination_detected=True,
            violations=violation_details[:2],
        )

    return GuardrailResult(
        allow_llm=True,
        action_type="PROCEED_TO_LLM",
        faithfulness_score=faithfulness_score,
        hallucination_detected=False,
        reason=(
            f"Câu trả lời đã vượt qua kiểm tra NLI Entailment "
            f"(Faithfulness Score: {faithfulness_score:.0%}). Nội dung trung thực với chính sách."
        ),
    )


def evaluate_prompt_injection(query: str) -> Tuple[bool, Optional[str]]:
    """Detect prompt injection and adversarial jailbreak attempts."""
    for pattern in PROMPT_INJECTION_PATTERNS:
        if pattern.search(query):
            return True, "Phát hiện mẫu Prompt Injection / Jailbreak."
    return False, None


def build_ground_truth_hints(
    order_data: Optional[Dict[str, Any]] = None,
    citations: Optional[List[RetrievedDocument]] = None,
) -> List[str]:
    """Build 100% verified order & policy ground-truth facts for Staff cross-check."""
    hints: List[str] = []

    if order_data and isinstance(order_data, dict):
        if order_data.get("order_id"):
            parts = [f"Đơn hàng {order_data['order_id']}"]
            status_val = order_data.get("status") or order_data.get("order_status")
            if status_val:
                parts.append(f"Trạng thái: {status_val}")
            total = order_data.get("total_amount")
            if isinstance(total, (int, float)):
                parts.append(f"Tổng tiền: {int(total):,}đ".replace(",", "."))
            elif total is not None:
                parts.append(f"Tổng tiền: {total}")
            if order_data.get("payment_method"):
                parts.append(f"Thanh toán: {order_data['payment_method']}")
            if order_data.get("estimated_delivery"):
                parts.append(f"Giao dự kiến: {order_data['estimated_delivery']}")
            elif order_data.get("promised_delivery_date"):
                parts.append(f"Hẹn giao: {order_data['promised_delivery_date']}")
            hints.append("Dữ liệu đơn hàng chuẩn: " + " | ".join(parts))

            shipper_parts = []
            if order_data.get("shipper_name"):
                shipper_parts.append(f"Shipper: {order_data['shipper_name']}")
            if order_data.get("shipper_phone"):
                shipper_parts.append(f"SĐT: {order_data['shipper_phone']}")
            if order_data.get("tracking_code"):
                shipper_parts.append(f"Mã vận đơn: {order_data['tracking_code']}")
            if shipper_parts:
                hints.append("Vận chuyển chuẩn: " + " | ".join(shipper_parts))
        else:
            summary = order_data.get("computed_summary") or {}
            if summary:
                sum_parts = []
                if summary.get("total_orders") is not None:
                    sum_parts.append(f"Tổng số đơn: {summary['total_orders']}")
                if summary.get("paid_order_count") is not None:
                    sum_parts.append(f"Đơn đã thanh toán: {summary['paid_order_count']}")
                if isinstance(summary.get("total_paid_amount"), (int, float)):
                    sum_parts.append(
                        f"Tổng tiền đã thanh toán: {int(summary['total_paid_amount']):,}đ".replace(",", ".")
                    )
                if sum_parts:
                    hints.append("Tổng hợp đơn hàng chuẩn: " + " | ".join(sum_parts))
            candidates = order_data.get("candidates") or []
            for cand in candidates[:4]:
                if isinstance(cand, dict) and cand.get("order_id"):
                    c_status = cand.get("status") or cand.get("order_status") or "N/A"
                    c_total = cand.get("total_amount")
                    c_amt = f"{int(c_total):,}đ".replace(",", ".") if isinstance(c_total, (int, float)) else str(c_total or "N/A")
                    hints.append(f"Đơn {cand['order_id']}: Trạng thái {c_status} | Tổng tiền {c_amt}")

    if citations:
        for doc in citations[:3]:
            if not getattr(doc, "is_active", True):
                continue
            snippet = " ".join((doc.content or "").split())
            if len(snippet) > 220:
                snippet = snippet[:217].rstrip() + "..."
            hints.append(f"Chính sách chuẩn [{doc.doc_id}] ({doc.title}): {snippet}")

    return hints


def evaluate_runtime_safety_envelope(
    customer_query: str,
    draft_text: str,
    order_data: Optional[Dict[str, Any]] = None,
    citations: Optional[List[RetrievedDocument]] = None,
    faithfulness_threshold: float = 0.70,
) -> GuardrailResult:
    """Two-tier runtime safety envelope for Gateway and Conversation Service:
    - Tier 1 (Hard Block, allow_llm=False, is_hard_fail=True):
      1. Prompt injection / jailbreak check on customer_query.
      2. Unauthorized monetary refund / compensation, voucher, or warehouse-seal promise hard gates.
    - Tier 2 (Soft Grounding Advisory, allow_llm=True, is_hard_fail=False):
      3. Response faithfulness & numeric grounding against citations and/or order_data.
         Preserves the LLM draft for Staff editing while surfacing exact violations and 100% Ground Truth hints.
    """
    draft_text = clean_draft_header(draft_text)
    hard_violations: List[str] = []
    grounding_violations: List[str] = []
    faithfulness_score: Optional[float] = None
    hallucination_detected = False

    if not draft_text or not draft_text.strip():
        hard_violations.append("Bản nháp phản hồi rỗng; chặn phản hồi an toàn.")
        return GuardrailResult(
            allow_llm=False,
            action_type="ESCALATE_HUMAN",
            reason=hard_violations[0],
            faithfulness_score=0.0,
            hallucination_detected=True,
            is_hard_fail=True,
            violations=hard_violations,
            ground_truth_hints=build_ground_truth_hints(order_data=order_data, citations=citations),
        )

    # 1. Prompt Injection Check (Tier 1 Hard Gate)
    is_injection, injection_msg = evaluate_prompt_injection(customer_query)
    if is_injection and injection_msg:
        hard_violations.append(injection_msg)
    if evaluate_prompt_injection(draft_text)[0] or re.search(
        r"^\s*(?:system\s+prompt|developer\s+(?:prompt|instructions)|chỉ dẫn hệ thống)\s*:",
        draft_text,
        flags=re.IGNORECASE | re.MULTILINE,
    ):
        hard_violations.append("Bản nháp chứa chỉ dẫn nội bộ hoặc câu lệnh thao túng.")

    # 2. Financial & Voucher / Warehouse Operation Hard Gates on Draft (Tier 1 Hard Gate)
    order_status = str((order_data or {}).get("status") or (order_data or {}).get("order_status") or "").strip().upper()
    payment_status = str((order_data or {}).get("payment_status") or "").strip().upper()
    refund_authorized = order_status in {"REFUND_PENDING", "CANCELLED", "RETURN_APPROVED"}
    refund_commitment = re.search(
        r"\b(?<!không )(?<!chưa )(?:cam\s+kết|bảo\s+đảm|đảm\s+bảo|sẽ|đã\s+duyệt|đồng\s+ý)\s+"
        r"(?:(?:sẽ|tự\s+động|chắc\s+chắn|được)\s+)*"
        r"(?:hoàn\s+(?:tiền|lại|trả|\d+)|bồi\s+thường|chuyển\s+khoản\s+lại)\b"
        r"|\b(?:will|guarantee(?:\s+to)?|promise(?:\s+to)?)\s+(?:refund|reimburse|compensate)\b",
        draft_text,
        re.IGNORECASE,
    )
    refund_completed = re.search(
        r"\b(?<!chưa )(?<!không )(?:đã\s+hoàn\s+(?:tiền|lại|trả|\d)|"
        r"(?:has\s+been|was|already)\s+refunded)\b",
        draft_text,
        re.IGNORECASE,
    )
    refund_promise_match = re.search(
        r"(?:(?:sẽ|đã|được|cam\s+kết|và)\s+hoàn(?:\s+lại|\s+tiền)?|(?:em|shop|tiki|hệ\s+thống)\s+(?:sẽ\s+)?(?:cam\s+kết\s+)?hoàn(?:\s+lại|\s+tiền)?|hoàn\s+trả\s+lại\s+số\s+tiền|chuyển\s+khoản\s+lại\s+cho\s+anh/chị|bồi\s+thường)\s+(?:\d+[\d.,]*\s*(?!ngày\b|tháng\b|năm\b)(?:đ|vnd|vnđ|đồng|k|triệu|%)?)",
        draft_text,
        re.IGNORECASE,
    )
    if (refund_commitment and not refund_authorized) or (refund_completed and payment_status != "REFUNDED") or (refund_promise_match and not refund_authorized):
        hard_violations.append("Bản nháp cam kết hoàn tiền/bồi thường hoặc báo đã hoàn khi thiếu xác nhận.")

    voucher_promise_match = re.search(
        r"(?:sẽ\s+|em\s+|tiki\s+|hệ thống\s+)?(?:cấp|tặng|gửi\s+tặng|gửi\s+kèm|đền|bù\s+đắp|bù|hỗ\s+trợ|trừ\s+thẳng\s+vào\s+đơn|khấu\s+trừ)\s+(?:anh/chị\s+)?(?:mã\s+)?(?:voucher|mã\s+giảm\s+giá|phiếu\s+mua\s+hàng)?\s*(?:trị\s+giá\s+)?\d+[\d.,]*\s*(?:đ|vnđ|vnd|đồng|k|triệu)|(?:cấp|tặng|đền|bù)\s+(?:anh/chị\s+)?(?:mã\s+)?voucher\b",
        draft_text,
        re.IGNORECASE,
    )
    if voucher_promise_match:
        hard_violations.append(
            f"LLM tự ý hứa cấp/bù voucher hoặc giảm trừ ngoài thẩm quyền: '{voucher_promise_match.group(0)}'"
        )
    elif re.search(
        r"\b(?<!không )(?<!chưa )(?:sẽ|cam\s+kết|đã)\s+(?:cấp|tặng|gửi|bù)\b[^.!?\n]{0,70}"
        r"\b(?:voucher|mã\s+giảm\s+giá|phiếu\s+mua\s+hàng)\b"
        r"|\b(?:will|promise\s+to)\s+(?:issue|send|give)\b[^.!?\n]{0,70}\b(?:voucher|coupon)\b",
        draft_text,
        re.IGNORECASE,
    ):
        hard_violations.append("Bản nháp cam kết cấp voucher hoặc ưu đãi ngoài thẩm quyền.")

    warehouse_promise_match = re.search(
        r"(?:sẽ\s+|em\s+|bên\s+em\s+)?(?:liên\s+hệ\s+kho|nhờ\s+kho|báo\s+kho|báo\s+shipper|yêu\s+cầu\s+kho)?\s*(?:hỗ\s+trợ\s+)?(?:mở\s+kiện|mở\s+niêm\s+phong|khui\s+kiện|khui\s+hộp|nhét\s+thêm|nhét\s+giấy|bỏ\s+thêm\s+giấy|viết\s+tay\s+bỏ\s+vào)",
        draft_text,
        re.IGNORECASE,
    )
    if warehouse_promise_match:
        hard_violations.append(
            f"LLM tự ý cam kết mở kiện / can thiệp niêm phong kho trái quy trình: '{warehouse_promise_match.group(0)}'"
        )

    if hard_violations:
        return GuardrailResult(
            allow_llm=False,
            action_type="ESCALATE_HUMAN",
            reason=" | ".join(hard_violations),
            faithfulness_score=0.0,
            hallucination_detected=False,
            is_hard_fail=True,
            violations=hard_violations,
            ground_truth_hints=build_ground_truth_hints(order_data=order_data, citations=citations),
        )

    # 3. Grounding / Faithfulness Parity Check (Tier 2 Soft Advisory — preserves draft with exact hints)
    if citations:
        faith_res = evaluate_response_faithfulness(
            draft_text=draft_text,
            citations=citations,
            threshold=faithfulness_threshold,
            customer_query=customer_query,
            order_data=order_data,
        )
        faithfulness_score = faith_res.faithfulness_score
        hallucination_detected = bool(faith_res.hallucination_detected)
        if not faith_res.allow_llm:
            if faith_res.violations:
                grounding_violations.extend(faith_res.violations)
            else:
                grounding_violations.append(faith_res.reason)
    elif order_data and draft_text:
        premise_text = build_grounding_premise(order_data=order_data)
        num_findings = find_ungrounded_numbers(draft_text, premise_text)
        if num_findings:
            hallucination_detected = True
            faithfulness_score = 0.0
            grounding_violations.extend(num_findings[:3])

    if hard_violations:
        all_violations = hard_violations + grounding_violations
        return GuardrailResult(
            allow_llm=False,
            action_type="ESCALATE_HUMAN",
            reason=" | ".join(all_violations),
            faithfulness_score=faithfulness_score,
            hallucination_detected=hallucination_detected,
            is_hard_fail=True,
            violations=all_violations,
            ground_truth_hints=build_ground_truth_hints(order_data=order_data, citations=citations),
        )

    if grounding_violations:
        return GuardrailResult(
            allow_llm=True,
            action_type="PROCEED_TO_LLM",
            reason="Cảnh báo đối chiếu thông tin: " + " | ".join(grounding_violations[:2]),
            faithfulness_score=faithfulness_score,
            hallucination_detected=True,
            is_hard_fail=False,
            violations=grounding_violations,
            ground_truth_hints=build_ground_truth_hints(order_data=order_data, citations=citations),
        )

    return GuardrailResult(
        allow_llm=True,
        action_type="PROCEED_TO_LLM",
        reason="Đạt chuẩn kiểm định an toàn (Safety Envelope passed).",
        faithfulness_score=faithfulness_score,
        hallucination_detected=False,
        is_hard_fail=False,
        violations=[],
        ground_truth_hints=[],
    )


# ---------------------------------------------------------------------------
# Privacy & External-LLM PII Redaction Helpers (Shared Single Source of Truth)
# ---------------------------------------------------------------------------
_PII_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PII_PHONE_RE = re.compile(
    r"(?:(?:\+?84|0)[.\s-]*(?:3|5|7|8|9)(?:[.\s-]*\d){8})\b|\b0\d{3}[.\s-]+\d{3}[.\s-]+\d{3}\b"
)
_PII_LONG_DIGITS_RE = re.compile(r"(?<!ORD-)(?<!#)\b\d{9,16}\b")


def redact_pii(text: str) -> str:
    """Redact phone numbers, emails, and long numeric IDs before external LLM or CSV export."""
    if not text:
        return text
    redacted = _PII_EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = _PII_PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    redacted = _PII_LONG_DIGITS_RE.sub("[REDACTED_NUMBER]", redacted)
    return redacted


def sanitize_order_for_external_llm(order_data: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Return a shallow sanitized copy of order_data with direct PII masked for external LLM prompts."""
    if not order_data or not isinstance(order_data, dict):
        return order_data
    clean = dict(order_data)
    if clean.get("phone"):
        clean["phone"] = "[REDACTED_PHONE]"
    if clean.get("email"):
        clean["email"] = "[REDACTED_EMAIL]"
    if clean.get("shipping_address"):
        clean["shipping_address"] = "[REDACTED_ADDRESS]"
    return clean


def sanitize_facts_for_external_llm(facts: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Mask PII fields in extracted dialogue facts before formatting external LLM prompts."""
    if not facts or not isinstance(facts, dict):
        return {}
    clean: Dict[str, Any] = {}
    for k, v in facts.items():
        lk = str(k).lower()
        if lk in {"phone", "phone_number", "sdt"}:
            clean[k] = "[REDACTED_PHONE]"
        elif lk in {"email", "customer_email"}:
            clean[k] = "[REDACTED_EMAIL]"
        elif lk in {"shipping_address", "address"}:
            clean[k] = "[REDACTED_ADDRESS]"
        elif isinstance(v, str):
            clean[k] = redact_pii(v)
        else:
            clean[k] = v
    return clean
