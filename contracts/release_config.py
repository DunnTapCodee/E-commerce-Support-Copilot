"""Versioned Runtime Configuration Snapshot & Rollback Registry (Task 6).

Provides immutable configuration versioning (intent_backend, retrieval_method,
model IDs, guardrail thresholds, policy pack version) with +07:00 audit history
and drift / Release-Gate rollback recommendations.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional, Tuple
import uuid

from contracts.llm_failover import get_default_openai_model
from contracts.schemas import get_system_now

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY_PATH = ROOT_DIR / "db_storage" / "release_config_registry.json"
DEFAULT_ACTIVE_CONFIG_PATH = ROOT_DIR / "data" / ".active_runtime_config.json"
DEFAULT_BUNDLES_DIR = ROOT_DIR / "data" / ".release_bundles"
DEFAULT_POLICIES_PATH = ROOT_DIR / "data" / "knowledge_base" / "policies.json"
DEFAULT_CSV_PATH = ROOT_DIR / "data" / "continual_learning_correct.csv"
DEFAULT_INCORRECT_CSV_PATH = ROOT_DIR / "data" / "continual_learning_incorrect.csv"

_RUNTIME_CFG_CACHE: Dict[str, Tuple[float, int, Dict[str, Any]]] = {}


def get_active_runtime_config_path() -> Path:
    """Resolve active runtime config override JSON path (testable via env)."""
    override = os.getenv("ACTIVE_RUNTIME_CONFIG_PATH", "").strip()
    return Path(override) if override else DEFAULT_ACTIVE_CONFIG_PATH


def write_active_runtime_config(cfg: Dict[str, Any], path: Optional[Path] = None) -> None:
    """Atomically persist runtime config overrides and invalidate process cache."""
    target = Path(path or get_active_runtime_config_path())
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, target)
    _RUNTIME_CFG_CACHE.pop(str(target), None)


def get_effective_runtime_config() -> Dict[str, Any]:
    """Return baseline runtime config merged with live file-backed active overrides."""
    base = capture_current_runtime_config()
    cfg_path = get_active_runtime_config_path()
    if not cfg_path.exists():
        return base
    try:
        st = cfg_path.stat()
        key = str(cfg_path)
        cached = _RUNTIME_CFG_CACHE.get(key)
        if cached and cached[0] == st.st_mtime and cached[1] == st.st_size:
            overrides = cached[2]
        else:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            overrides = raw if isinstance(raw, dict) else {}
            _RUNTIME_CFG_CACHE[key] = (st.st_mtime, st.st_size, overrides)
        for k in (
            "intent_backend",
            "retrieval_method",
            "intent_confidence_threshold",
            "faithfulness_threshold",
            "openai_model",
            "active_policy_pack_version",
            "prompt_version",
        ):
            if overrides.get(k) is not None:
                base[k] = overrides[k]
    except Exception:
        pass
    return base


def capture_current_runtime_config(
    policy_pack_version: Optional[str] = None,
    prompt_version: str = "v2.0",
) -> Dict[str, Any]:
    """Read current non-secret runtime configuration parameters from environment."""
    return {
        "intent_backend": os.getenv("INTENT_BACKEND", "llm"),
        "intent_routing_mode": os.getenv("INTENT_ROUTING_MODE", "router"),
        "retrieval_method": os.getenv("RETRIEVAL_METHOD", "bm25"),
        "llm_provider": os.getenv("LLM_PROVIDER", "openai_compatible"),
        "openai_model": get_default_openai_model(),
        "intent_confidence_threshold": float(os.getenv("INTENT_CONFIDENCE_THRESHOLD", "0.60")),
        "faithfulness_threshold": float(os.getenv("FAITHFULNESS_THRESHOLD", "0.70")),
        "active_policy_pack_version": policy_pack_version or "policies.json@52",
        "prompt_version": prompt_version,
    }


class ReleaseConfigRegistry:
    """File-backed versioned snapshot and rollback registry for operational safety."""

    def __init__(
        self,
        registry_path: Optional[Path] = None,
        enable_live_assets: bool = False,
        bundles_dir: Optional[Path] = None,
        policies_path: Optional[Path] = None,
        csv_path: Optional[Path] = None,
        incorrect_csv_path: Optional[Path] = None,
        active_config_path: Optional[Path] = None,
    ):
        self.registry_path = Path(registry_path or DEFAULT_REGISTRY_PATH)
        self.enable_live_assets = bool(enable_live_assets)
        bundles_override = os.getenv("RELEASE_BUNDLES_DIR", "").strip()
        self.bundles_dir = Path(
            bundles_dir or (bundles_override if bundles_override else DEFAULT_BUNDLES_DIR)
        )
        self.policies_path = Path(policies_path or DEFAULT_POLICIES_PATH)
        self.csv_path = Path(csv_path or DEFAULT_CSV_PATH)
        if incorrect_csv_path is not None:
            self.incorrect_csv_path = Path(incorrect_csv_path)
        elif csv_path is not None:
            self.incorrect_csv_path = self.csv_path.with_name(f"{self.csv_path.stem}_incorrect.csv")
        else:
            self.incorrect_csv_path = DEFAULT_INCORRECT_CSV_PATH
        self.active_config_path = Path(active_config_path or get_active_runtime_config_path())

    def _safe_bundle_dir(self, version_id: str) -> Path:
        safe_id = "".join(ch if ch.isalnum() or ch in ("-", "_", ".") else "_" for ch in version_id)
        return self.bundles_dir / safe_id

    @staticmethod
    def _atomic_copy_file(src: Path, dst: Path) -> None:
        if not src.exists():
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dst.with_name(f"{dst.name}.{os.getpid()}.tmp")
        shutil.copy2(src, tmp_path)
        os.replace(tmp_path, dst)

    def _capture_live_assets(self, version_id: str, config: Dict[str, Any]) -> Dict[str, Any]:
        bundle_dir = self._safe_bundle_dir(version_id)
        bundle_dir.mkdir(parents=True, exist_ok=True)

        pol_total = 0
        pol_active = 0
        pol_sha = ""
        if self.policies_path.exists():
            self._atomic_copy_file(self.policies_path, bundle_dir / "policies.json")
            raw_bytes = self.policies_path.read_bytes()
            pol_sha = hashlib.sha256(raw_bytes).hexdigest()[:10]
            try:
                pol_list = json.loads(raw_bytes.decode("utf-8"))
                if isinstance(pol_list, list):
                    pol_total = len(pol_list)
                    pol_active = sum(1 for p in pol_list if isinstance(p, dict) and p.get("is_active", True))
            except Exception:
                pass

        csv_rows = 0
        if self.csv_path.exists():
            self._atomic_copy_file(self.csv_path, bundle_dir / "continual_learning_correct.csv")
            try:
                lines = [ln for ln in self.csv_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                csv_rows = max(0, len(lines) - 1)
            except Exception:
                pass

        incorrect_csv_rows = 0
        if self.incorrect_csv_path.exists():
            self._atomic_copy_file(self.incorrect_csv_path, bundle_dir / "continual_learning_incorrect.csv")
            try:
                lines = [ln for ln in self.incorrect_csv_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                incorrect_csv_rows = max(0, len(lines) - 1)
            except Exception:
                pass

        (bundle_dir / "runtime_config.json").write_text(
            json.dumps(config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return {
            "bundle_dir": str(bundle_dir),
            "policies_total": pol_total,
            "policies_active": pol_active,
            "policies_sha": pol_sha,
            "csv_rows": csv_rows,
            "incorrect_csv_rows": incorrect_csv_rows,
        }

    def _restore_live_assets(self, version_id: str, config: Dict[str, Any]) -> Dict[str, Any]:
        bundle_dir = self._safe_bundle_dir(version_id)
        restored = {
            "policies_restored": False,
            "csv_restored": False,
            "incorrect_csv_restored": False,
            "config_restored": False,
        }
        bundle_pol = bundle_dir / "policies.json"
        if bundle_pol.exists():
            self._atomic_copy_file(bundle_pol, self.policies_path)
            restored["policies_restored"] = True

        bundle_csv = bundle_dir / "continual_learning_correct.csv"
        if not bundle_csv.exists():
            bundle_csv = bundle_dir / "continual_learning_dataset.csv"
        if bundle_csv.exists():
            self._atomic_copy_file(bundle_csv, self.csv_path)
            restored["csv_restored"] = True

        bundle_incorrect_csv = bundle_dir / "continual_learning_incorrect.csv"
        if bundle_incorrect_csv.exists():
            self._atomic_copy_file(bundle_incorrect_csv, self.incorrect_csv_path)
            restored["incorrect_csv_restored"] = True

        bundle_cfg = bundle_dir / "runtime_config.json"
        cfg_to_apply = dict(config or {})
        if not cfg_to_apply and bundle_cfg.exists():
            try:
                cfg_to_apply = json.loads(bundle_cfg.read_text(encoding="utf-8"))
            except Exception:
                cfg_to_apply = {}
        write_active_runtime_config(cfg_to_apply, self.active_config_path)
        restored["config_restored"] = True
        return restored

    def ensure_baseline_snapshot(self) -> None:
        """Auto-seed v1.0-baseline on live startup if no snapshots exist yet."""
        if not self.enable_live_assets:
            return
        data = self._load()
        if data["snapshots"]:
            return
        self.create_snapshot(
            version_id="v1.0-baseline",
            created_by="System Baseline",
            notes="Bản gốc chuẩn ban đầu",
            release_gate_status="RELEASE_READY (GO)",
            activate=True,
        )

    def _load(self) -> Dict[str, Any]:
        if not self.registry_path.exists():
            return {
                "active_version_id": None,
                "snapshots": [],
                "rollback_audit_log": [],
            }
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
            data.setdefault("active_version_id", None)
            data.setdefault("snapshots", [])
            data.setdefault("rollback_audit_log", [])
            return data
        except Exception:
            return {"active_version_id": None, "snapshots": [], "rollback_audit_log": []}

    def _save(self, data: Dict[str, Any]) -> None:
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        self.registry_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def list_snapshots(self) -> Dict[str, Any]:
        """Return active version, all snapshots, and rollback audit trail."""
        self.ensure_baseline_snapshot()
        data = self._load()
        return {
            "active_version_id": data["active_version_id"],
            "total_snapshots": len(data["snapshots"]),
            "snapshots": data["snapshots"],
            "rollback_audit_log": data["rollback_audit_log"],
        }

    def get_active_snapshot(self) -> Optional[Dict[str, Any]]:
        """Return currently active configuration snapshot, if any."""
        data = self._load()
        active_id = data.get("active_version_id")
        if not active_id:
            return None
        for snap in data["snapshots"]:
            if snap.get("version_id") == active_id:
                return snap
        return None

    def create_snapshot(
        self,
        config: Optional[Dict[str, Any]] = None,
        created_by: str = "Ops Engineer",
        notes: str = "",
        release_gate_status: str = "UNVERIFIED",
        version_id: Optional[str] = None,
        activate: bool = True,
    ) -> Dict[str, Any]:
        """Record a new immutable configuration snapshot and optionally activate it."""
        data = self._load()
        prev_id = data.get("active_version_id")
        vid = (version_id or f"rel-{len(data['snapshots']) + 1}-{uuid.uuid4().hex[:6]}").strip()
        if any(s.get("version_id") == vid for s in data["snapshots"]):
            raise ValueError(f"Snapshot version_id '{vid}' already exists.")

        if self.enable_live_assets:
            effective = get_effective_runtime_config()
            if isinstance(config, dict):
                effective.update({k: v for k, v in config.items() if v is not None})
            resolved_cfg = effective
            assets_meta = self._capture_live_assets(vid, resolved_cfg)
            resolved_cfg["active_policy_pack_version"] = (
                f"policies.json@{assets_meta['policies_total']}"
                if assets_meta.get("policies_total")
                else resolved_cfg.get("active_policy_pack_version", "policies.json@52")
            )
        else:
            resolved_cfg = dict(config) if config is not None else capture_current_runtime_config()
            assets_meta = None

        snapshot = {
            "version_id": vid,
            "created_at": get_system_now(),
            "created_by": created_by,
            "notes": notes,
            "previous_version_id": prev_id,
            "release_gate_status": release_gate_status,
            "config": resolved_cfg,
        }
        if assets_meta is not None:
            snapshot["assets"] = assets_meta
        data["snapshots"].append(snapshot)
        if activate or not prev_id:
            data["active_version_id"] = vid
            if self.enable_live_assets:
                write_active_runtime_config(resolved_cfg, self.active_config_path)
        self._save(data)
        return snapshot

    def rollback_to_version(
        self,
        target_version_id: Optional[str] = None,
        reason: str = "",
        performed_by: str = "Ops Engineer",
    ) -> Dict[str, Any]:
        """Roll active config back to target_version_id (or previous_version_id) with mandatory audit reason."""
        clean_reason = (reason or "").strip()
        if not clean_reason:
            raise ValueError("Rollback bắt buộc phải nhập lý do (reason).")

        data = self._load()
        current_id = data.get("active_version_id")
        current_snap = self.get_active_snapshot()

        resolved_target_id = (target_version_id or "").strip()
        if not resolved_target_id and current_snap:
            resolved_target_id = str(current_snap.get("previous_version_id") or "")
        if not resolved_target_id:
            raise ValueError("Không xác định được target_version_id để rollback.")
        if resolved_target_id == current_id:
            raise ValueError(f"Phiên bản '{resolved_target_id}' đang là bản active hiện tại.")

        target_snap = next(
            (s for s in data["snapshots"] if s.get("version_id") == resolved_target_id),
            None,
        )
        if not target_snap:
            raise ValueError(f"Không tìm thấy snapshot '{resolved_target_id}' trong registry.")

        now_ts = get_system_now()
        audit_entry = {
            "rollback_id": f"rb_{uuid.uuid4().hex[:10]}",
            "timestamp": now_ts,
            "from_version_id": current_id,
            "to_version_id": resolved_target_id,
            "performed_by": performed_by,
            "reason": clean_reason,
        }
        data["active_version_id"] = resolved_target_id
        data["rollback_audit_log"].append(audit_entry)
        self._save(data)
        restored_assets = (
            self._restore_live_assets(resolved_target_id, target_snap.get("config") or {})
            if self.enable_live_assets
            else None
        )
        res = {
            "status": "ROLLED_BACK",
            "audit_entry": audit_entry,
            "active_snapshot": target_snap,
        }
        if restored_assets is not None:
            res["restored_assets"] = restored_assets
        return res

    def evaluate_drift_and_recommend_rollback(
        self,
        drift_report: Optional[Dict[str, Any]] = None,
        release_report: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Check drift alerts or RELEASE_BLOCKED status and recommend prior healthy snapshot."""
        triggers: List[str] = []
        if drift_report and drift_report.get("drift_detected"):
            alerts = drift_report.get("alerts") or ["production_drift_detected"]
            triggers.append(f"TELEMETRY_DRIFT: {', '.join(str(a) for a in alerts[:3])}")
        if release_report and release_report.get("release_status") == "RELEASE_BLOCKED (NO-GO)":
            blockers = release_report.get("blockers") or ["release_gate_blocked"]
            triggers.append(f"RELEASE_BLOCKED: {blockers[0]}")

        active = self.get_active_snapshot()
        prev_id = active.get("previous_version_id") if active else None
        return {
            "should_rollback": bool(triggers and prev_id),
            "triggers": triggers,
            "active_version_id": active.get("version_id") if active else None,
            "recommended_target_version_id": prev_id,
        }
