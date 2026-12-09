# Kiểm thử Hệ thống — Trục TESTING (Verification)

> **Đặc tả đầy đủ:** [00 — Đặc tả Kiểm thử theo Cây Thành phần Service & Luồng](./00-service-and-flow-testing-overview.md)
> **Tài liệu song hành:** [Trục EVALUATION](../evaluation/README.md) · [Verification Engineering Baseline v1](../development/verification.md)

## Cấu trúc 7 Mục trên Giao diện Testing

1. `gateway` (`:8000`) — `routers & schemas`, `guardrails`, `clients & circuit_breaker` + `gw.flow`
2. `conversation_service` (`:8006`) — `input_pipeline`, `dialogue_state`, `memory`, `policies` + `conv.flow`
3. `intent_service` (`:8005`) — `text_prep`, `classifiers`, `behavioral_checks (MFT/INV/DIR)` + `int.flow`
4. `rag_service` (`:8002`) — `ingestion & indexer`, `retriever & generator` + `rag.flow`
5. `document_service` (`:8004`) — `extraction`, `lifecycle & router` + `doc.flow`
6. `telemetry_service` (`:8003`) — `database & cache`, `repository & metrics` + `tel.flow`
7. `Luồng Toàn Hệ thống` (`sys:all`) — 6 tuyến liên kết giữa Frontend, 6 Microservices và External LLM
