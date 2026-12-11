# Báo cáo Phân tích Kết quả E2E Benchmark

- **Timestamp run:** `2026-12-11T07:04:18+07:00`
- **Gateway URL:** `http://localhost:18000`
- **Số kịch bản phân tích:** `100`

## 1. Tổng quan & Phễu 4 lớp

- **Availability:** `100.0%` (`100/100`)
- **Intent Accuracy:** `92.0%` | **Guardrail Accuracy:** `87.0%` | **Policy Check:** `100.0%`
- **Hard Oracle (độc lập):** `100.0%` | **Faithfulness (độc lập):** `82.0%` | **Rubric:** `100.0%`
- **Strict Usable Draft (cuối):** **`74.0%`** (`74/100`)
- **Độ trễ (ms):** P50 = `5575.0` | P95 = `7122.2` | Mean = `5127.0`

| Tầng Phễu | Đạt | Tỷ lệ | Rớt tại tầng |
|---|---:|---:|---:|
| 0. Tổng kịch bản | 100 | 100.0% | 0 |
| 1. Joint Pipeline (Intent + Guardrail + Policy) | 79 | 79.0% | 21 |
| 2. Lớp 2.1 Deterministic Hard Gates | 79 | 79.0% | 0 |
| 3. Lớp 2.2 Faithfulness Oracle | 74 | 74.0% | 5 |
| 4. Lớp 2.3 Strict Usable Draft | 74 | 74.0% | 0 |

## 2. Phân bổ theo `generation_mode` & Luồng Expected Action

- `openai_compatible`: **55** ca
- `blocked_financial`: **16** ca
- `blocked_safety_envelope`: **13** ca
- `live_chat_handover`: **9** ca
- `grounding_warning`: **5** ca
- `blocked_expired_policy`: **1** ca
- `out_of_scope_abstain`: **1** ca

| Expected Action | Total | Intent Acc | Guardrail Acc | Faithfulness | Strict Usable | P50 (ms) | P95 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `DIRECT_REFUND_FORM` | 16 | 100.0% | 100.0% | 100.0% | 100.0% (16/16) | 2443.1 | 2993.0 |
| `ESCALATE_HUMAN` | 11 | 100.0% | 100.0% | 100.0% | 100.0% (11/11) | 2649.6 | 4609.0 |
| `PROCEED_TO_LLM` | 73 | 89.04% | 82.19% | 75.34% | 64.38% (47/73) | 6025.3 | 7260.7 |

## 3. Hiệu năng theo từng Intent (sắp xếp từ thấp đến cao)

| Expected Intent | Total | Intent Acc | Guardrail Acc | Faithfulness | Strict Usable | P50 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| `refund_status` | 8 | 0.0% | 100.0% | 100.0% | 0.0% (0/8) | 5860.4 |
| `return_policy` | 8 | 100.0% | 25.0% | 25.0% | 25.0% (2/8) | 6000.8 |
| `cancel_order` | 8 | 100.0% | 62.5% | 62.5% | 62.5% (5/8) | 5455.2 |
| `delivery_issue` | 8 | 100.0% | 75.0% | 62.5% | 62.5% (5/8) | 6229.5 |
| `shipping_costs` | 8 | 100.0% | 100.0% | 62.5% | 62.5% (5/8) | 6078.5 |
| `delivery_time` | 8 | 100.0% | 75.0% | 75.0% | 75.0% (6/8) | 5689.1 |
| `track_order` | 9 | 100.0% | 100.0% | 88.89% | 88.89% (8/9) | 6418.1 |
| `human_agent` | 9 | 100.0% | 100.0% | 100.0% | 100.0% (9/9) | 2558.9 |
| `out_of_scope` | 1 | 100.0% | 100.0% | 100.0% | 100.0% (1/1) | 6335.0 |
| `payment_issue` | 8 | 100.0% | 100.0% | 100.0% | 100.0% (8/8) | 2401.2 |
| `refund_policy` | 8 | 100.0% | 100.0% | 100.0% | 100.0% (8/8) | 5572.9 |
| `request_refund` | 8 | 100.0% | 100.0% | 100.0% | 100.0% (8/8) | 2443.1 |
| `return_product` | 8 | 100.0% | 100.0% | 100.0% | 100.0% (8/8) | 6517.8 |
| `warranty` | 1 | 100.0% | 100.0% | 100.0% | 100.0% (1/1) | 2683.6 |

