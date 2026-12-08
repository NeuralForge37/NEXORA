"""Tests for Module 19 (Data Management): CSV validation, rollback, formula injection, security, RBAC."""

from __future__ import annotations

import json

import pytest
from httpx import AsyncClient

from app.modules.data_management.csv_security import sanitize_csv_cell
from tests.conftest import register_org_admin


@pytest.mark.simulation
@pytest.mark.security
def test_csv_formula_injection_sanitizer_neutralizes_dangerous_prefixes() -> None:
    assert sanitize_csv_cell("=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_csv_cell("+1+1").startswith("'")
    assert sanitize_csv_cell("-2+3").startswith("'")
    assert sanitize_csv_cell("@SUM(A1:A2)").startswith("'")
    assert sanitize_csv_cell("  =HYPERLINK(\"http://evil\")").startswith("'")
    assert sanitize_csv_cell("Normal Corp") == "Normal Corp"


@pytest.mark.simulation
@pytest.mark.security
async def test_csv_upload_security_preview_transactional_rollback_and_formula_safe_export(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="data@nexora.test", organization_name="Data Corp")
    headers = {"Authorization": f"Bearer {admin['tokens']['access_token']}"}

    # 1. Path traversal filename rejected (422)
    bad_path = await client.post(
        "/api/v1/data/import/preview",
        headers=headers,
        data={"entity_type": "crm_companies"},
        files={"file": ("../../evil.csv", b"name\nAcme\n", "text/csv")},
    )
    assert bad_path.status_code == 422

    # 2. Fake binary EXE masquerading as .csv rejected via magic-byte check (422)
    fake_exe = await client.post(
        "/api/v1/data/import/preview",
        headers=headers,
        data={"entity_type": "crm_companies"},
        files={"file": ("payload.csv", b"MZ\x90\x00\x03\x00binary", "text/csv")},
    )
    assert fake_exe.status_code == 422

    # 3. Preview with column mapping & row validation
    csv_mixed = b"CompanyTitle,WebDomain\nValid Co,valid.test\nA,short-name.test\n"
    mapping = json.dumps({"CompanyTitle": "name", "WebDomain": "domain"})
    preview = await client.post(
        "/api/v1/data/import/preview",
        headers=headers,
        data={"entity_type": "crm_companies", "column_mapping": mapping},
        files={"file": ("companies.csv", csv_mixed, "text/csv")},
    )
    assert preview.status_code == 200
    pdata = preview.json()["data"]
    assert pdata["total_rows"] == 2
    assert pdata["valid_rows"] == 1
    assert pdata["error_rows"] == 1

    # 4. Transactional commit with 1 invalid row -> ROLLED_BACK, 0 companies inserted!
    rollback_commit = await client.post(
        "/api/v1/data/import/commit",
        headers=headers,
        data={
            "entity_type": "crm_companies",
            "column_mapping": mapping,
            "transactional": "true",
        },
        files={"file": ("companies.csv", csv_mixed, "text/csv")},
    )
    assert rollback_commit.status_code == 200
    assert rollback_commit.json()["data"]["status"] == "ROLLED_BACK"
    assert rollback_commit.json()["data"]["imported_rows"] == 0
    assert len((await client.get("/api/v1/crm/companies", headers=headers)).json()["data"]) == 0

    # 5. Valid CSV commit including a formula-looking company name -> imported safely, exported neutralized!
    csv_valid = b"name,domain,industry\n=HYPERLINK(\"http://bad\"),bad.test,Security\nBeta Co,beta.test,Cloud\n"
    ok_commit = await client.post(
        "/api/v1/data/import/commit",
        headers=headers,
        data={"entity_type": "crm_companies", "transactional": "true"},
        files={"file": ("valid.csv", csv_valid, "text/csv")},
    )
    assert ok_commit.status_code == 200
    assert ok_commit.json()["data"]["status"] == "COMPLETED"
    assert ok_commit.json()["data"]["imported_rows"] == 2

    # Re-importing same file with SKIP skips duplicates without overwriting
    skip_commit = await client.post(
        "/api/v1/data/import/commit",
        headers=headers,
        data={"entity_type": "crm_companies", "duplicate_strategy": "SKIP"},
        files={"file": ("valid.csv", csv_valid, "text/csv")},
    )
    assert skip_commit.json()["data"]["imported_rows"] == 0
    assert skip_commit.json()["data"]["skipped_rows"] == 2

    # Export CSV -> formula cell MUST be prefixed with single quote "'"
    export_resp = await client.get("/api/v1/data/export/crm_companies", headers=headers)
    assert export_resp.status_code == 200
    assert export_resp.headers["content-type"].startswith("text/csv")
    assert "'=HYPERLINK" in export_resp.text

    # 6. Export RBAC: VIEWER denied export (403)
    await client.post(
        "/api/v1/organizations/members",
        headers=headers,
        json={
            "email": "viewer@data.test",
            "full_name": "Data Viewer",
            "password": "ViewerPass123!",
            "role": "VIEWER",
        },
    )
    v_login = await client.post(
        "/api/v1/auth/login", json={"email": "viewer@data.test", "password": "ViewerPass123!"}
    )
    v_headers = {"Authorization": f"Bearer {v_login.json()['data']['tokens']['access_token']}"}
    assert (await client.get("/api/v1/data/export/crm_companies", headers=v_headers)).status_code == 403
