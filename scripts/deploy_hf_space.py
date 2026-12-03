"""Stage, audit, and optionally deploy the E-Commerce Support Copilot backend to Hugging Face Spaces."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from evaluation.testing_suite.foundations.common import SECRET_LITERAL_RE

MAX_FILE_BYTES = int(9.5 * 1024 * 1024)
DEFAULT_STAGING_DIR = ROOT_DIR / "deploy" / "hf_spaces" / ".staging"

EXCLUDE_DIR_NAMES = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".vscode",
    ".staging",
    "raw",
    "reports",
    "kaggle",
    "notebooks",
    "scratch",
}

EXCLUDE_FILE_SUFFIXES = (".sqlite3", ".sqlite3-journal", ".sqlite3-wal", ".pyc", ".pyo", ".pyd", ".pem", ".key", ".log", ".tmp")
TEXT_SCAN_SUFFIXES = {".py", ".json", ".md", ".txt", ".yml", ".yaml", ".cfg", ".ini", ".sh", ".bat", ".ts", ".tsx", ".js", ".conf"}

SECRET_SYNC_KEYS = (
    "LLM_PROVIDER",
    "OPENAI_API_KEY",
    "OPENAI_API_KEY_BACKUP",
    "OPENAI_API_KEYS",
    "OPENAI_BASE_URL",
    "OPENAI_MODEL",
    "GEMINI_API_KEY",
    "INTENT_BACKEND",
    "RETRIEVAL_METHOD",
)


def _should_skip(rel_path: Path) -> bool:
    parts = set(rel_path.parts)
    if parts & EXCLUDE_DIR_NAMES:
        return True
    name = rel_path.name
    if name == ".env" or name.startswith(".env.") and name != ".env.example":
        return True
    if name.endswith(EXCLUDE_FILE_SUFFIXES):
        return True
    return False


def _copy_tree_filtered(src_root: Path, dst_root: Path) -> None:
    if not src_root.exists():
        return
    for item in src_root.rglob("*"):
        rel = item.relative_to(src_root)
        if _should_skip(rel):
            continue
        target = dst_root / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif item.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def stage_hf_bundle(staging_dir: Path) -> Dict[str, Any]:
    """Assemble an audited Hugging Face Docker Space staging folder."""
    if staging_dir.exists():
        shutil.rmtree(staging_dir)
    staging_dir.mkdir(parents=True, exist_ok=True)

    # Top-level HF Space files + .dockerignore
    shutil.copy2(ROOT_DIR / "deploy" / "hf_spaces" / "Dockerfile", staging_dir / "Dockerfile")
    shutil.copy2(ROOT_DIR / "deploy" / "hf_spaces" / "README.md", staging_dir / "README.md")
    if (ROOT_DIR / ".dockerignore").exists():
        shutil.copy2(ROOT_DIR / ".dockerignore", staging_dir / ".dockerignore")

    # Copy deploy/hf_spaces (so identical COPY paths work in both repo root & Space root)
    _copy_tree_filtered(ROOT_DIR / "deploy" / "hf_spaces", staging_dir / "deploy" / "hf_spaces")

    for folder in ("contracts", "services", "evaluation", "scripts", "data", "artifacts", "ML-model", "benchmark"):
        _copy_tree_filtered(ROOT_DIR / folder, staging_dir / folder)

    return audit_staged_bundle(staging_dir)


def audit_staged_bundle(staging_dir: Path) -> Dict[str, Any]:
    """Verify no oversized binaries (>9.5 MB) or embedded secret literals exist in staging."""
    file_count = 0
    total_bytes = 0
    largest_file = ""
    largest_bytes = 0
    oversized_files: List[Dict[str, Any]] = []
    secret_hits: List[str] = []

    for path in sorted(staging_dir.rglob("*")):
        if not path.is_file():
            continue
        file_count += 1
        size = path.stat().st_size
        total_bytes += size
        rel_str = str(path.relative_to(staging_dir)).replace("\\", "/")

        if size > largest_bytes:
            largest_bytes = size
            largest_file = rel_str
        if size > MAX_FILE_BYTES:
            oversized_files.append({"file": rel_str, "mb": round(size / (1024 * 1024), 2)})

        if path.suffix.lower() in TEXT_SCAN_SUFFIXES or path.name in {"Dockerfile", ".dockerignore"}:
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
                if SECRET_LITERAL_RE.search(content):
                    secret_hits.append(rel_str)
            except Exception:
                pass

    status = "READY" if not oversized_files and not secret_hits else "BLOCKED"
    return {
        "status": status,
        "staging_dir": str(staging_dir),
        "file_count": file_count,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "largest_file": largest_file,
        "max_file_mb": round(largest_bytes / (1024 * 1024), 2),
        "oversized_files": oversized_files,
        "secret_hits": len(secret_hits),
        "secret_hit_files": secret_hits,
    }


def _read_dotenv_non_empty(env_path: Path) -> Dict[str, str]:
    values: Dict[str, str] = {}
    if not env_path.exists():
        return values
    for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        clean_key = key.strip()
        clean_val = val.strip().strip('"').strip("'")
        if clean_key in SECRET_SYNC_KEYS and clean_val:
            values[clean_key] = clean_val
    return values


def deploy_to_hf_space(
    repo_id: str,
    staging_dir: Path,
    private: bool = False,
    sync_secrets_from_env: bool = False,
) -> Dict[str, Any]:
    """Push audited staging bundle to Hugging Face Docker Space."""
    try:
        from huggingface_hub import HfApi
    except ImportError as exc:
        raise RuntimeError(
            "Missing 'huggingface_hub'. Install with: pip install huggingface_hub"
        ) from exc

    token = os.getenv("HF_TOKEN") or None
    api = HfApi(token=token)
    api.create_repo(repo_id=repo_id, repo_type="space", space_sdk="docker", private=private, exist_ok=True)
    api.upload_folder(
        folder_path=str(staging_dir),
        repo_id=repo_id,
        repo_type="space",
        commit_message="Deploy E-Commerce Support Copilot unified Docker backend",
    )

    synced_keys: List[str] = []
    if sync_secrets_from_env:
        env_values = _read_dotenv_non_empty(ROOT_DIR / ".env")
        for key, value in env_values.items():
            api.add_space_secret(repo_id=repo_id, key=key, value=value)
            synced_keys.append(key)

    return {
        "status": "DEPLOYED",
        "repo_id": repo_id,
        "space_url": f"https://huggingface.co/spaces/{repo_id}",
        "synced_secret_keys": synced_keys,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage, audit, and deploy backend to Hugging Face Spaces.")
    parser.add_argument("--repo-id", default=None, help="Target HF Space repo id, e.g. username/copilot-api")
    parser.add_argument("--staging-dir", type=Path, default=DEFAULT_STAGING_DIR)
    parser.add_argument("--dry-run", action="store_true", help="Stage and audit bundle locally without uploading.")
    parser.add_argument("--private", action="store_true", help="Create Space as private if it does not exist.")
    parser.add_argument(
        "--sync-secrets-from-env",
        action="store_true",
        help="Upload non-empty LLM keys from local .env to HF Space Secrets (never printed).",
    )
    args = parser.parse_args()

    audit = stage_hf_bundle(args.staging_dir.resolve())
    if audit["status"] != "READY":
        print(json.dumps(audit, ensure_ascii=False, indent=2))
        return 1

    if args.dry_run:
        print(json.dumps(audit, ensure_ascii=False, indent=2))
        return 0

    if not args.repo_id:
        print(json.dumps({"error": "--repo-id is required unless --dry-run is specified.", "audit": audit}, indent=2))
        return 2

    deploy_result = deploy_to_hf_space(
        repo_id=args.repo_id.strip(),
        staging_dir=args.staging_dir.resolve(),
        private=args.private,
        sync_secrets_from_env=args.sync_secrets_from_env,
    )
    print(json.dumps({"audit": audit, "deploy": deploy_result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
