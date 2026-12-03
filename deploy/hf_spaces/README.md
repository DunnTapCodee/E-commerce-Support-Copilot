---
title: E-Commerce Support Copilot API
emoji: 🛡️
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# E-Commerce Support Copilot — Unified Backend Space

Docker Space hosting the 6-service FastAPI architecture behind the API Gateway (`:7860`):

- `GET /health` — Gateway & Circuit Breaker status
- `GET /docs` — OpenAPI / Swagger UI
- `POST /api/v1/copilot/query` & `POST /api/v1/copilot/query_stream` — Multi-turn customer support copilot & SSE streaming
- `POST /api/v1/copilot/fast_ack` — Low-latency acknowledgement endpoint
- `POST /api/v1/copilot/testing/run` — In-app QA verification runner
