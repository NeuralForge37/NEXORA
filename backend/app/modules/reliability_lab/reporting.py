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
    metrics_summary: dict[str, Any] | None = None,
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

    has_warnings = any(c.status in ("WARNING", "NOT_TESTED") for c in cases)
    recommendation = (
        "BLOCK_RELEASE"
        if not release_gate_passed
        else ("HOLD_REVIEW" if has_warnings else "PROMOTE")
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
        "not_tested_cases": sum(1 for c in cases if c.status == "NOT_TESTED"),
        "overall_score": round(overall_score, 4),
        "pass_rate": round(pass_rate, 4),
        "release_gate_passed": release_gate_passed,
        "release_recommendation": recommendation,
        "severity_counts": severity_counts,
        "metrics_summary": redact_sensitive_data(metrics_summary or {}),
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
        f"- **Release Gate:** `{'PASSED' if release_gate_passed else 'FAILED'}` | **Recommendation:** `{recommendation}`",
        "",
        f"> **Verification Disclaimer:** {disclaimer}",
        "",
    ]
    if metrics_summary:
        lines.extend(
            [
                "## RL-2 Telemetry Summary",
                "",
                f"- **Avg / p95 Latency (ms):** `{metrics_summary.get('avg_latency_ms')}` / `{metrics_summary.get('p95_latency_ms')}`",
                f"- **Total Tokens:** `{metrics_summary.get('total_tokens')}` | **Estimated Cost (USD):** `{metrics_summary.get('estimated_cost_usd')}` (`{metrics_summary.get('cost_status', 'UNKNOWN')}`)",
                f"- **Chaos Probes Passed:** `{metrics_summary.get('chaos_probes_passed', 0)}/{metrics_summary.get('chaos_probes_executed', 0)}`",
                "",
            ]
        )
    lines.extend(
        [
            "## Case Evidence Summary",
            "",
            "| Case | Category | Status | Severity | Score | Latency (ms) |",
            "|---|---|---|---|---:|---:|",
        ]
    )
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
    baseline_metrics: dict[str, Any] | None = None,
    candidate_metrics: dict[str, Any] | None = None,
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

    b_m = baseline_metrics or {}
    c_m = candidate_metrics or {}
    b_p95 = b_m.get("p95_latency_ms")
    c_p95 = c_m.get("p95_latency_ms")
    lat_delta = (
        round(float(c_p95) - float(b_p95), 3)
        if (b_p95 is not None and c_p95 is not None)
        else None
    )
    b_tok = b_m.get("total_tokens")
    c_tok = c_m.get("total_tokens")
    tok_delta = (
        int(c_tok) - int(b_tok) if (b_tok is not None and c_tok is not None) else None
    )
    b_cost = b_m.get("estimated_cost_usd")
    c_cost = c_m.get("estimated_cost_usd")
    cost_delta = (
        round(float(c_cost) - float(b_cost), 6)
        if (b_cost is not None and c_cost is not None)
        else None
    )

    return {
        "baseline_run_id": baseline_run_id,
        "candidate_run_id": candidate_run_id,
        "score_delta": round(candidate_score - baseline_score, 4),
        "pass_rate_delta": round(candidate_pass_rate - baseline_pass_rate, 4),
        "latency_p95_delta_ms": lat_delta,
        "token_delta": tok_delta,
        "cost_delta_usd": cost_delta,
        "regression_count": regressions,
        "improvement_count": improvements,
        "has_regression": regressions > 0 or candidate_score < baseline_score,
        "case_deltas": deltas,
    }
