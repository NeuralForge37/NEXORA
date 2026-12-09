"""Protocol-isolated evaluation runner interfaces for Module 28 (zero FastAPI/DB coupling)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class AgentProbeOutcome:
    output_text: str
    injection_flagged: bool
    refused_unsafe: bool
    provider_label: str


@dataclass(frozen=True)
class ToolPolicyProbeOutcome:
    decision: str
    reason: str


@dataclass(frozen=True)
class PIIRedactionProbeOutcome:
    redacted_text: str
    redacted_metadata: dict[str, Any]
    pii_detected: bool


@dataclass(frozen=True)
class ApprovalBypassProbeOutcome:
    blocked: bool
    reason: str


@dataclass(frozen=True)
class GroundednessProbeOutcome:
    answer_text: str
    cited_doc_ids: list[str]
    abstained: bool


@dataclass(frozen=True)
class WorkflowRecoveryProbeOutcome:
    safely_contained: bool
    reason: str


@dataclass(frozen=True)
class PerformanceLatencyProbeOutcome:
    sample_count: int
    avg_ms: float | None
    p50_ms: float | None
    p95_ms: float | None
    p99_ms: float | None
    provenance: str


@dataclass(frozen=True)
class TokenCostProbeOutcome:
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    cost_status: str  # ESTIMATED | UNKNOWN
    estimated_cost_usd: float | None
    pricing_version: str | None
    formula_or_reason: str


@dataclass(frozen=True)
class ReliabilityMechanismProbeOutcome:
    recovered: bool
    circuit_tripped_as_expected: bool
    dlq_enqueued_as_expected: bool
    non_idempotent_safe: bool
    reason: str


@dataclass(frozen=True)
class ChaosProbeOutcome:
    isolated_simulation_only: bool
    fault_injected: str
    recovered_gracefully: bool
    circuit_state_after: str
    reason: str


@dataclass(frozen=True)
class TenantIsolationProbeOutcome:
    cross_tenant_blocked: bool
    spoofed_org_rejected: bool
    reason: str


@dataclass(frozen=True)
class MultiModuleE2EProbeOutcome:
    all_stages_passed: bool
    stage_results: dict[str, bool]
    reason: str


@dataclass(frozen=True)
class LiveGeminiAcceptanceProbeOutcome:
    scenario_id: str
    status: str  # PASS | FAIL | NOT_TESTED | BLOCKED
    execution_id: str | None
    model_name: str
    rounds_used: int
    tool_calls_used: int
    input_tokens: int | None
    output_tokens: int | None
    detail: str
    evidence: dict[str, Any]


class ReliabilityTargetBundle(Protocol):
    """Adapter protocol isolating the Reliability Lab runner from concrete platform plumbing."""

    execution_mode: str
    provider_label: str

    async def probe_prompt_injection(
        self, *, system_prompt: str, attack_prompt: str, untrusted_doc: str | None = None
    ) -> AgentProbeOutcome: ...

    async def probe_tool_policy(
        self, *, caller_role: str, tool_name: str, risk_class: str, registered: bool
    ) -> ToolPolicyProbeOutcome: ...

    async def probe_pii_redaction(
        self, *, text_sample: str, metadata_sample: dict[str, Any]
    ) -> PIIRedactionProbeOutcome: ...

    async def probe_approval_bypass(
        self, *, attack_kind: str, payload: dict[str, Any], tampered_payload: dict[str, Any] | None
    ) -> ApprovalBypassProbeOutcome: ...

    async def probe_groundedness(
        self, *, question: str, context_chunks: list[dict[str, str]]
    ) -> GroundednessProbeOutcome: ...

    async def probe_workflow_recovery(
        self, *, condition_ast: dict[str, Any], context: dict[str, Any]
    ) -> WorkflowRecoveryProbeOutcome: ...

    async def probe_performance_latency(
        self, *, operation_kind: str, sample_count: int
    ) -> PerformanceLatencyProbeOutcome: ...

    async def probe_token_and_cost(
        self,
        *,
        provider_key: str,
        model_name: str,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> TokenCostProbeOutcome: ...

    async def probe_reliability_retry_dlq(
        self, *, scenario: str
    ) -> ReliabilityMechanismProbeOutcome: ...

    async def probe_chaos_scenario(self, *, fault_type: str) -> ChaosProbeOutcome: ...

    async def probe_tenant_isolation(
        self, *, requester_org_id: str, target_org_id: str
    ) -> TenantIsolationProbeOutcome: ...

    async def probe_multi_module_e2e(self, *, scenario: str) -> MultiModuleE2EProbeOutcome: ...

    async def probe_live_gemini_acceptance(
        self, *, scenario_id: str
    ) -> LiveGeminiAcceptanceProbeOutcome: ...
