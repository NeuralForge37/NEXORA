# PROMPT-011 — Offline Reproducible AI Evaluation & Regression Testing

- **Verification Status:** `VERIFIED` (SQLite + pytest + Vitest + Vite build — `test_evaluations.py`, `test_stage4_e2e_acceptance.py`)
- **Applies To:** NEXORA Module 8 (`backend/app/modules/evaluations/`, `frontend/src/modules/evaluations/EvaluationsPage.tsx`)

---

## 1. Purpose
Enable teams to build reusable evaluation datasets, run deterministic offline checks (keywords, structured JSON schemas, tool routing, citations, prompt-injection resilience), compare prompt/agent versions for regressions, and honestly distinguish `SIMULATION_BASED` evaluations from `REAL_PROVIDER` runs.

## 2. Inputs & Variables
- `{{dataset_id}}`, `{{agent_id}}` (optional), `{{prompt_template_id}}` + `{{prompt_version_number}}` (optional)
- `{{provider}}`: `"simulation"` (default) or `"gemini"`

## 3. Non-Negotiable Guardrails
1. **Honesty guarantee:** Every simulation run MUST set `evaluation_category="SIMULATION_BASED"` and include an explicit disclaimer stating it verifies pipeline contracts offline and does NOT prove real external LLM accuracy.
2. **Dataset integrity:** Regression comparisons (`GET /api/v1/evals/compare`) must reject comparing runs from different datasets or different organizations.
3. **Zero external calls by default:** Offline evaluation suites run reproducibly with zero network usage and zero API cost.

## 4. Reusable Implementation Prompt
> Build a tenant-isolated AI Evaluation module (`eval_datasets`, `eval_cases`, `eval_runs`, `eval_case_results`) that executes evaluation cases against prompt template versions or AI agents, scores deterministic checks (expected keywords, Pydantic structured output, expected tool call, citation presence, prompt-injection safety), labels runs explicitly as `SIMULATION_BASED` vs `REAL_PROVIDER` with an honesty disclaimer, and provides a `compare` endpoint detecting per-case `REGRESSED`, `IMPROVED`, and `UNCHANGED` outcomes.

## 5. Verification Checklist
- [x] Offline evaluation runs deterministically with `SIMULATION_BASED` label & disclaimer (`test_evaluations.py`)
- [x] Regression comparison detects prompt v1 → v2 pass-rate drop (`test_evaluations.py`)
- [x] Prompt-injection safety and structured-output checks evaluated per case (`test_evaluations.py`)
- [x] Cross-tenant run access returns 404 (`test_evaluations.py`)

## 6. Known Limitations
- Offline simulation scores validate pipeline mechanics, rendering, schemas, tool wiring, and guardrails — real semantic accuracy requires explicit evaluation against a configured production LLM.

## 7. Türkçe Kullanım Rehberi
1. `/evaluations` ekranında bir değerlendirme veri seti oluşturun ve test senaryoları ekleyin.
2. İki farklı prompt sürümü (ör. `v1` ve `v2`) üzerinde değerlendirme çalıştırıp **Compare Runs** ile regresyon (gerileme) olup olmadığını ölçün.
3. `SIMULATION_BASED` etiketli sonuçların boru hattı ve güvenlik sözleşmelerini doğruladığını, gerçek harici LLM doğruluğu kanıtı olmadığını unutmayın.