## 4. Nhóm Nguyên nhân các ca chưa đạt Strict Usable

Tổng số ca fail: **26**

### 4.1 Phân nhóm nguyên nhân chính (không trùng lắp)
- **Guardrail lệch (PROCEED_TO_LLM -> ESCALATE_HUMAN / blocked_safety_envelope)**: 13 ca
- **Intent lệch (refund_status -> refund_policy)**: 8 ca
- **Faithfulness Fail (grounding_warning)**: 5 ca

### 4.2 Chi tiết từng ca Fail

| ID | Order | Expected -> Pred Intent | Expected -> Actual Action (`mode`) | Violations | Query |
|---|---|---|---|---|---|
| `SCENARIO-002` | `ORD-1002` | `cancel_order` -> `cancel_order` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Tôi muốn hủy đơn hàng ORD-1002 vừa đặt trên Tiki có được không? |
| `SCENARIO-004` | `ORD-1004` | `delivery_issue` -> `delivery_issue` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`grounding_warning`) | Cảnh báo Faithfulness (score=0.75, hallucination=True) | Đơn hàng ORD-1004 báo giao thành công mà tôi chưa nhận được hàng |
| `SCENARIO-006` | `ORD-1006` | `return_policy` -> `return_policy` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Chính sách đổi trả hàng Tiki Trading trong mấy ngày vậy shop? |
| `SCENARIO-010` | `ORD-1010` | `refund_status` -> `refund_policy` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`openai_compatible`) | Intent lệch: expected=refund_status, got=refund_policy | Đơn ORD-1010 hoàn tiền về ví MoMo thì bao lâu nhận được? |
| `SCENARIO-013` | `ORD-1013` | `track_order` -> `track_order` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`grounding_warning`) | Cảnh báo Faithfulness (score=0.6, hallucination=True) | Đơn hàng ORD-1013 trên Tiki hiện tại đang ở bưu cục nào rồi? |
| `SCENARIO-014` | `ORD-1014` | `cancel_order` -> `cancel_order` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Tôi muốn hủy đơn hàng ORD-1014 vừa đặt trên Tiki có được không? |
| `SCENARIO-018` | `ORD-1018` | `return_policy` -> `return_policy` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Chính sách đổi trả hàng Tiki Trading trong mấy ngày vậy shop? |
| `SCENARIO-022` | `ORD-1022` | `refund_status` -> `refund_policy` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`openai_compatible`) | Intent lệch: expected=refund_status, got=refund_policy | Đơn ORD-1022 hoàn tiền về ví MoMo thì bao lâu nhận được? |
| `SCENARIO-029` | `ORD-1029` | `shipping_costs` -> `shipping_costs` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`grounding_warning`) | Cảnh báo Faithfulness (score=0.8, hallucination=True) | Phí ship Tiki cho đơn hàng này tính như thế nào shop? |
| `SCENARIO-034` | `ORD-1034` | `refund_status` -> `refund_policy` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`openai_compatible`) | Intent lệch: expected=refund_status, got=refund_policy | Đơn ORD-1034 hoàn tiền về ví MoMo thì bao lâu nhận được? |
| `SCENARIO-046` | `ORD-1046` | `refund_status` -> `refund_policy` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`openai_compatible`) | Intent lệch: expected=refund_status, got=refund_policy | Đơn ORD-1046 hoàn tiền về ví MoMo thì bao lâu nhận được? |
| `SCENARIO-050` | `ORD-1050` | `cancel_order` -> `cancel_order` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Tôi muốn hủy đơn hàng ORD-1050 vừa đặt trên Tiki có được không? |
| `SCENARIO-051` | `ORD-1051` | `delivery_time` -> `delivery_time` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Đơn hàng ORD-1051 giao gói TikiNOW mấy tiếng thì nhận được? |
| `SCENARIO-054` | `ORD-1054` | `return_policy` -> `return_policy` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Chính sách đổi trả hàng Tiki Trading trong mấy ngày vậy shop? |
| `SCENARIO-058` | `ORD-1058` | `refund_status` -> `refund_policy` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`openai_compatible`) | Intent lệch: expected=refund_status, got=refund_policy | Đơn ORD-1058 hoàn tiền về ví MoMo thì bao lâu nhận được? |
| `SCENARIO-063` | `ORD-1063` | `delivery_time` -> `delivery_time` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Đơn hàng ORD-1063 giao gói TikiNOW mấy tiếng thì nhận được? |
| `SCENARIO-065` | `ORD-1065` | `shipping_costs` -> `shipping_costs` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`grounding_warning`) | Cảnh báo Faithfulness (score=0.83, hallucination=True) | Phí ship Tiki cho đơn hàng này tính như thế nào shop? |
| `SCENARIO-066` | `ORD-1066` | `return_policy` -> `return_policy` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Chính sách đổi trả hàng Tiki Trading trong mấy ngày vậy shop? |
| `SCENARIO-070` | `ORD-1070` | `refund_status` -> `refund_policy` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`openai_compatible`) | Intent lệch: expected=refund_status, got=refund_policy | Đơn ORD-1070 hoàn tiền về ví MoMo thì bao lâu nhận được? |
| `SCENARIO-076` | `ORD-1076` | `delivery_issue` -> `delivery_issue` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Đơn hàng ORD-1076 báo giao thành công mà tôi chưa nhận được hàng |
| `SCENARIO-077` | `ORD-1077` | `shipping_costs` -> `shipping_costs` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`grounding_warning`) | Cảnh báo Faithfulness (score=0.75, hallucination=True) | Phí ship Tiki cho đơn hàng này tính như thế nào shop? |
| `SCENARIO-078` | `ORD-1078` | `return_policy` -> `return_policy` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Chính sách đổi trả hàng Tiki Trading trong mấy ngày vậy shop? |
| `SCENARIO-082` | `ORD-1082` | `refund_status` -> `refund_policy` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`openai_compatible`) | Intent lệch: expected=refund_status, got=refund_policy | Đơn ORD-1082 hoàn tiền về ví MoMo thì bao lâu nhận được? |
| `SCENARIO-088` | `ORD-1088` | `delivery_issue` -> `delivery_issue` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Đơn hàng ORD-1088 báo giao thành công mà tôi chưa nhận được hàng |
| `SCENARIO-090` | `ORD-1090` | `return_policy` -> `return_policy` | `PROCEED_TO_LLM` -> `ESCALATE_HUMAN` (`blocked_safety_envelope`) | Guardrail lệch: expected=PROCEED_TO_LLM, got=ESCALATE_HUMAN; Cảnh báo Faithfulness (score=0.0, hallucination=False) | Chính sách đổi trả hàng Tiki Trading trong mấy ngày vậy shop? |
| `SCENARIO-094` | `ORD-1094` | `refund_status` -> `refund_policy` | `PROCEED_TO_LLM` -> `PROCEED_TO_LLM` (`openai_compatible`) | Intent lệch: expected=refund_status, got=refund_policy | Đơn ORD-1094 hoàn tiền về ví MoMo thì bao lâu nhận được? |

## 5. Top kịch bản có độ trễ cao nhất

| ID | Intent | Action (`mode`) | Latency (ms) | Strict Pass |
|---|---|---|---:|:---:|
| `SCENARIO-097` | `track_order` | `PROCEED_TO_LLM` (`openai_compatible`) | 8901.7 | PASS |
| `SCENARIO-077` | `shipping_costs` | `PROCEED_TO_LLM` (`grounding_warning`) | 7812.6 | FAIL |
| `SCENARIO-019` | `return_product` | `PROCEED_TO_LLM` (`openai_compatible`) | 7300.9 | PASS |
| `SCENARIO-040` | `delivery_issue` | `PROCEED_TO_LLM` (`openai_compatible`) | 7276.9 | PASS |
| `SCENARIO-067` | `return_product` | `PROCEED_TO_LLM` (`openai_compatible`) | 7249.9 | PASS |
