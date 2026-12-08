# PROMPT-010 — Versioned Prompt Engineering Studio

- **Verification Status:** `VERIFIED` (SQLite + pytest + Vitest + Vite build — `test_prompts.py`, `test_stage4_e2e_acceptance.py`)
- **Applies To:** NEXORA Module 7 (`backend/app/modules/prompts/`, `frontend/src/modules/prompts/PromptStudioPage.tsx`)

---

## 1. Purpose
Provide a tenant-isolated Prompt Engineering Studio supporting versioned prompt templates, immutable published releases, secret-leak prevention, data-only `{{variable}}` validation/rendering, unified diffs, and controlled preview/test execution.

## 2. Inputs & Variables
- `{{name}}`, `{{slug}}` (unique per org), `{{category}}`, `{{template_text}}`
- `{{variables_schema}}`: `{ "<var>": { "required": true, "default": null, "max_length": 500 } }`

## 3. Non-Negotiable Guardrails
1. **Immutability:** Once a version transitions from `DRAFT` to `PUBLISHED` (`prompts:publish` permission), any attempt to edit it returns HTTP `409 Conflict`; changes require creating a new draft version.
2. **No secrets in prompts:** Reject API key / token / private key patterns (`AIza...`, `sk-...`, `ghp_...`, `AKIA...`, `BEGIN PRIVATE KEY`) with HTTP `422`.
3. **Data-only rendering:** Support only `{{variable_name}}` placeholders; reject Jinja control tags (`{% ... %}`) and Python `eval`/`exec`/`__import__` patterns.

## 4. Reusable Implementation Prompt
> Implement a tenant-isolated Prompt Engineering Studio (`prompt_templates`, `prompt_versions`) supporting draft creation, draft editing, RBAC-gated publishing (`prompts:publish`) that makes published versions immutable (`409 Conflict` on mutation), secret & code-tag rejection, strict `{{variable}}` schema validation and rendering, `difflib.unified_diff` version comparison with added/removed variable detection, and explicit simulation/Gemini test execution with audit logging.

## 5. Verification Checklist
- [x] Secret patterns and Jinja code tags rejected with 422 (`test_prompts.py`)
- [x] Published versions immutable (`409 Conflict` on PATCH) (`test_prompts.py`)
- [x] Diff comparison returns unified diff + added/removed variables (`test_prompts.py`)
- [x] Missing required variables rejected; defaults applied safely (`test_prompts.py`)
- [x] Cross-tenant access returns 404 (`test_prompts.py`)

## 6. Known Limitations
- Test runs default to `SimulationLLMProvider` unless `gemini` is explicitly configured with `GEMINI_API_KEY`.

## 7. Türkçe Kullanım Rehberi
1. `/prompts` ekranında yeni bir şablon oluşturun (`v1 DRAFT`).
2. `{{degisken}}` yer tutucularını kullanın; API anahtarı veya kod blokları eklemeyin.
3. Şablonu doğruladıktan sonra **Publish** ile yayınlayın. Yayınlanan sürümler değiştirilemez; değişiklik için yeni taslak sürüm (`v2`) oluşturup farkı (diff) karşılaştırın.
