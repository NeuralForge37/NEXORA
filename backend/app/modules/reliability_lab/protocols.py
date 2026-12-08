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
