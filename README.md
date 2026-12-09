# E-commerce Support Copilot

Five-service agent workbench: Streamlit UI, FastAPI gateway, bilingual intent
classification, policy retrieval/drafting, and SQLite audit telemetry.

Module 1 NLU implementation and commands: [README_MODULE1.md](services/intent_service/README_MODULE1.md). The one-run Kaggle notebook is `kaggle/kernels/k00-end-to-end-nlu/k00_end_to_end_nlu.ipynb`.
New NLU artifacts must be trained and deployed before the intent API becomes healthy.
The source-only Module 1 update includes no measured model results.

To install service dependencies and launch locally, run `./run.sh`. The script creates `.venv` if needed. Module 1 training is separate; until its artifacts are installed, the intent service reports `degraded`. See [its runbook](services/intent_service/README_MODULE1.md).
For Docker, populate `artifacts/models/intent/`, configure `.env` from
`.env.example`, and follow the calibrated deployment commands in the Module 1 guide.

The UI produces drafts for human review. Approve/Edit actions record an audit
entry; they do not send a customer message or execute financial transactions.
Orders and policy data in this repository are demonstration data.

## Intent model checkpoints (self-hosted, ONNX int8)

Trained on `data/intent_eval/dataset_reviewed.jsonl` (3501 queries, 15 labels) by
`data/intent_eval/finetune_transformers_kaggle.ipynb`. The files are too large for git (82–282 MB each),
so they live in the output of the Kaggle run:

**https://www.kaggle.com/code/nlnk1607/intent-ckpt-all-3501/output** (folder `intent_artifact/`)

| Folder | Input | Accuracy (695 test queries) | Size |
|---|---|---|---|
| `xlmr_vi_direct` | Vietnamese, read directly | 92.7% | 282 MB |
| `roberta` | English (needs vi→en translation first) | 86.2% | 123 MB |
| `bert` | English (needs vi→en translation first) | 83.0% | 106 MB |
| `distilroberta` | English (needs vi→en translation first) | 82.6% | 82 MB |

Each folder has `model_int8.onnx`, the tokenizer and `meta.json` (labels, temperature, threshold, metrics)
in the `OnnxTransformerBackend` format of `intent_service`. Copy a folder to `artifacts/models/intent/`.
Download with the Kaggle CLI: `kaggle kernels output nlnk1607/intent-ckpt-all-3501 -p <dir>`.
