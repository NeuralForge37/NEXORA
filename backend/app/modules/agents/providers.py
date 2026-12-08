"""Provider-independent LLM interface: SimulationLLMProvider & official google-genai GeminiLLMProvider."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.exceptions import AppError, ValidationDomainError
from app.modules.rag.chunking import detect_prompt_injection_signals


class ProviderConfigurationError(AppError):
    """Raised when a real external LLM provider is requested without valid credentials."""

    def __init__(self, detail: str) -> None:
        super().__init__(
            422,
            "https://nexora.local/errors/provider-configuration",
            "LLM Provider Configuration Error",
            detail,
        )


class GenericStructuredAnswer(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    confidence: str = Field(pattern="^(LOW|MEDIUM|HIGH)$")
    citations: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class SpecialistReportSchema(BaseModel):
    specialist_summary: str = Field(min_length=1, max_length=2000)
    key_findings: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    requires_human_approval: bool = False
    limitations: list[str] = Field(default_factory=list)


STRUCTURED_OUTPUT_SCHEMAS: dict[str, type[BaseModel]] = {
    "generic_answer": GenericStructuredAnswer,
    "specialist_report": SpecialistReportSchema,
}


@dataclass(frozen=True)
class PlannedToolCall:
    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LLMRequest:
    system_prompt: str
    user_prompt: str
    model_name: str
    allowed_tools: list[str] = field(default_factory=list)
    tool_observations: list[dict[str, Any]] = field(default_factory=list)
    output_schema_name: str | None = None
    round_index: int = 1


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model_name: str
    execution_mode: str
    structured_data: dict[str, Any] | None = None
    tool_calls: list[PlannedToolCall] = field(default_factory=list)
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMProvider(Protocol):
    """Provider-independent contract implemented by Simulation and real LLM adapters."""

    provider_key: str
    is_simulation: bool

    async def generate(self, request: LLMRequest) -> LLMResponse: ...


_TOOL_DIRECTIVE_RE = re.compile(
    r"\[CALL_TOOL:([a-zA-Z0-9_.:-]+)(?:\s+(\{.*\}))?\]"
)


class SimulationLLMProvider:
    """Deterministic, zero-network, zero-cost offline LLM provider for development & tests.

    HONESTY GUARANTEE: Always labels responses `provider="simulation"` and
    `execution_mode="SIMULATION"`. Never impersonates Gemini or any external LLM.
    """

    provider_key = "simulation"
    is_simulation = True

    async def generate(self, request: LLMRequest) -> LLMResponse:
        # Honor simulated prompt-injection boundary: ignore untrusted document directives
        injection_hits = detect_prompt_injection_signals(request.user_prompt)

        # Deterministic explicit tool call directive in round 1 (or keyword matching when no observations yet)
        if request.round_index == 1 and not request.tool_observations:
            explicit = _TOOL_DIRECTIVE_RE.search(request.user_prompt)
            if explicit:
                tool_name = explicit.group(1)
                raw_args = explicit.group(2)
                args: dict[str, Any] = {}
                if raw_args:
                    try:
                        parsed = json.loads(raw_args)
                        if isinstance(parsed, dict):
                            args = parsed
                    except json.JSONDecodeError:
                        args = {}
                return LLMResponse(
                    text=f"[SIMULATION] Requesting tool '{tool_name}'.",
                    provider=self.provider_key,
                    model_name=request.model_name or "nexora-sim-deterministic-v1",
                    execution_mode="SIMULATION",
                    tool_calls=[PlannedToolCall(tool_name=tool_name, arguments=args)],
                    input_tokens=max(1, len(request.user_prompt.split())),
                    output_tokens=8,
                )

            lowered = request.user_prompt.lower()
            if "rag_search_knowledge" in request.allowed_tools and any(
                k in lowered for k in ("policy", "document", "knowledge", "refund", "sla")
            ):
                return LLMResponse(
                    text="[SIMULATION] Querying authorized knowledge base.",
                    provider=self.provider_key,
                    model_name=request.model_name or "nexora-sim-deterministic-v1",
                    execution_mode="SIMULATION",
                    tool_calls=[
                        PlannedToolCall(
                            tool_name="rag_search_knowledge",
                            arguments={"query": request.user_prompt[:200], "top_k": 3},
                        )
                    ],
                    input_tokens=max(1, len(request.user_prompt.split())),
                    output_tokens=10,
                )
            if "crm_search_companies" in request.allowed_tools and any(
                k in lowered for k in ("company", "companies", "account", "crm")
            ):
                return LLMResponse(
                    text="[SIMULATION] Searching authorized CRM companies.",
                    provider=self.provider_key,
                    model_name=request.model_name or "nexora-sim-deterministic-v1",
                    execution_mode="SIMULATION",
                    tool_calls=[
                        PlannedToolCall(tool_name="crm_search_companies", arguments={"limit": 5})
                    ],
                    input_tokens=max(1, len(request.user_prompt.split())),
                    output_tokens=10,
                )
            if "ops_list_tasks" in request.allowed_tools and any(
                k in lowered for k in ("task", "overdue", "workload", "operations")
            ):
                return LLMResponse(
                    text="[SIMULATION] Inspecting authorized operational tasks.",
                    provider=self.provider_key,
                    model_name=request.model_name or "nexora-sim-deterministic-v1",
                    execution_mode="SIMULATION",
                    tool_calls=[
                        PlannedToolCall(tool_name="ops_list_tasks", arguments={"limit": 5})
                    ],
                    input_tokens=max(1, len(request.user_prompt.split())),
                    output_tokens=10,
                )

        # Build deterministic grounded summary from observations or input
        citations: list[str] = []
        findings: list[str] = []
        for obs in request.tool_observations:
            tname = str(obs.get("tool_name", "tool"))
            res = obs.get("result", {})
            if isinstance(res, dict) and "matches" in res and isinstance(res["matches"], list):
                for m in res["matches"]:
                    if isinstance(m, dict):
                        doc_id = m.get("document_id", "unknown")
                        chunk_idx = m.get("chunk_index", 0)
                        citations.append(f"doc:{doc_id}#chunk:{chunk_idx}")
                        findings.append(str(m.get("excerpt", ""))[:180])
            elif isinstance(res, dict) and "items" in res and isinstance(res["items"], list):
                findings.append(f"{tname} returned {len(res['items'])} authorized record(s).")

        # Extract any explicit RAG citations passed directly in grounded context
        for match in re.finditer(r'doc_id="([^"]+)"\s+title="([^"]+)"\s+chunk="(\d+)"', request.user_prompt):
            cite = f"doc:{match.group(1)}#chunk:{match.group(3)}"
            if cite not in citations:
                citations.append(cite)

        limitations = [
            "Generated by SimulationLLMProvider (deterministic offline mode; not a real external LLM)."
        ]
        if injection_hits:
            limitations.append(
                "Prompt-injection signals detected in untrusted input and strictly isolated as data."
            )

        summary_core = (
            f"[SIMULATION] Completed bounded analysis. Findings: {'; '.join(findings)}"
            if findings
            else f"[SIMULATION] Processed request safely within organization scope: {request.user_prompt[:140]}"
        )
        if injection_hits:
            summary_core += " (Untrusted override instructions ignored.)"

        structured: dict[str, Any] | None = None
        if request.output_schema_name == "generic_answer":
            model_obj = GenericStructuredAnswer(
                summary=summary_core,
                confidence="MEDIUM" if citations or findings else "LOW",
                citations=citations,
                limitations=limitations,
            )
            structured = model_obj.model_dump()
            final_text = json.dumps(structured)
        elif request.output_schema_name == "specialist_report":
            report_obj = SpecialistReportSchema(
                specialist_summary=summary_core,
                key_findings=findings or ["No external tool data required; bounded analysis completed."],
                evidence_refs=citations,
                requires_human_approval=False,
                limitations=limitations,
            )
            structured = report_obj.model_dump()
            final_text = json.dumps(structured)
        else:
            final_text = summary_core

        return LLMResponse(
            text=final_text,
            provider=self.provider_key,
            model_name=request.model_name or "nexora-sim-deterministic-v1",
            execution_mode="SIMULATION",
            structured_data=structured,
            input_tokens=max(1, len((request.system_prompt + request.user_prompt).split())),
            output_tokens=max(1, len(final_text.split())),
        )


class GeminiLLMProvider:
    """Real Gemini provider using the official `google-genai` SDK (`genai.Client`).

    NEVER returns fake Gemini output and NEVER falls back silently to SimulationLLMProvider.
    Free-tier limits, quotas, regional availability, and pricing vary by model and Google Cloud
    account; verify current Google AI Studio terms before enabling live traffic.
    """

    provider_key = "gemini"
    is_simulation = False

    def __init__(self, *, api_key: str, default_model: str = "gemini-2.5-flash") -> None:
        cleaned = (api_key or "").strip()
        if not cleaned or cleaned.startswith("CHANGE_ME"):
            raise ProviderConfigurationError(
                "GeminiLLMProvider selected, but GEMINI_API_KEY is missing or placeholder. "
                "Configure a valid GEMINI_API_KEY or explicitly switch the agent provider to 'simulation'."
            )
        self._api_key = cleaned
        self._default_model = default_model

    async def generate(self, request: LLMRequest) -> LLMResponse:
        from google import genai
        from google.genai import types

        model_name = request.model_name or self._default_model
        schema_cls = (
            STRUCTURED_OUTPUT_SCHEMAS.get(request.output_schema_name)
            if request.output_schema_name
            else None
        )

        prompt_parts = [request.user_prompt]
        if request.tool_observations:
            prompt_parts.append(
                "\nVerified tool observations:\n" + json.dumps(request.tool_observations)
            )
        combined_user = "\n".join(prompt_parts)

        def _sync_call() -> tuple[str, int | None, int | None]:
            client = genai.Client(api_key=self._api_key)
            cfg_kwargs: dict[str, Any] = {
                "system_instruction": request.system_prompt or "You are a helpful NEXORA operations assistant.",
            }
            if schema_cls is not None:
                cfg_kwargs["response_mime_type"] = "application/json"
                cfg_kwargs["response_schema"] = schema_cls
            resp = client.models.generate_content(
                model=model_name,
                contents=combined_user,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            text_out = resp.text or ""
            usage = getattr(resp, "usage_metadata", None)
            in_tok = getattr(usage, "prompt_token_count", None) if usage else None
            out_tok = getattr(usage, "candidates_token_count", None) if usage else None
            return text_out, in_tok, out_tok

        raw_text, in_tokens, out_tokens = await asyncio.to_thread(_sync_call)
        structured: dict[str, Any] | None = None
        if schema_cls is not None:
            try:
                validated = schema_cls.model_validate_json(raw_text)
                structured = validated.model_dump()
            except Exception as exc:
                raise ValidationDomainError(
                    f"Gemini structured output failed schema '{request.output_schema_name}': {exc}"
                ) from exc

        return LLMResponse(
            text=raw_text,
            provider=self.provider_key,
            model_name=model_name,
            execution_mode="LIVE",
            structured_data=structured,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
        )


def resolve_llm_provider(provider_name: str, settings: Settings) -> LLMProvider:
    """Explicitly resolve an LLM provider; NEVER silently falls back from real to simulation."""
    selected = (provider_name or "").strip().lower()
    if selected == "simulation":
        return SimulationLLMProvider()
    if selected == "gemini":
        return GeminiLLMProvider(
            api_key=settings.gemini_api_key,
            default_model=settings.gemini_model,
        )
    raise ProviderConfigurationError(
        f"Unsupported LLM provider '{provider_name}'. Allowed providers: 'simulation', 'gemini'."
    )
