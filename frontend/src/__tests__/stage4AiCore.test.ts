import { describe, expect, it } from "vitest";
import type {
  AIAgent,
  CapabilityItem,
  EvalRun,
  RAGAnswerResult,
} from "../shared/types/api";

describe("Stage 4 AI Core frontend contracts", () => {
  it("keeps SIMULATION_BASED evaluations honestly distinguished from REAL_PROVIDER", () => {
    const run: EvalRun = {
      id: "run-1",
      organization_id: "org-1",
      dataset_id: "ds-1",
      agent_id: null,
      prompt_template_id: "tpl-1",
      prompt_version_number: 1,
      provider: "simulation",
      evaluation_category: "SIMULATION_BASED",
      disclaimer: "SIMULATION_BASED evaluation does NOT prove real external LLM accuracy.",
      total_cases: 2,
      passed_cases: 2,
      failed_cases: 0,
      pass_rate: 100,
      summary_metrics: { is_simulation_only: true },
      created_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
      results: [],
    };
    expect(run.evaluation_category).toBe("SIMULATION_BASED");
    expect(run.disclaimer).toContain("NOT prove real external LLM accuracy");
  });

  it("models honest NO_RELEVANT_RESULTS state and citations for Document Intelligence", () => {
    const emptyAnswer: RAGAnswerResult = {
      status: "NO_RELEVANT_RESULTS",
      question: "Unknown topic",
      answer: "No relevant authorized documents matched your question.",
      provider: "simulation",
      model_name: "nexora-sim-deterministic-v1",
      execution_mode: "SIMULATION",
      citations: [],
      prompt_injection_boundary_triggered: false,
      limitations: ["Zero authorized chunks met the minimum relevance threshold."],
    };
    expect(emptyAnswer.status).toBe("NO_RELEVANT_RESULTS");
    expect(emptyAnswer.citations).toHaveLength(0);
  });

  it("represents Stage 4 AI capabilities with works_offline and SIMULATION availability", () => {
    const cap: CapabilityItem = {
      key: "ai-agent-engine",
      title: "AI Agent Engine & Controlled Tool Calling",
      category: "AI Operations",
      business_problem: "Controlled AI automation",
      stage_target: "Stage 4 (Operational in SIMULATION)",
      status: "ACTIVE",
      availability_state: "SIMULATION",
      supported_modes: ["SIMULATION", "LIVE"],
      active_mode: "SIMULATION",
      works_offline: true,
      route_path: "/agents",
      required_permissions: ["agents:read", "agents:manage", "agents:run"],
      required_integrations: ["SimulationLLMProvider"],
      prerequisites: [{ label: "Active workspace created", met: true }],
      technical_details: { modules: ["Module 5: AI Agent Engine"] },
    };
    const agent: AIAgent = {
      id: "agent-1",
      organization_id: "org-1",
      workspace_id: "ws-1",
      name: "Ops Coordinator",
      role_type: "COORDINATOR",
      description: "Bounded coordinator",
      provider: "simulation",
      model_name: "nexora-sim-deterministic-v1",
      prompt_template_id: null,
      system_instructions: "Stay within scope.",
      allowed_tools: ["rag_search_knowledge"],
      max_rounds: 3,
      max_tool_calls: 5,
      timeout_seconds: 20,
      output_schema_name: "generic_answer",
      status: "ACTIVE",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    expect(cap.works_offline).toBe(true);
    expect(cap.availability_state).toBe("SIMULATION");
    expect(agent.role_type).toBe("COORDINATOR");
  });
});
