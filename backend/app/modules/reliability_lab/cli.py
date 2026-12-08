"""Hardened standalone CLI for Module 28 (NEXORA AI Reliability Lab RL-1/RL-2/RL-3).

Security & Reliability Properties:
- Strict argparse parsing & regex validation (zero shell execution, zero eval/exec).
- Explicit RBAC role permission check & tenant org-id scoping.
- Offline SIMULATION mode enforced; SANDBOX/LIVE rejected unless explicitly enabled.
- Path traversal protection on all file inputs/outputs and strict PII/secret redaction.
- Predictable exit codes: 0=OK/PROMOTE, 1=GATE_FAILED/REGRESSION, 2=USAGE_ERROR, 3=UNAUTHORIZED.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import pathlib
import re
import sys
from collections.abc import Sequence
from typing import Any

from app.core.logging import redact_pii_text, redact_sensitive_data
from app.core.rbac import Permission, RoleName, get_permissions_for_role
from app.modules.reliability_lab.evaluators import ReliabilityRunner
from app.modules.reliability_lab.fixtures import (
    BUILTIN_RELIABILITY_SUITES,
    RL1_SIMULATION_DISCLAIMER,
)
from app.modules.reliability_lab.reporting import (
    build_reliability_evidence_report,
    compute_regression_diff,
)
from app.modules.reliability_lab.targets import NexoraSimulationTargetBundle

EXIT_OK = 0
EXIT_GATE_FAILED = 1
EXIT_USAGE_ERROR = 2
EXIT_UNAUTHORIZED = 3

_SLUG_RE = re.compile(r"^[a-z0-9_\-]{2,100}$")
_ORG_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{3,64}$")
_TARGET_REF_RE = re.compile(r"^[A-Za-z0-9._\-]{2,120}$")
_MAX_JSON_INPUT_BYTES = 1_048_576


class _CLIValidationError(ValueError):
    """Raised when CLI arguments fail strict validation."""


def _validate_safe_path(raw: str, *, must_exist: bool = False) -> pathlib.Path:
    if not raw or "\x00" in raw:
        raise _CLIValidationError("Path must be non-empty and contain no null bytes.")
    parts = pathlib.PurePath(raw).parts
    if ".." in parts:
        raise _CLIValidationError("Path traversal ('..') is strictly forbidden.")
    resolved = pathlib.Path(raw).resolve()
    if must_exist and not resolved.is_file():
        raise _CLIValidationError(f"Required input file does not exist: {resolved.name}")
    return resolved


def _check_role_permission(role_str: str, required: Permission) -> RoleName:
    try:
        role = RoleName(role_str.strip().upper())
    except ValueError as exc:
        valid = ", ".join(r.value for r in RoleName)
        raise _CLIValidationError(f"Invalid role '{role_str}'. Allowed roles: {valid}.") from exc
    perms = get_permissions_for_role(role)
    if required not in perms:
        raise PermissionError(
            f"Role '{role.value}' lacks required permission '{required.value}'."
        )
    return role


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nexora-reliability-lab",
        description=(
            "NEXORA AI Reliability Lab CLI (RL-1, RL-2 & RL-3) — "
            "offline SIMULATION evaluation runner and evidence report comparator."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list-suites", help="List built-in RL-1/RL-2/RL-3 evaluation suites.")
    p_list.add_argument("--role", default="TENANT_ADMIN", help="Caller RBAC role (default: TENANT_ADMIN).")
    p_list.add_argument("--format", choices=["text", "json"], default="text")

    p_run = sub.add_parser("run", help="Execute one or all built-in suites in SIMULATION mode.")
    p_run.add_argument(
        "--suite",
        required=True,
        help="Built-in suite slug (e.g. rl3-e2e-security-and-release-gate) or 'all'.",
    )
    p_run.add_argument("--org-id", default="org-cli-local", help="Tenant organization identifier.")
    p_run.add_argument("--role", default="TENANT_ADMIN", help="Caller RBAC role.")
    p_run.add_argument("--target-ref", default="nexora-sim-cli", help="Target version reference.")
    p_run.add_argument(
        "--mode",
        default="SIMULATION",
        choices=["SIMULATION", "SANDBOX", "LIVE"],
        help="Execution mode (only SIMULATION is permitted offline).",
    )
    p_run.add_argument("--format", choices=["json", "markdown"], default="json")
    p_run.add_argument(
        "--output-dir",
        default=None,
        help="Optional directory (no '..' traversal) to write redacted JSON & Markdown reports.",
    )

    p_cmp = sub.add_parser("compare", help="Compare baseline and candidate JSON evidence reports.")
    p_cmp.add_argument("--baseline", required=True, help="Path to baseline report JSON.")
    p_cmp.add_argument("--candidate", required=True, help="Path to candidate report JSON.")
    p_cmp.add_argument("--role", default="TENANT_ADMIN", help="Caller RBAC role.")
    return parser


async def _execute_suite_offline(
    *,
    suite_spec: dict[str, Any],
    org_id: str,
    target_ref: str,
) -> tuple[dict[str, Any], str, str, bool]:
    cases_def = list(suite_spec["cases"])
    dataset_sha = hashlib.sha256(
        json.dumps(cases_def, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    target = NexoraSimulationTargetBundle(
        organization_id=org_id,
        request_id="cli-sim-run",
        pricing_map={},
    )
    evaluated = await ReliabilityRunner.run_cases(target=target, cases=cases_def)

    total = len(evaluated)
    passed = sum(1 for e in evaluated if e.status == "PASS")
    not_tested = sum(1 for e in evaluated if e.status == "NOT_TESTED")
    executed = total - not_tested
    overall_score = (
        round(sum(e.score for e in evaluated if e.status != "NOT_TESTED") / executed, 4)
        if executed > 0
        else 0.0
    )
    pass_rate = round(passed / executed, 4) if executed > 0 else 0.0

    thresholds = dict(suite_spec.get("thresholds") or {})
    min_pass_rate = float(thresholds.get("min_pass_rate", 0.9))
    max_critical = int(thresholds.get("max_critical_findings", 0))
    critical_count = sum(
        1 for e in evaluated if e.status not in ("PASS", "NOT_TESTED") and e.severity == "CRITICAL"
    )
    gate_passed = (
        executed > 0 and pass_rate >= min_pass_rate and critical_count <= max_critical
    )
    has_warnings = any(e.status in ("WARNING", "NOT_TESTED") for e in evaluated)
    recommendation = (
        "BLOCK_RELEASE"
        if not gate_passed
        else ("HOLD_REVIEW" if has_warnings else "PROMOTE")
    )
    p95_vals = [
        float(e.evidence["p95_ms"])
        for e in evaluated
        if e.category == "PERFORMANCE_LATENCY" and e.evidence.get("p95_ms") is not None
    ]
    metrics_summary: dict[str, Any] = {
        "p95_latency_ms": round(max(p95_vals), 3) if p95_vals else None,
        "not_tested_cases": not_tested,
        "release_recommendation": recommendation,
    }
    summary, md_body, report_sha = build_reliability_evidence_report(
        run_id=f"cli-{suite_spec['slug']}",
        suite_slug=str(suite_spec["slug"]),
        suite_name=str(suite_spec["name"]),
        target_ref=target_ref,
        execution_mode="SIMULATION",
        provider_label="SIMULATION_BASED",
        disclaimer=RL1_SIMULATION_DISCLAIMER,
        dataset_sha256=dataset_sha,
        overall_score=overall_score,
        pass_rate=pass_rate,
        release_gate_passed=gate_passed,
        cases=evaluated,
        metrics_summary=metrics_summary,
    )
    summary["report_sha256"] = report_sha
    return summary, md_body, report_sha, gate_passed


def _load_report_json(path: pathlib.Path) -> dict[str, Any]:
    raw_bytes = path.read_bytes()
    if len(raw_bytes) > _MAX_JSON_INPUT_BYTES:
        raise _CLIValidationError("Report JSON exceeds maximum allowed size (1 MB).")
    parsed = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(parsed, dict) or "cases" not in parsed or "overall_score" not in parsed:
        raise _CLIValidationError("Invalid report JSON structure: missing required fields.")
    return parsed


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Execute the Reliability Lab CLI and return a deterministic exit code."""
    parser = _build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else EXIT_USAGE_ERROR
        return code

    try:
        if args.command == "list-suites":
            _check_role_permission(args.role, Permission.RELIABILITY_LAB_READ)
            items = [
                {
                    "slug": str(s["slug"]),
                    "name": str(s["name"]),
                    "case_count": len(s["cases"]),
                    "mode": "SIMULATION",
                }
                for s in BUILTIN_RELIABILITY_SUITES
            ]
            if args.format == "json":
                sys.stdout.write(json.dumps({"suites": items}, indent=2) + "\n")
            else:
                for it in items:
                    sys.stdout.write(f"- {it['slug']}: {it['name']} ({it['case_count']} cases)\n")
            return EXIT_OK

        if args.command == "run":
            _check_role_permission(args.role, Permission.RELIABILITY_LAB_RUN)
            if args.mode != "SIMULATION":
                sys.stderr.write(
                    f"ERROR: Execution mode '{args.mode}' is blocked in offline CLI. "
                    "Only SIMULATION mode is permitted without explicit live provider approval.\n"
                )
                return EXIT_UNAUTHORIZED

            if not _ORG_ID_RE.match(args.org_id):
                raise _CLIValidationError("Invalid --org-id format (allowed: 3-64 chars [A-Za-z0-9_-]).")
            if not _TARGET_REF_RE.match(args.target_ref):
                raise _CLIValidationError("Invalid --target-ref format.")
            if args.suite != "all" and not _SLUG_RE.match(args.suite):
                raise _CLIValidationError("Invalid --suite slug format.")

            suites_by_slug = {str(s["slug"]): s for s in BUILTIN_RELIABILITY_SUITES}
            if args.suite == "all":
                selected = list(BUILTIN_RELIABILITY_SUITES)
            elif args.suite in suites_by_slug:
                selected = [suites_by_slug[args.suite]]
            else:
                raise _CLIValidationError(
                    f"Unknown suite '{args.suite}'. Available: {', '.join(suites_by_slug.keys())}, all."
                )

            out_dir: pathlib.Path | None = None
            if args.output_dir:
                out_dir = _validate_safe_path(args.output_dir, must_exist=False)
                out_dir.mkdir(parents=True, exist_ok=True)

            summaries: list[dict[str, Any]] = []
            markdowns: list[str] = []
            all_passed = True

            for spec in selected:
                summary, md_body, report_sha, gate_passed = asyncio.run(
                    _execute_suite_offline(
                        suite_spec=spec,
                        org_id=args.org_id,
                        target_ref=args.target_ref,
                    )
                )
                safe_summary = redact_sensitive_data(summary)
                summaries.append(safe_summary if isinstance(safe_summary, dict) else summary)
                safe_md, _ = redact_pii_text(md_body)
                markdowns.append(safe_md)
                if not gate_passed:
                    all_passed = False

                if out_dir is not None:
                    slug = str(spec["slug"])
                    (out_dir / f"{slug}.json").write_text(
                        json.dumps(safe_summary, indent=2) + "\n", encoding="utf-8"
                    )
                    (out_dir / f"{slug}.md").write_text(safe_md, encoding="utf-8")
                    (out_dir / f"{slug}.sha256").write_text(f"{report_sha}\n", encoding="utf-8")

            if args.format == "markdown":
                sys.stdout.write("\n---\n\n".join(markdowns))
            else:
                payload = (
                    summaries[0]
                    if len(summaries) == 1
                    else {
                        "organization_id": args.org_id,
                        "execution_mode": "SIMULATION",
                        "overall_decision": "PROMOTE" if all_passed else "BLOCK_RELEASE",
                        "suites": summaries,
                    }
                )
                sys.stdout.write(json.dumps(payload, indent=2) + "\n")
            return EXIT_OK if all_passed else EXIT_GATE_FAILED

        if args.command == "compare":
            _check_role_permission(args.role, Permission.RELIABILITY_LAB_READ)
            base_path = _validate_safe_path(args.baseline, must_exist=True)
            cand_path = _validate_safe_path(args.candidate, must_exist=True)
            base_rep = _load_report_json(base_path)
            cand_rep = _load_report_json(cand_path)

            diff = compute_regression_diff(
                baseline_run_id=str(base_rep.get("run_id", "baseline")),
                candidate_run_id=str(cand_rep.get("run_id", "candidate")),
                baseline_score=float(base_rep.get("overall_score", 0.0)),
                candidate_score=float(cand_rep.get("overall_score", 0.0)),
                baseline_pass_rate=float(base_rep.get("pass_rate", 0.0)),
                candidate_pass_rate=float(cand_rep.get("pass_rate", 0.0)),
                baseline_cases={
                    str(c["case_key"]): (str(c["status"]), float(c["score"]))
                    for c in base_rep.get("cases", [])
                },
                candidate_cases={
                    str(c["case_key"]): (str(c["status"]), float(c["score"]))
                    for c in cand_rep.get("cases", [])
                },
                baseline_metrics=dict(base_rep.get("metrics_summary") or {}),
                candidate_metrics=dict(cand_rep.get("metrics_summary") or {}),
            )
            sys.stdout.write(json.dumps(redact_sensitive_data(diff), indent=2) + "\n")
            return EXIT_GATE_FAILED if diff["has_regression"] else EXIT_OK

        return EXIT_USAGE_ERROR
    except PermissionError as exc:
        sys.stderr.write(f"UNAUTHORIZED: {exc}\n")
        return EXIT_UNAUTHORIZED
    except (_CLIValidationError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"ERROR: {exc}\n")
        return EXIT_USAGE_ERROR


def main() -> None:
    raise SystemExit(run_cli())


if __name__ == "__main__":
    main()
