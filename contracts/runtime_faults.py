"""Shared file-backed runtime fault controller for live multi-fault testing across services."""
from __future__ import annotations

import json
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

from contracts.schemas import get_system_now

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_FAULTS_PATH = ROOT_DIR / "data" / ".runtime_faults.json"

FAULT_CATALOG: Dict[str, Dict[str, str]] = {
    "conversation_service_down": {
        "id": "conversation_service_down",
        "title": "Sập Conversation Service (:8006)",
        "component": "conversation_service",
        "impact": "Dịch vụ hội thoại đa lượt trả HTTP 503 và /health báo degraded.",
        "expected_fallback": "CircuitBreaker tại Gateway mở mạch (OPEN) sau 3 lỗi và chuyển sang Gateway Single-Turn Fallback (HTTP 200, giữ nguyên guardrails).",
    },
    "intent_service_down": {
        "id": "intent_service_down",
        "title": "Sập Intent Service (:8005)",
        "component": "intent_service",
        "impact": "Dịch vụ phân loại ý định :8005 trả HTTP 503 và /health báo degraded.",
        "expected_fallback": "Hệ thống khóa an toàn (Fail-Closed -> ESCALATE_HUMAN), không đoán mò ý định và chuyển nhân viên CSKH.",
    },
    "external_llm_down": {
        "id": "external_llm_down",
        "title": "Mất kết nối External LLM API",
        "component": "llm_failover",
        "impact": "Chặn toàn bộ key gọi API LLM ngoài (mô phỏng mất mạng / 401 / 402 / 429).",
        "expected_fallback": "Intent Service hạ cấp xuống Local ML Fallback (numpy_linear); sinh nháp dùng mẫu an toàn hoặc đẩy nhân viên duyệt.",
    },
    "intent_ml_unavailable": {
        "id": "intent_ml_unavailable",
        "title": "Hỏng / Thiếu ML Intent Artifact",
        "component": "intent_service",
        "impact": "Vô hiệu hóa mô hình ML cục bộ trong Intent Service (ml_artifacts_loaded=False).",
        "expected_fallback": "Nếu chạy đơn lẻ với LLM sống thì vẫn phân loại bình thường; nếu kết hợp external_llm_down (sập kép) sẽ Fail-Closed sang ESCALATE_HUMAN.",
    },
    "rag_service_down": {
        "id": "rag_service_down",
        "title": "Sập RAG Policy Service (:8002)",
        "component": "rag_service",
        "impact": "Truy xuất & sinh nháp /retrieve, /generate trả HTTP 503 và /health báo degraded.",
        "expected_fallback": "Hệ thống không bịa trích dẫn [POL-...], đánh dấu EMPTY_RETRIEVAL / degraded và chuyển phiếu an toàn cho nhân viên CSKH.",
    },
    "document_service_down": {
        "id": "document_service_down",
        "title": "Sập Document Service (:8004)",
        "component": "document_service",
        "impact": "Dịch vụ quản trị chính sách :8004 trả HTTP 503 và /health báo degraded.",
        "expected_fallback": "Cô lập sự cố: tạm dừng cập nhật policy mới, luồng chat vẫn hoạt động bình thường nhờ chỉ mục BM25 trong RAM của RAG Service.",
    },
    "telemetry_service_down": {
        "id": "telemetry_service_down",
        "title": "Sập Telemetry & Order DB (:8003)",
        "component": "telemetry_service",
        "impact": "Tra đơn SQLite & ghi nhận /audit/log trả HTTP 503.",
        "expected_fallback": "Conversation Service dùng kho dự phòng cục bộ OrderTools (vẫn khóa IDOR theo customer_id); lỗi ghi log nền không làm gián đoạn chat.",
    },
}

_CACHE: Dict[str, Tuple[float, int, Dict[str, Any]]] = {}


def get_runtime_faults_path() -> Path:
    """Resolve active runtime fault state file path (testable via RUNTIME_FAULTS_PATH)."""
    override = os.getenv("RUNTIME_FAULTS_PATH", "").strip()
    return Path(override) if override else DEFAULT_FAULTS_PATH


