# Hướng dẫn Triển khai Miễn phí & Đóng gói Container (CMU MLIP Ch. 10, 12, 13, 24)

Tài liệu này mô tả kiến trúc triển khai **chi phí `\$0`** của hệ thống **E-commerce Support Copilot** theo hai chế độ tương thích hoàn toàn:
1. **Cloud Production Free (`Vercel` + `Hugging Face Spaces Docker`)**: Online 24/7, không cần thẻ tín dụng, 16 GB RAM cho Backend.
2. **Full-Stack Reproducible Local (`Docker Compose`)**: 1 lệnh khởi chạy đủ cả React SPA (`frontend_spa`) lẫn 6 FastAPI microservices + legacy Streamlit.

---

## 1. Kiến trúc Triển khai Cloud Miễn phí

```mermaid
flowchart LR
    User["Khách hàng / Nhân viên CSKH"] -->|"HTTPS SPA (/ , /customer, /staff)"| Vercel["Vercel Edge CDN<br/>React/Vite SPA (frontend/vercel.json)"]
    Vercel -->|"HTTPS REST + SSE (/api/v1/copilot/*)"| HF["Hugging Face Docker Space (:7860)<br/>deploy/hf_spaces/start_hf.py"]

    subgraph HF_Container["Unified Backend Container (2 vCPU, 16 GB RAM, uid=1000)"]
        GW["API Gateway (:7860)<br/>Circuit Breaker + Guardrails"]
        CS["Conversation (:8006)"]
        IS["Intent (:8005)"]
        RS["RAG BM25 (:8002)"]
        DS["Document (:8004)"]
        TS["Telemetry (:8003)"]
        TMP[("/tmp/copilot_storage/*.sqlite3")]

        GW --> CS & DS & TS
        CS --> IS & RS & TS
        DS --> RS
        CS & TS --> TMP
    end

    IS & RS & DS & CS -.->|"TLS-verified HTTPS (ADR-004)"| LLM["External LLM Provider (CKEY.VN)"]
```

### Tại sao tách Vercel + HF Spaces?
- **Vercel Free** phục vụ tĩnh React/Vite (`dist/`) siêu nhanh qua CDN và giữ nguyên định tuyến client-side cho `/customer`, `/staff` nhờ [vercel.json](../../frontend/vercel.json).
- **Direct CORS HTTPS + SSE** qua biến build `VITE_API_BASE_URL` trong [api-client.ts](../../frontend/src/lib/api-client.ts) giúp luồng streaming `/query_stream` nối thẳng tới Gateway `:7860`, không bị giới hạn timeout 10s–60s của Serverless Proxy.
- **Hugging Face Docker Space Free (16 GB RAM)** tránh hoàn toàn lỗi thiếu RAM (512 MB) và cold-start dây chuyền khi chạy 6 microservices. Supervisor [start_hf.py](../../deploy/hf_spaces/start_hf.py) tự giám sát `/health` và khởi động lại worker con nếu bị crash.

---

## 2. Cấu hình Biến môi trường & Secrets (Không lưu giá trị bí mật vào Git)

### A. Hugging Face Space -> *Settings -> Variables and secrets*
| Tên biến | Bắt buộc | Giá trị khuyến nghị | Ghi chú |
| :--- | :---: | :--- | :--- |
| `LLM_PROVIDER` | Có | `openai_compatible` | Theo `ADR-002` |
| `OPENAI_BASE_URL` | Có | `https://api.xah.io/v1` | Endpoint LLM chính |
| `OPENAI_MODEL` | Có | `vantoanbk57/deepseek-v4.1-flash` | Model mặc định |
| `OPENAI_API_KEY` | Có (Secret) | *(lấy từ `.env` cá nhân)* | Key chính |
| `OPENAI_API_KEY_BACKUP` | Khuyến nghị (Secret) | *(key dự phòng)* | Tự động failover khi `401/402/429/5xx` |
| `OPENAI_API_KEYS` | Tùy chọn (Secret) | `key1,key2` | Danh sách key xoay vòng |
| `INTENT_BACKEND` | Có | `llm` | `llm` / `hybrid` / `ml` |
| `RETRIEVAL_METHOD` | Có | `bm25` | `< 1 ms` CPU, không cần GPU |

### B. Vercel Project -> *Settings -> Environment Variables*
| Tên biến | Giá trị | Ghi chú |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `https://<ten-space>.hf.space` | Không có dấu `/` ở cuối |

---

## 3. Lệnh Kiểm tra & Triển khai Chuẩn

### A. Chạy toàn bộ hệ thống trên máy với Docker Compose (kèm React SPA `:5173`)
```powershell
docker compose up -d --build
# Kiểm tra UI chính thức: http://localhost:5173
# Kiểm tra Gateway Health: http://localhost:18000/health
```
Cấu hình Nginx tại [nginx.conf](../../frontend/nginx.conf) đã tắt `proxy_buffering` và đặt `proxy_read_timeout 300s` để tương thích với SSE streaming (`/query_stream`) và tác vụ QA (`/testing/run`).

### B. Đóng gói, Kiểm toán & Đẩy Backend lên Hugging Face Spaces
```powershell
# 1. Kiểm thử đóng gói cục bộ (tạo staging, kiểm tra dung lượng < 9.5MB/file & quét rò rỉ secret)
python scripts/deploy_hf_space.py --dry-run

# 2. Đẩy thật lên Space (cần cài huggingface_hub và đặt HF_TOKEN)
$env:HF_TOKEN = "<your_hf_write_token>"
python scripts/deploy_hf_space.py --repo-id "<username>/<space-name>" --sync-secrets-from-env
```

### C. Triển khai Frontend lên Vercel
```powershell
cd frontend
npx vercel --prod
```
Hoặc kết nối trực tiếp GitHub repo trên giao diện Vercel với **Root Directory = `frontend`** và **Environment Variable `VITE_API_BASE_URL`**.

---

## 4. Đánh đổi Vận hành (Trade-offs — MLIP Ch. 10, 12, 13)

| Tiêu chí | Docker Compose (Local / Cloud VM) | HF Spaces (16 GB Free) + Vercel |
| :--- | :--- | :--- |
| **Chi phí** | `\$0` (local) hoặc VM Free tier | `\$0`, không cần thẻ tín dụng |
| **Cô lập tiến trình** | 1 container / 1 service | 1 container dùng Supervisor tự phục hồi 6 worker |
| **Lưu trữ SQLite WAL** | Bền vững qua Docker volume (`copilot_data`) | Lưu tạm trên `/tmp/copilot_storage`; Space ngủ sau 48h không có truy cập sẽ tự seed lại từ `mock_orders.json` & `policies.json` |
| **Tái lập (Reproducibility)** | Dùng chung [overview.md](../architecture/overview.md) & `requirements*.txt` cố định phiên bản `scikit-learn==1.6.1` | Đồng bộ 100% logic qua [Dockerfile](../../deploy/hf_spaces/Dockerfile) & [deploy_hf_space.py](../../scripts/deploy_hf_space.py) |
