"""CLI runner for Security & User-Privacy Verification Suite.

Executes real PII redaction, IDOR ownership isolation, Prompt Injection blocking,
and TLS/secret checks, persisting results to reports/security_privacy_summary.json.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from contracts.security_audit import DEFAULT_SECURITY_REPORT_PATH, run_security_privacy_audit


def main() -> int:
    report = run_security_privacy_audit(save_path=DEFAULT_SECURITY_REPORT_PATH)
    print(f"[SecurityAudit] Status={report['overall_status']} | Passed={report['passed_checks']}/{report['total_checks']} ({report['pass_rate']}%)")
    for cat in report["categories"]:
        print(f"  - {cat['name']}: {cat['passed']}/{cat['total']} ({cat['status']})")
    print(f"[SecurityAudit] Saved JSON report -> {DEFAULT_SECURITY_REPORT_PATH}")
    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