def _empty_state() -> Dict[str, Any]:
    return {"faults": {}, "updated_at": get_system_now()}


def _prune_expired(raw: Dict[str, Any], now_epoch: Optional[float] = None) -> Tuple[Dict[str, Any], bool]:
    now_ts = time.time() if now_epoch is None else now_epoch
    raw_faults = raw.get("faults") if isinstance(raw.get("faults"), dict) else {}
    cleaned: Dict[str, Any] = {}
    changed = False
    for fid, entry in raw_faults.items():
        if fid not in FAULT_CATALOG or not isinstance(entry, dict) or not entry.get("enabled"):
            changed = True
            continue
        expires_at = entry.get("expires_at_epoch")
        if isinstance(expires_at, (int, float)) and now_ts > float(expires_at):
            changed = True
            continue
        cleaned[fid] = entry
    return {"faults": cleaned, "updated_at": raw.get("updated_at") or get_system_now()}, changed


def _write_state_atomic(path: Path, state: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)
    _CACHE.pop(str(path), None)


def get_runtime_faults_state() -> Dict[str, Any]:
    """Read current runtime fault state and prune expired entries safely."""
    path = get_runtime_faults_path()
    if not path.exists():
        return _empty_state()
    try:
        stat = path.stat()
        cache_key = str(path)
        cached = _CACHE.get(cache_key)
        if cached and cached[0] == stat.st_mtime and cached[1] == stat.st_size:
            pruned, changed = _prune_expired(cached[2])
            if not changed:
                return pruned
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return _empty_state()
        pruned, changed = _prune_expired(raw)
        if changed:
            pruned["updated_at"] = get_system_now()
            try:
                _write_state_atomic(path, pruned)
            except OSError:
                pass
        else:
            _CACHE[cache_key] = (stat.st_mtime, stat.st_size, pruned)
        return pruned
    except Exception:
        return _empty_state()


def is_fault_active(fault_id: str) -> bool:
    """Return True when fault_id is currently enabled and not expired."""
    if fault_id not in FAULT_CATALOG:
        return False
    state = get_runtime_faults_state()
    entry = state.get("faults", {}).get(fault_id)
    return bool(isinstance(entry, dict) and entry.get("enabled"))


def get_active_fault_ids() -> List[str]:
    """Return sorted list of currently active runtime fault IDs."""
    state = get_runtime_faults_state()
    return sorted(state.get("faults", {}).keys())


def set_fault(
    fault_id: str,
    enabled: bool,
    ttl_seconds: int = 600,
    reason: str = "Live Fault Injection",
) -> Dict[str, Any]:
    """Enable or disable a single runtime fault."""
    return set_faults_batch({fault_id: enabled}, ttl_seconds=ttl_seconds, reason=reason)


def set_faults_batch(
    fault_map: Dict[str, bool],
    ttl_seconds: int = 600,
    reason: str = "Live Fault Injection",
) -> Dict[str, Any]:
    """Enable or disable one or multiple runtime faults atomically."""
    unknown = [fid for fid in fault_map if fid not in FAULT_CATALOG]
    if unknown:
        raise ValueError(f"Unknown fault_id(s): {', '.join(unknown)}")

    ttl = max(30, min(int(ttl_seconds or 600), 3600))
    now_iso = get_system_now()
    expires_at = time.time() + ttl
    state = get_runtime_faults_state()
    faults = dict(state.get("faults", {}))

    for fid, enabled in fault_map.items():
        if enabled:
            faults[fid] = {
                "enabled": True,
                "activated_at": now_iso,
                "expires_at_epoch": expires_at,
                "ttl_seconds": ttl,
                "reason": (reason or "Live Fault Injection").strip(),
            }
        else:
            faults.pop(fid, None)

    new_state = {"faults": faults, "updated_at": now_iso}
    _write_state_atomic(get_runtime_faults_path(), new_state)
    return new_state


def clear_all_faults() -> Dict[str, Any]:
    """Clear all active runtime faults immediately."""
    path = get_runtime_faults_path()
    new_state = _empty_state()
    if path.exists():
        _write_state_atomic(path, new_state)
    else:
        _CACHE.pop(str(path), None)
    return new_state
