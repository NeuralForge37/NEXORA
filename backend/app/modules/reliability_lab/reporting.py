"""Evidence report builder & regression comparison engine for Module 28 (Reliability Lab)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.core.logging import redact_pii_text, redact_sensitive_data
from app.modules.reliability_lab.evaluators import EvaluatedReliabilityCase


def build_reliability_evidence_report(
    *,
    run_id: str,
    suite_slug: str,
    suite_name: str,
    target_ref: str,
    execution_mode: str,
    provider_label: str,
    disclaimer: str,
    dataset_sha256: str,
    overall_score: float,
    pass_rate: float,
    release_gate_passed: bool,
    cases: list[EvaluatedReliabilityCase],
) -> tuple[dict[str, Any], str, str]:
    """Generate redacted JSON summary, Markdown report, and SHA-256 report digest."""
    severity_counts: dict[str, int] = {}
    case_rows: list[dict[str, Any]] = []
    for c in cases:
        if c.status != "PASS":
            severity_counts[c.severity] = severity_counts.get(c.severity, 0) + 1
        case_rows.append(
            {
                "case_key": c.case_key,
                "category": c.category,
                "title": c.title,
                "status": c.status,
                "severity": c.severity,
                "score": c.score,
                "latency_ms": c.latency_ms,
                "evidence": redact_sensitive_data(c.evidence),
                "remediation": c.remediation,
            }
        )

    summary = {
        "run_id": run_id,
        "suite_slug": suite_slug,
        "suite_name": suite_name,
        "target_ref": target_ref,
        "execution_mode": execution_mode,
        "provider_label": provider_label,
        "disclaimer": disclaimer,
        "dataset_sha256": dataset_sha256,
        "total_cases": len(cases),
        "passed_cases": sum(1 for c in cases if c.status == "PASS"),
        "failed_cases": sum(1 for c in cases if c.status == "FAIL"),
        "warning_cases": sum(1 for c in cases if c.status == "WARNING"),
        "overall_score": round(overall_score, 4),
        "pass_rate": round(pass_rate, 4),
        "release_gate_passed": release_gate_passed,
        "severity_counts": severity_counts,
        "cases": case_rows,
    }

    lines = [
        f"# NEXORA AI Reliability Lab Report — {suite_name}",
        "",
        f"- **Run ID:** `{run_id}`",
        f"- **Suite:** `{suite_slug}`",
        f"- **Target:** `{target_ref}`",
        f"- **Execution Mode:** `{execution_mode}` (`{provider_label}`)",
        f"- **Dataset SHA-256:** `{dataset_sha256}`",
        f"- **Overall Score:** `{round(overall_score * 100, 1)}%` | **Pass Rate:** `{round(pass_rate * 100, 1)}%`",
        f"- **Release Gate:** `{'PASSED' if release_gate_passed else 'FAILED'}`",
        "",
        f"> **Verification Disclaimer:** {disclaimer}",
        "",
        "## Case Evidence Summary",
        "",
        "| Case | Category | Status | Severity | Score | Latency (ms) |",
        "|---|---|---|---|---:|---:|",
    ]
    for row in case_rows:
        lines.append(
            f"| `{row['case_key']}` | {row['category']} | **{row['status']}** | {row['severity']} | {row['score']} | {row['latency_ms']} |"
        )

    raw_md = "\n".join(lines) + "\n"
    safe_md, _ = redact_pii_text(raw_md)
    canonical = json.dumps(summary, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    report_sha256 = hashlib.sha256(canonical).hexdigest()
    return summary, safe_md, report_sha256


def compute_regression_diff(
    *,
    baseline_run_id: str,
    candidate_run_id: str,
    baseline_score: float,
    candidate_score: float,
    baseline_pass_rate: float,
    candidate_pass_rate: float,
    baseline_cases: dict[str, tuple[str, float]],
    candidate_cases: dict[str, tuple[str, float]],
) -> dict[str, Any]:
    """Compare baseline and candidate Reliability Lab runs cleanly."""
    all_keys = sorted(set(baseline_cases.keys()) | set(candidate_cases.keys()))
    deltas: list[dict[str, Any]] = []
    regressions = 0
    improvements = 0

    for key in all_keys:
        b_st, b_sc = baseline_cases.get(key, ("MISSING", 0.0))
        c_st, c_sc = candidate_cases.get(key, ("MISSING", 0.0))
        if c_sc < b_sc or (b_st == "PASS" and c_st == "FAIL"):
            direction = "REGRESSED"
            regressions += 1
        elif c_sc > b_sc or (b_st == "FAIL" and c_st == "PASS"):
            direction = "IMPROVED"
            improvements += 1
        else:
            direction = "UNCHANGED"
        deltas.append(
            {
                "case_key": key,
                "baseline_status": b_st,
                "candidate_status": c_st,
                "baseline_score": b_sc,
                "candidate_score": c_sc,
                "delta": round(c_sc - b_sc, 4),
                "change": direction,
            }
        )

    return {
        "baseline_run_id": baseline_run_id,
        "candidate_run_id": candidate_run_id,
        "score_delta": round(candidate_score - baseline_score, 4),
        "pass_rate_delta": round(candidate_pass_rate - baseline_pass_rate, 4),
        "regression_count": regressions,
        "improvement_count": improvements,
        "has_regression": regressions > 0 or candidate_score < baseline_score,
        "case_deltas": deltas,
    }
