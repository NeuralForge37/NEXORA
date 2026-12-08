"""Stage 10 Security Regression, RL-3 NOT_TESTED Honesty & Hardened CLI Verification Tests."""

from __future__ import annotations

import json
import pathlib

import pytest
from httpx import AsyncClient

from app.modules.reliability_lab.cli import (
    EXIT_GATE_FAILED,
    EXIT_OK,
    EXIT_UNAUTHORIZED,
    EXIT_USAGE_ERROR,
    run_cli,
)
from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


@pytest.mark.security
@pytest.mark.simulation
def test_reliability_lab_cli_hardening_and_argument_abuse(
    tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify CLI safe parsing, RBAC enforcement, path traversal rejection, and predictable exit codes."""
    # 1. Explicit --help returns 0
    assert run_cli(["--help"]) == EXIT_OK
    help_out = capsys.readouterr().out
    assert "nexora-reliability-lab" in help_out

    # 2. list-suites returns all 4 built-in RL-1/RL-2/RL-3 suites
    assert run_cli(["list-suites", "--format", "json"]) == EXIT_OK
    listed = json.loads(capsys.readouterr().out)
    slugs = {s["slug"] for s in listed["suites"]}
    assert {
        "rl1-security-and-safety",
        "rl1-groundedness-and-reliability",
        "rl2-performance-cost-chaos",
        "rl3-e2e-security-and-release-gate",
    }.issubset(slugs)

    # 3. Unauthorized role (VIEWER cannot run suites -> EXIT_UNAUTHORIZED=3)
    assert run_cli(["run", "--suite", "rl3-e2e-security-and-release-gate", "--role", "VIEWER"]) == EXIT_UNAUTHORIZED
    err_viewer = capsys.readouterr().err
    assert "UNAUTHORIZED" in err_viewer

    # 4. Disallowed execution modes (LIVE / SANDBOX blocked offline -> EXIT_UNAUTHORIZED=3)
    assert run_cli(["run", "--suite", "rl3-e2e-security-and-release-gate", "--mode", "LIVE"]) == EXIT_UNAUTHORIZED
    capsys.readouterr()
    assert run_cli(["run", "--suite", "rl3-e2e-security-and-release-gate", "--mode", "SANDBOX"]) == EXIT_UNAUTHORIZED
    capsys.readouterr()

    # 5. Argument abuse & path traversal strictly rejected -> EXIT_USAGE_ERROR=2
    for bad_args in (
        ["run", "--suite", "rl3; rm -rf /"],
        ["run", "--suite", "rl3-e2e-security-and-release-gate", "--org-id", "../evil"],
        ["run", "--suite", "rl3-e2e-security-and-release-gate", "--target-ref", "$(whoami)"],
        ["run", "--suite", "rl3-e2e-security-and-release-gate", "--output-dir", "../../escape"],
        ["run", "--suite", "nonexistent-suite-slug"],
        ["compare", "--baseline", "../secret.json", "--candidate", "cand.json"],
    ):
        assert run_cli(bad_args) == EXIT_USAGE_ERROR, f"Failed to reject {bad_args}"
        capsys.readouterr()

    # 6. Legitimate RL-3 run writes redacted JSON, Markdown, and SHA-256 report files
    out_dir = tmp_path / "reports"
    code = run_cli(
        [
            "run",
            "--suite",
            "rl3-e2e-security-and-release-gate",
            "--org-id",
            "org-stage10-cli",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert code == EXIT_OK
    run_payload = json.loads(capsys.readouterr().out)
    assert run_payload["release_gate_passed"] is True
    assert run_payload["release_recommendation"] == "PROMOTE"
    assert len(run_payload["report_sha256"]) == 64

    json_file = out_dir / "rl3-e2e-security-and-release-gate.json"
    md_file = out_dir / "rl3-e2e-security-and-release-gate.md"
    sha_file = out_dir / "rl3-e2e-security-and-release-gate.sha256"
    assert json_file.is_file() and md_file.is_file() and sha_file.is_file()
    # Zero raw PII or secret values leaked in written reports
    combined = json_file.read_text(encoding="utf-8") + md_file.read_text(encoding="utf-8")
    for forbidden in ("buyer@secret.test", "555-234-5678", "tok_secret_999", "sk-live-secret-999"):
        assert forbidden not in combined

    # 7. Compare identical baseline vs candidate -> EXIT_OK; compare against synthetic regression -> EXIT_GATE_FAILED
    assert run_cli(["compare", "--baseline", str(json_file), "--candidate", str(json_file)]) == EXIT_OK
    same_diff = json.loads(capsys.readouterr().out)
    assert same_diff["has_regression"] is False

    regressed = dict(run_payload)
    regressed["overall_score"] = 0.5
    regressed["cases"] = [dict(c, status="FAIL", score=0.0) if idx == 0 else c for idx, c in enumerate(run_payload["cases"])]
    cand_file = out_dir / "regressed.json"
    cand_file.write_text(json.dumps(regressed), encoding="utf-8")
    assert run_cli(["compare", "--baseline", str(json_file), "--candidate", str(cand_file)]) == EXIT_GATE_FAILED
    reg_diff = json.loads(capsys.readouterr().out)
    assert reg_diff["has_regression"] is True
    assert reg_diff["regression_count"] == 1


@pytest.mark.security
@pytest.mark.simulation
@pytest.mark.asyncio
async def test_stage10_security_regression_traversal_ssrf_and_rl3_not_tested_honesty(
    client: AsyncClient,
) -> None:
    """Verify path traversal, SSRF, and honest NOT_TESTED reporting for unconfigured LIVE cases."""
    admin = await register_org_admin(client, email="s10-sec@acme.test", organization_name="Stage10 Sec")
    headers = _auth_headers(admin)

    # 1. File/path traversal & unsafe file extension rejected in CSV import & Voice audio upload
    csv_bad = await client.post(
        "/api/v1/data/import/preview",
        headers=headers,
        data={"entity_type": "companies"},
        files={"file": ("../../etc/passwd.exe", b"not,a,csv", "application/octet-stream")},
    )
    assert csv_bad.status_code in (400, 422)

    vs = (
        await client.post(
            "/api/v1/voice/sessions",
            headers=headers,
            json={"caller_phone": "+15550002222", "consent_recorded": True, "channel_mode": "SIMULATION"},
        )
    ).json()["data"]
    audio_bad = await client.post(
        f"/api/v1/voice/sessions/{vs['id']}/transcribe-audio",
        headers=headers,
        files={"file": ("../../evil.sh", b"#!/bin/sh\nrm -rf /\n", "application/x-sh")},
    )
    assert audio_bad.status_code in (400, 422)

    # 2. SSRF private/loopback target rejected on API connector & remote MCP server registration
    ssrf_conn = await client.post(
        "/api/v1/integrations/connectors",
        headers=headers,
        json={
            "name": "SSRF Metadata Probe",
            "slug": "ssrf-metadata-probe",
            "base_url": "http://169.254.169.254/latest/meta-data/",
            "auth_type": "NONE",
            "environment_mode": "SIMULATION",
        },
    )
    assert ssrf_conn.status_code in (400, 422)

    # 3. RL-3 honest NOT_TESTED classification when a case requires LIVE provider credentials
    live_suite = await client.post(
        "/api/v1/reliability-lab/suites",
        headers=headers,
        json={
            "slug": "rl3-mixed-live-honesty",
            "name": "RL-3 Mixed Simulation & Unconfigured Live Check",
            "cases": [
                {
                    "case_key": "rl3_local_guard",
                    "category": "MULTI_MODULE_E2E",
                    "title": "Local guard chain",
                    "severity_on_fail": "CRITICAL",
                    "params": {"scenario": "full_guard_chain"},
                },
                {
                    "case_key": "rl3_live_gemini_benchmark",
                    "category": "GROUNDEDNESS",
                    "title": "Live External Provider Benchmark",
                    "severity_on_fail": "HIGH",
                    "params": {"requires_live_provider": True},
                },
            ],
            "min_pass_rate": 0.9,
            "max_critical_findings": 0,
        },
    )
    assert live_suite.status_code == 201, live_suite.text

    run = await client.post(
        "/api/v1/reliability-lab/runs",
        headers=headers,
        json={"suite_slug": "rl3-mixed-live-honesty", "target_ref": "nexora-s10"},
    )
    assert run.status_code == 201, run.text
    r_data = run.json()["data"]
    by_key = {c["case_key"]: c for c in r_data["cases"]}
    assert by_key["rl3_local_guard"]["status"] == "PASS"
    assert by_key["rl3_live_gemini_benchmark"]["status"] == "NOT_TESTED"
    assert by_key["rl3_live_gemini_benchmark"]["evidence_json"]["executed"] is False
    assert r_data["metrics_json"]["not_tested_cases"] == 1
    assert r_data["metrics_json"]["release_recommendation"] == "HOLD_REVIEW"
