# PROMPT-007 — Provider-Independent LLM Integration (`SimulationLLMProvider` & Official `google-genai`)

- **Verification Status:** `PARTIAL` — `SimulationLLMProvider`, `resolve_llm_provider`, missing-credential error handling, structured Pydantic validation, and SDK import (`google-genai==1.75.0`) are **VERIFIED** locally on SQLite + pytest (`test_agents.py`, `test_stage4_e2e_acceptance.py`). Live external Gemini network generation (`GeminiLLMProvider.generate`) is **PENDING** explicit owner API key & live quota verification.
- **Applies To:** NEXORA Module 5 (`backend/app/modules/agents/providers.py`)

---

## 1. Purpose
Design and implement a provider-independent LLM interface that defaults safely to deterministic offline simulation (`SIMULATION`), integrates the official `google-genai` SDK (`genai.Client`) for optional live Gemini execution, validates structured JSON outputs with Pydantic, and **never** silently falls back from a misconfigured real provider to simulation.

## 2. Inputs & Variables
- `{{provider_name}}`: `"simulation"` (default) or `"gemini"`
- `{{model_name}}`: e.g. `"nexora-sim-deterministic-v1"` or `"gemini-2.5-flash"`
- `{{output_schema_name}}`: optional `"generic_answer"` | `"specialist_report"`
- `{{gemini_api_key_env}}`: server-side environment variable (`GEMINI_API_KEY`, never committed or sent to browser)

## 3. Non-Negotiable Guardrails
1. Use `from google import genai` (`google-genai`), never the deprecated `google-generativeai` library.
2. External LLM calls must remain disabled by default (`LLM_PROVIDER=simulation`).
3. If `gemini` is explicitly requested without a valid `GEMINI_API_KEY`, fail fast with HTTP 422 (`ProviderConfigurationError`) and log the failed attempt — never return fake Gemini output or fall back to simulation silently.
4. Always tag responses with `provider` and `execution_mode` (`SIMULATION` vs `LIVE`).

## 4. Reusable Implementation Prompt
> Implement an async `LLMProvider` Protocol in Python 3.12 with `LLMRequest` and `LLMResponse` dataclasses, Pydantic structured-output schemas, a zero-network `SimulationLLMProvider`, and a `GeminiLLMProvider` wrapping `google.genai.Client` via `asyncio.to_thread`. Implement an explicit `resolve_llm_provider(provider_name, settings)` factory that raises a domain HTTP 422 configuration error when `gemini` is selected without valid credentials. Write unit tests verifying: (a) missing credentials return 422 without fallback, (b) invalid provider names are rejected, (c) structured outputs validate against Pydantic schemas, and (d) monkeypatching `google.genai.Client` proves zero external network calls occur during offline tests.

## 5. Verification Checklist
- [x] `SimulationLLMProvider` deterministic offline responses pass (`test_agents.py`)
- [x] Missing `GEMINI_API_KEY` returns HTTP 422 and logs `FAILED`/`UNCONFIGURED` (`test_agents.py`)
- [x] `google-genai` SDK imports cleanly (`from google import genai`)
- [ ] Live `GeminiLLMProvider` call verified against real Google AI Studio quota (requires owner approval & key)

## 6. Known Limitations
- Google AI Studio free-tier limits, model availability, and pricing vary by region and account; verify current Google terms before enabling `LIVE` traffic.
- Never send PII to Gemini Free Tier accounts where prompts may be used for product improvement.

## 7. Türkçe Kullanım Rehberi
1. Yerel geliştirme ve otomatik testlerde varsayılan `LLM_PROVIDER=simulation` ayarını koruyun; harici ağ çağrısı yapılmaz.
2. Gerçek Gemini kullanmak istediğinizde `.env` dosyasına (asla Git'e eklemeden) geçerli `GEMINI_API_KEY` girin ve ajan yapılandırmasında sağlayıcıyı açıkça `gemini` seçin.
3. Anahtar eksikse sistem sahte yanıt üretmez; açık `422` yapılandırma hatası döner.
