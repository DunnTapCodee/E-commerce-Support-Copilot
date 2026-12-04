# Module 1 — Phân loại Intent Song ngữ (Bilingual NLU)

Bàn giao này bao gồm mã nguồn và các Kaggle notebooks chưa chạy. Việc huấn luyện, dịch dataset, QC, đo lường và tests chưa được chạy ở bước này; chưa có model nào được chốt chọn và chưa có số liệu đánh giá kèm theo. API báo `degraded` cho tới khi có artifacts thật và router đã fit. 12 tên intent nghiệp vụ ban đầu và các trường response hiện hành đều được bảo toàn.

Chạy toàn bộ câu lệnh từ thư mục gốc repository. Khuyến nghị Python 3.11.

## Cài đặt Local & Artifacts

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-train.txt
```

Phiên bản sklearn serving được ghim ở 1.6.1, khớp môi trường local đã kiểm tra trước bản cập nhật này. Mỗi lần huấn luyện đều ghi nhận phiên bản đã cài; khi nạp sẽ từ chối nếu lệch phiên bản. Nếu cần phiên bản local khác, hãy ghim đúng phiên bản đó ở cả môi trường train lẫn serving image rồi train lại. Không nạp trực tiếp Kaggle sklearn pickles. Các tác vụ mô hình nặng chỉ chạy trong Kaggle notebooks.

Artifacts tiếng Anh cũ đã được chuyển sang `artifacts/models/legacy_linearsvc_en/` và không tự động nạp. Các ví dụ seed trong `pipeline/dataset.py` chỉ dùng làm dữ liệu smoke test. Báo cáo legacy baseline chủ đích không kèm theo vì bản bàn giao này không thực thi đo inference; script tạo tùy chọn là `python -m services.intent_service.src.pipeline.experiments.legacy_baseline`.

## Dữ liệu, Dịch thuật & QC (theo thứ tự phụ thuộc)

```bash
python -m services.intent_service.src.pipeline.data.build_datasets inspect-qa
python -m services.intent_service.src.pipeline.data.build_datasets prepare
python kaggle/configure.py --username YOUR_KAGGLE_USERNAME --stage data/interim/translation_input.parquet
```

Lệnh `prepare` tải Bitext và CLINC OOS, loại bỏ câu trả lời của Bitext, in số lượng nhãn, phát hiện toàn bộ placeholders, ghi `reports/module1/placeholders.json`, và dừng lại khi gặp tên placeholder lạ để ánh xạ kiểu giá trị tường minh. Nguồn dữ liệu được tách theo `group_id` trước khi tăng cường (augmentation). Các câu trùng lặp chính xác dùng chung một request dịch và được ghép lại qua `translation_join.parquet`.

Bổ sung QA là tùy chọn và không bao giờ tự chọn từ tên loại. Hãy kiểm tra loại và ví dụ trước. Để bật các loại ngoài thương mại đã rà soát, truyền `--qa-selection path/to/reviewed_types.json` vào `prepare` (file JSON ánh xạ từng loại với lý do chọn). File QA trung gian cũ sẽ bị xóa khi chạy lại `prepare` mà không có lựa chọn đó. Nhóm OOS được giới hạn riêng và chủ đích không downsample theo tỷ lệ cân bằng của Bitext.

Tự xác thực Kaggle bằng `~/.kaggle/kaggle.json` (mode 600), hoặc `KAGGLE_USERNAME`/`KAGGLE_KEY`. GPU và Internet yêu cầu tài khoản đã xác minh. Code không bao giờ tự tìm credentials hay tự upload dữ liệu. Metadata sinh ra dùng placeholder `KUSER` cho tới khi chạy `configure.py` với username của bạn.

```bash
kaggle datasets create -p kaggle/datasets/ecom-intent-data --dir-mode zip
kaggle kernels push -p kaggle/kernels/k01-translate-en2vi
kaggle kernels status YOUR_KAGGLE_USERNAME/k01-translate-en2vi
kaggle kernels output YOUR_KAGGLE_USERNAME/k01-translate-en2vi -p kaggle/output/k01
```

Kiểm tra trạng thái thủ công không quá thường xuyên (mỗi 5–10 phút). Dataset metadata ở chế độ private và giữ nhãn license `other`; bảo toàn license nguồn. Chưa có kernel nào được push sẵn nên chưa có URL kernel thành công để báo cáo.

Để giữ mỗi kernel dưới 6 tiếng, k01 dịch bằng beam search và k02 sinh paraphrase **chỉ cho các dòng train**:

```bash
python kaggle/configure.py --username YOUR_KAGGLE_USERNAME --stage kaggle/output/k01/bitext_vi_translated.parquet
kaggle datasets version -p kaggle/datasets/ecom-intent-data -m "Base translations" --dir-mode zip
kaggle kernels push -p kaggle/kernels/k02-paraphrase-vi
kaggle kernels status YOUR_KAGGLE_USERNAME/k02-paraphrase-vi
kaggle kernels output YOUR_KAGGLE_USERNAME/k02-paraphrase-vi -p kaggle/output/k02
python -m services.intent_service.src.pipeline.data.build_datasets qc-pairs --translated kaggle/output/k02/bitext_vi_translated.parquet
python kaggle/configure.py --username YOUR_KAGGLE_USERNAME --stage data/interim/qc_pairs.parquet
kaggle datasets version -p kaggle/datasets/ecom-intent-data -m "Translation QC pairs" --dir-mode zip
kaggle kernels push -p kaggle/kernels/k03-embed-minilm
kaggle kernels status YOUR_KAGGLE_USERNAME/k03-embed-minilm
kaggle kernels output YOUR_KAGGLE_USERNAME/k03-embed-minilm -p kaggle/output/k03-qc
python -m services.intent_service.src.pipeline.data.qc_translation --cosines kaggle/output/k03-qc/qc_cos.npy
python -m services.intent_service.src.pipeline.data.build_datasets finalize
```

Bước QC chạy semantic encoding trên Kaggle thay vì chạy CPU lâu ở local. Các ứng viên bị thiếu/trùng slots, độ dài bất thường, còn sót tiếng Anh chưa dịch hoặc `cosine < 0.70` đều bị loại. Các câu paraphrase cần bước QC riêng. Lệnh QC báo lỗi thoát nếu dưới 95% dòng gốc phục hồi được hoặc bất kỳ Bitext intent nào có ít hơn 800 dòng tiếng Việt. Hãy xem kỹ báo cáo trước khi đi tiếp.

Điền **200–300 câu hỏi thật được viết độc lập** vào `data/eval/real_vi_handwritten.csv` (mặc định là template chỉ có header). File rỗng sẽ được bỏ qua và báo cáo; không tự bịa câu hỏi thật. Các kịch bản benchmark hiện có vẫn là tập đánh giá bổ sung. Lưu ý ở pipeline cũ `warranty` được ánh xạ về `out_of_scope`.

Checkpoints dịch/paraphrase được ghi vào `/kaggle/working`. Để nối lại trong session mới, tải file parquet dở về, stage vào private dataset và tạo version mới trước khi chạy lại. Với fine-tuning, stage thư mục `A1-phobert`/`A1-roberta`/`A1-distilroberta` chứa `checkpoints/` vào private dataset; notebook sẽ tự khôi phục. Nếu lỗi lặp lại 3 lần cùng nguyên nhân cần người kiểm tra; scripts không tự động push lại kernel.

## Router, Thử nghiệm & Lần chạy Embedding Cuối

```bash
python -m services.intent_service.src.router
python -m services.intent_service.src.pipeline.experiments.run_baselines --lang vi
python -m services.intent_service.src.pipeline.experiments.run_baselines --lang en
```

B1 so sánh LR và calibrated LinearSVC trên word/character TF-IDF. B2 gồm RF, LightGBM và SVD+MLP. Các fold calibration giữ các câu paraphrase cùng gốc trong cùng một group. Tập validation dùng để chọn hyperparameters và confidence thresholds; tập test không bao giờ dùng để chọn ngưỡng. `threshold=null` nghĩa là không có cutoff nào đạt 95% accuracy trên nhóm được chấp nhận và lượt chạy đó không đủ điều kiện deploy.

Upload các file parquet đã xử lý lên private dataset bằng `configure.py --stage` (lệnh nhận nhiều đường dẫn), rồi version hóa dataset. Chạy lại k03 cho A2 embeddings, tiếp theo là k04 và k05 cho thử nghiệm transformer:

```bash
python kaggle/configure.py --username YOUR_KAGGLE_USERNAME --stage data/processed/module1/*.parquet
kaggle datasets version -p kaggle/datasets/ecom-intent-data -m "Final bilingual splits" --dir-mode zip
kaggle kernels push -p kaggle/kernels/k03-embed-minilm
kaggle kernels status YOUR_KAGGLE_USERNAME/k03-embed-minilm
kaggle kernels output YOUR_KAGGLE_USERNAME/k03-embed-minilm -p kaggle/output/k03
python -m services.intent_service.src.pipeline.experiments.train_embed_lr --embeddings kaggle/output/k03
kaggle kernels push -p kaggle/kernels/k04-finetune-phobert
kaggle kernels status YOUR_KAGGLE_USERNAME/k04-finetune-phobert
kaggle kernels output YOUR_KAGGLE_USERNAME/k04-finetune-phobert -p kaggle/output/k04
kaggle kernels push -p kaggle/kernels/k05-finetune-roberta-en
kaggle kernels status YOUR_KAGGLE_USERNAME/k05-finetune-roberta-en
kaggle kernels output YOUR_KAGGLE_USERNAME/k05-finetune-roberta-en -p kaggle/output/k05
python -m services.intent_service.src.pipeline.experiments.import_transformer --source kaggle/output/k04/A1-phobert
python -m services.intent_service.src.pipeline.experiments.import_transformer --source kaggle/output/k05/A1-roberta
python -m services.intent_service.src.pipeline.experiments.import_transformer --source kaggle/output/k05/A1-distilroberta
```

A2 dùng một LR đa ngôn ngữ và không định tuyến model inference. A1 dùng tiền xử lý NFC/chữ thường đồng nhất, kèm PyVi cho PhoBERT ở cả training lẫn serving. Bộ import kiểm tra khớp dòng đánh giá local/Kaggle và từ chối các model ONNX có Macro-F1 tụt quá 1 điểm so với bản tham chiếu GPU. Không chạy export transformer hay embedding trên CPU local.

Toàn bộ notebooks đều chạy độc lập và được sinh từ `kaggle/jobs/*.py` dễ đọc; hãy sinh lại sau khi sửa các file nguồn đó. Fine-tuning dùng callback dừng ở 5.25 giờ; quá trình chưa xong sẽ lưu checkpoint và từ chối export cuối.

## Độ trễ Local, Lựa chọn & Deployment

```bash
python -m services.intent_service.src.pipeline.experiments.benchmark_latency
python -m services.intent_service.src.pipeline.experiments.summarize
python -m services.intent_service.src.pipeline.experiments.deploy
```

Độ trễ được đo trên CPU local, batch size 1, 50 warmups và 500 truy vấn đo, bao gồm tiền xử lý, nhận diện ngôn ngữ, tách từ, tokenizer, model và chọn nhãn. Worker subprocesses cô lập chế độ 1 luồng và mặc định luồng. Với artifact riêng theo ngôn ngữ, phép đo chạy trên cùng tập held-out hỗn hợp; không giả định nạp model ngôn ngữ còn lại. Lựa chọn yêu cầu các lần chạy VI và EN hợp lệ hoặc một lần chạy đa ngôn ngữ. Báo cáo so sánh nêu rõ quy tắc chấp nhận độ trễ.

Lệnh deploy chép artifacts vào `intent/vi`, `intent/en` hoặc `intent/multi` và ghi `artifacts/models/intent/deployment.env`. Nạp file này sau `.env` khi chạy local, hoặc truyền làm Compose env file. Gateway dùng ngưỡng bảo thủ lớn nhất trong các language cutoffs được chọn, giữ nguyên logic guardrail khác. Thư mục model đích đã có sẵn sẽ không tự động bị ghi đè.

```bash
set -a
source .env
source artifacts/models/intent/deployment.env
set +a
python run_dev.py
# Hoặc:
docker compose --env-file .env --env-file artifacts/models/intent/deployment.env up --build
```

`run_dev.py` đọc `.env`; Module 1 cũng nạp deployment env được sinh sau đó. `/health` trả về routing mode, các models đã nạp và lỗi nạp tường minh nếu có. Artifacts, datasets, credentials và metrics sinh ra được Git bỏ qua.

## Một Notebook duy nhất: Dịch, Train và Đo trên Kaggle

Nếu muốn chạy một lần trên Kaggle thay vì tách từng kernel ở trên, sinh metadata notebook với Kaggle username của bạn:

```bash
python kaggle/configure.py --username YOUR_KAGGLE_USERNAME
```

Mở `kaggle/kernels/k00-end-to-end-nlu/k00_end_to_end_nlu.ipynb` trên Kaggle (hoặc push kernel đó bằng Kaggle CLI đã cấu hình). Bật **GPU** và **Internet**, rồi chạy toàn bộ cells. Notebook sẽ clone nhánh công khai `hung`, tải dữ liệu Bitext và CLINC OOS thật, dịch các câu đầu vào duy nhất của khách hàng trước, kiểm tra tỷ lệ mất placeholder, sau đó tách theo group và train/đánh giá các model B1 VI và EN. Nó cũng fit/đánh giá language router và đóng gói inference artifacts mà không cần private dataset `ecom-intent-data`.

Tải `/kaggle/working/module1-output/` từ output của Kaggle notebook. Bắt đầu xem từ `RESULTS.md`, `translation_samples.csv`, `metrics.json`, `translation_metrics.json`, `grid_vi.csv` và `grid_en.csv`. Thư mục `artifacts/models/intent/` nằm trong `intent_bundle.zip`. Giá trị p95 báo cáo được đo trên Kaggle CPU (1 luồng, batch size 1, inference intent model) — đây là thông số của Kaggle runtime chứ không phải độ trễ máy local. Checkpoints dịch được lưu trong Kaggle session mỗi ~1.000 câu duy nhất.

Notebook chỉ giữ lại các dòng Bitext, CLINC và benchmark thật của repo trong điểm báo cáo; không tự bịa accuracy khi lượt chạy lỗi. Tỷ lệ mất placeholder khi dịch từ 5% trở lên sẽ dừng trước khi train.
