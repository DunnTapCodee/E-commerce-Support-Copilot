# E-commerce Support Copilot

Hệ thống AI Copilot hỗ trợ chăm sóc khách hàng (CSKH) thương mại điện tử: React/Vite SPA (`frontend/`, UI chính thức theo `ADR-001`), legacy Streamlit Workbench (`services/ui_service/`), API Gateway, Intent Classification (Phân loại ý định song ngữ), RAG Policy Retrieval & Drafting (Truy xuất chính sách & soạn thảo nháp), Quản lý vòng đời chính sách và SQLite Audit Telemetry.

> [!TIP]
> **Thành viên mới trong nhóm?** Đọc ngay [**Hướng dẫn Đọc & Hiểu Toàn Bộ Dự Án (Lộ trình 5 chặng ~20 phút)**](docs/TEAM_GUIDE.md) — giải thích bản chất từng service, luồng chạy thực tế, Testing/Evaluation, Continual Learning CSV và kịch bản demo thuyết trình mà không cần đọc code sâu.

---

## 🚀 Hướng dẫn khởi chạy nhanh (Quick Start)

Dự án đã được đóng gói toàn bộ vào Docker Compose. Người mới clone repo về **chỉ cần chạy 1 lệnh duy nhất**:

### Cách 1: Sử dụng Docker Compose trực tiếp
```bash
# 1. Tạo file cấu hình môi trường từ template (nếu chưa có)
cp .env.example .env

# 2. Khởi chạy toàn bộ hệ thống
docker compose up -d --build
```

### Cách 2: Chạy script tự động (Tự tạo .env và build container)
- **Trên Windows:** Click đúp vào file `start.bat` (hoặc mở PowerShell gõ `.\start.bat`).
- **Trên Linux / macOS:** Chạy file `bash start.sh`.

---

## 🌐 Các cổng truy cập sau khi khởi chạy

Sau khi khởi chạy hệ thống, truy cập các địa chỉ sau trên trình duyệt:
- **Giao diện chính React/Vite SPA (`frontend/`, chạy dev server qua `npm run dev`):** [http://localhost:5173](http://localhost:5173)
- **Legacy CSKH Streamlit Workbench UI (Docker Compose):** [http://localhost:8501](http://localhost:8501)
- **API Gateway (Swagger UI):** [http://localhost:8000/docs](http://localhost:8000/docs)
- **Knowledge / Document Management Service:** [http://localhost:18004/docs](http://localhost:18004/docs)
- **RAG & Policy Service:** [http://localhost:18002/docs](http://localhost:18002/docs)
- **Intent Service:** [http://localhost:18005/docs](http://localhost:18005/docs)
- **Conversation Service:** [http://localhost:18006/docs](http://localhost:18006/docs)
- **Telemetry Service:** [http://localhost:18003/docs](http://localhost:18003/docs)

> [!NOTE]
> Để sử dụng đầy đủ các tính năng sinh phản hồi với LLM, bạn chỉ cần mở file `.env` và điền API Key tương ứng (`OPENAI_API_KEY` hoặc `GEMINI_API_KEY`). Mô hình phân loại ý định (Intent) và truy xuất chính sách (RAG BM25) cùng cơ sở dữ liệu SQLite đã được tích hợp sẵn sàng để chạy offline ngay lập tức!

---

Module 1 NLU implementation and commands: [README_MODULE1.md](services/intent_service/README_MODULE1.md). The one-run Kaggle notebook is `kaggle/kernels/k00-end-to-end-nlu/k00_end_to_end_nlu.ipynb`.
New NLU artifacts must be trained and deployed before the intent API becomes healthy.
The source-only Module 1 update includes no measured model results.

To install service dependencies and launch locally, run `./run.sh`. The script creates `.venv` if needed. Module 1 training is separate; until its artifacts are installed, the intent service reports `degraded`. See [its runbook](services/intent_service/README_MODULE1.md).
For Docker, populate `artifacts/models/intent/`, configure `.env` from
`.env.example`, and follow the calibrated deployment commands in the Module 1 guide.

The SQLite database `copilot_telemetry.sqlite3` is created beside the source on first run. Keep it local; it contains customer query text for this demo.
The UI produces drafts for human review. Approve/Edit actions record an audit entry; they do not send a customer message or execute financial transactions. Orders and policy data in this repository are demonstration data.

## Module 2: Retrieval experiments

The retrieval benchmark compares the existing TF-IDF + cosine baseline, BM25, dense embeddings, BM25+dense RRF, and RRF with cross-encoder reranking. It uses `data/retrieval_eval.json`, a manually labeled Vietnamese query set covering active policies (historically 47 active policies at benchmark authoring time; `data/knowledge_base/policies.json` currently stores 52 total / 49 active policies). Inactive policies are filtered before ranking, and tags are excluded by default (tested as an ablation).

Install the optional experiment dependencies and run the benchmark from the repository root:

```powershell
python -m pip install -r requirements-retrieval-experiments.txt
python scripts/benchmark_retrieval.py
```

The first dense run downloads the model. Defaults use `keepitreal/vietnamese-sbert` and `BAAI/bge-reranker-base`; pass `--dense-model BAAI/bge-m3` to compare BGE-M3. Dense query latency includes query embedding; reranked latency also includes candidate scoring. The report records index/model setup separately and writes results to `reports/module2_retrieval_benchmark.json`. The target is p95 query latency below 15 ms. FAISS `IndexFlatIP` is used when its Python wheel is available; otherwise the exact NumPy cosine implementation is used, which is sufficient for this ~49-active-policy corpus.

Use `--methods tfidf,bm25` for a quick sparse-only run, or add `--include-tags` to repeat all selected methods with policy tags included.

### Selecting retrieval in the RAG service

The RAG API now uses BM25 by default. Choose a runtime method with `RETRIEVAL_METHOD=tfidf|bm25|dense|hybrid|reranked`; `/health` reports the active method. TF-IDF remains the lightweight legacy option. The `dense` method uses the embedding model, `hybrid` fuses BM25 and dense rankings with RRF, and `reranked` adds the cross-encoder over the hybrid candidates. Model IDs and the CPU/GPU device can be set with `DENSE_EMBEDDING_MODEL`, `RERANKER_MODEL`, and `RETRIEVAL_DEVICE`.

BM25 is installed with the RAG service. Dense, hybrid, and reranked modes need the optional model packages. For Docker, set `INSTALL_RAG_MODEL_DEPS=true` when building, then choose `RETRIEVAL_METHOD` in the environment and rebuild the RAG image. The first start downloads model weights into the persistent `rag_model_cache` volume. For local Python runs, install `requirements-retrieval-experiments.txt` first. A model package or model-loading error fails service startup with a clear error instead of silently changing retrieval methods.

The current CPU benchmark has BM25 p95 latency below 1 ms, while dense and reranked modes exceed the product target of 15 ms. This is why BM25 is the runtime default; the model-based modes are available for experiments or deployment on a measured accelerator. The existing gateway intent and policy guardrails remain in place, including escalation when the intent is out of scope or no usable policy citations are returned. Retrieval scores are method-specific and must not be compared as if they shared one scale.
