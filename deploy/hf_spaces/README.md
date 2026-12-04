---
title: E-Commerce Support Copilot API
emoji: 🛡️
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# E-Commerce Support Copilot — Backend Space Thống nhất

Docker Space vận hành kiến trúc 6-service FastAPI phía sau API Gateway (`:7860`):

- `GET /health` — Trạng thái Gateway & Circuit Breaker
- `GET /docs` — Giao diện OpenAPI / Swagger UI
- `POST /api/v1/copilot/query` & `POST /api/v1/copilot/query_stream` — Copilot hỗ trợ CSKH đa lượt & SSE streaming
- `POST /api/v1/copilot/fast_ack` — Endpoint trả câu đệm độ trễ thấp
- `POST /api/v1/copilot/testing/run` — Trình chạy kiểm chứng QA tích hợp trong ứng dụng
