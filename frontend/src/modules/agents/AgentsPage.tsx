import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import type {
  AgentExecution,
  AgentToolMeta,
  AIAgent,
  MultiAgentRun,
} from "../../shared/types/api";

export function AgentsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [agents, setAgents] = useState<AIAgent[]>([]);
  const [tools, setTools] = useState<AgentToolMeta[]>([]);
  const [executions, setExecutions] = useState<AgentExecution[]>([]);
  const [multiRuns, setMultiRuns] = useState<MultiAgentRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create agent form
  const [name, setName] = useState("");
  const [roleType, setRoleType] = useState<"GENERAL" | "COORDINATOR" | "SPECIALIST">("GENERAL");
  const [provider, setProvider] = useState<"simulation" | "gemini">("simulation");
  const [description, setDescription] = useState("");
  const [systemInstructions, setSystemInstructions] = useState(
    "Assist operations teams using only authorized organization data."
  );
  const [selectedTools, setSelectedTools] = useState<string[]>(["rag_search_knowledge"]);
  const [outputSchema, setOutputSchema] = useState<"" | "generic_answer" | "specialist_report">(
    "generic_answer"
  );

  // Single-agent execution form
  const [runAgentId, setRunAgentId] = useState("");
  const [runInput, setRunInput] = useState("");
  const [running, setRunning] = useState(false);

  // Multi-agent form
  const [coordId, setCoordId] = useState("");
  const [specIds, setSpecIds] = useState<string[]>([]);
  const [multiTask, setMultiTask] = useState("");
  const [maxDelegations, setMaxDelegations] = useState(2);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [agentsRes, toolsRes, execRes, multiRes] = await Promise.all([
        apiRequest<AIAgent[]>("/agents"),
        apiRequest<AgentToolMeta[]>("/agents/tools/catalog"),
        apiRequest<AgentExecution[]>("/agents/executions?limit=15"),
        apiRequest<MultiAgentRun[]>("/agents/multi-runs?limit=10"),
      ]);
      setAgents(agentsRes.data);
      setTools(toolsRes.data);
      setExecutions(execRes.data);
      setMultiRuns(multiRes.data);
      if (!runAgentId && agentsRes.data.length > 0) {
        setRunAgentId(agentsRes.data[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load AI Agent Engine data.");
    } finally {
      setLoading(false);
    }
  }, [runAgentId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  function toggleTool(toolName: string) {
    setSelectedTools((prev) =>
      prev.includes(toolName) ? prev.filter((t) => t !== toolName) : [...prev, toolName]
    );
  }

  function toggleSpecialist(agentId: string) {
    setSpecIds((prev) =>
      prev.includes(agentId) ? prev.filter((id) => id !== agentId) : [...prev, agentId]
    );
  }

  async function handleCreateAgent(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<AIAgent>("/agents", {
        method: "POST",
        body: JSON.stringify({
          name,
          workspace_id: activeWorkspace?.id ?? null,
          role_type: roleType,
          description,
          provider,
          model_name: provider === "gemini" ? "gemini-2.5-flash" : "nexora-sim-deterministic-v1",
          system_instructions: systemInstructions,
          allowed_tools: selectedTools,
          output_schema_name: outputSchema || null,
        }),
      });
      setNotice(`Created agent "${res.data.name}" (${res.data.role_type}).`);
      setName("");
      setDescription("");
      setRunAgentId(res.data.id);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create AI agent.");
    }
  }

  async function handleRunAgent(e: React.FormEvent) {
    e.preventDefault();
    if (!runAgentId || !runInput.trim()) return;
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<AgentExecution>(`/agents/${runAgentId}/run`, {
        method: "POST",
        body: JSON.stringify({
          input_text: runInput,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setNotice(
        `Agent execution finished with status ${res.data.status} (${res.data.execution_mode}, ${res.data.rounds_used} round(s), ${res.data.tool_calls_used} tool call(s)).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Agent execution failed.");
    } finally {
      setRunning(false);
    }
  }

  async function handleRunMultiAgent(e: React.FormEvent) {
    e.preventDefault();
    if (!coordId || specIds.length === 0 || !multiTask.trim()) return;
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<MultiAgentRun>("/agents/multi-run", {
        method: "POST",
        body: JSON.stringify({
          coordinator_agent_id: coordId,
          specialist_agent_ids: specIds,
          task_input: multiTask,
          workspace_id: activeWorkspace?.id ?? null,
          max_delegations: maxDelegations,
        }),
      });
      setNotice(
        `Multi-agent run finished with status ${res.data.status} (${res.data.delegations_used}/${res.data.max_delegations} delegations).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Multi-agent run failed.");
    } finally {
      setRunning(false);
    }
  }

  const coordinators = agents.filter((a) => a.role_type === "COORDINATOR");
  const specialists = agents.filter((a) => a.role_type === "SPECIALIST");

  return (
    <>
      <div className="page-header">
        <div>
          <h1>AI Agent Engine &amp; Multi-Agent Operations</h1>
          <p className="page-subtitle">
            Permission-aware agents with bounded tool execution, structured output validation, and human-approval gates. Simulation mode runs offline without external LLM calls.
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {notice && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid var(--accent)" }}>
          {notice}
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading AI Agent Engine..." />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="grid-cards">
            {hasPermission("agents:manage") && (
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Create AI Agent</h2>
                <form onSubmit={(e) => void handleCreateAgent(e)} style={{ display: "grid", gap: 10 }}>
                  <input
                    className="input"
                    placeholder="Agent name (e.g. Ops Policy Specialist)"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required
                  />
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <select
                      className="select"
                      value={roleType}
                      onChange={(e) =>
                        setRoleType(e.target.value as "GENERAL" | "COORDINATOR" | "SPECIALIST")
                      }
                    >
                      <option value="GENERAL">Role: GENERAL</option>
                      <option value="COORDINATOR">Role: COORDINATOR</option>
                      <option value="SPECIALIST">Role: SPECIALIST</option>
                    </select>
                    <select
                      className="select"
                      value={provider}
                      onChange={(e) => setProvider(e.target.value as "simulation" | "gemini")}
                    >
                      <option value="simulation">Provider: simulation (Offline)</option>
                      <option value="gemini">Provider: gemini (Requires API Key)</option>
                    </select>
                  </div>
                  <select
                    className="select"
                    value={outputSchema}
                    onChange={(e) =>
                      setOutputSchema(
                        e.target.value as "" | "generic_answer" | "specialist_report"
                      )
                    }
                  >
                    <option value="generic_answer">Output Schema: generic_answer</option>
                    <option value="specialist_report">Output Schema: specialist_report</option>
                    <option value="">Output Schema: Free text</option>
                  </select>
                  <input
                    className="input"
                    placeholder="Description / scope boundary"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                  />
                  <textarea
                    className="input"
                    rows={2}
                    value={systemInstructions}
                    onChange={(e) => setSystemInstructions(e.target.value)}
                    placeholder="System instructions"
                  />
                  <div>
                    <strong style={{ fontSize: 13 }}>Allowed Safe Tools</strong>
                    <div style={{ display: "grid", gap: 4, marginTop: 6 }}>
                      {tools.map((tool) => (
                        <label key={tool.name} style={{ fontSize: 13, display: "flex", gap: 6 }}>
                          <input
                            type="checkbox"
                            checked={selectedTools.includes(tool.name)}
                            onChange={() => toggleTool(tool.name)}
                          />
                          <span>
                            <code>{tool.name}</code> ({tool.required_permission}
                            {tool.requires_human_approval ? " • Approval Gate" : ""})
                          </span>
                        </label>
                      ))}
                    </div>
                  </div>
                  <button type="submit" className="btn btn-primary">
                    Create Agent
                  </button>
                </form>
              </section>
            )}

            {hasPermission("agents:run") && (
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Run Single Agent</h2>
                <form onSubmit={(e) => void handleRunAgent(e)} style={{ display: "grid", gap: 10 }}>
                  <select
                    className="select"
                    value={runAgentId}
                    onChange={(e) => setRunAgentId(e.target.value)}
                    required
                  >
                    <option value="">Select an agent...</option>
                    {agents.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name} ({a.role_type} • {a.provider})
                      </option>
                    ))}
                  </select>
                  <textarea
                    className="input"
                    rows={4}
                    placeholder="Ask the agent a bounded operational question (e.g. Check refund policy in knowledge base)..."
                    value={runInput}
                    onChange={(e) => setRunInput(e.target.value)}
                    required
                  />
                  <button type="submit" className="btn btn-primary" disabled={running || !runAgentId}>
                    {running ? "Running..." : "Execute Agent"}
                  </button>
                </form>
              </section>
            )}
          </div>

          {hasPermission("agents:run") && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>
                Workflow 5: Controlled Multi-Agent Operations
              </h2>
              <p style={{ fontSize: 13, color: "var(--text-secondary)", marginTop: 0 }}>
                Select 1 COORDINATOR and up to 3 SPECIALIST agents. Destructive, production, or external messaging requests are automatically blocked for human approval.
              </p>
              <form
                onSubmit={(e) => void handleRunMultiAgent(e)}
                style={{ display: "grid", gap: 10 }}
              >
                <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 8 }}>
                  <select
                    className="select"
                    value={coordId}
                    onChange={(e) => setCoordId(e.target.value)}
                  >
                    <option value="">Select COORDINATOR agent...</option>
                    {coordinators.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.provider})
                      </option>
                    ))}
                  </select>
                  <input
                    className="input"
                    type="number"
                    min={1}
                    max={3}
                    value={maxDelegations}
                    onChange={(e) => setMaxDelegations(Number(e.target.value))}
                    title="Max specialist delegations"
                  />
                </div>
                <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
                  {specialists.length === 0 ? (
                    <span style={{ fontSize: 13, color: "var(--text-muted)" }}>
                      Create at least one SPECIALIST agent above to delegate subtasks.
                    </span>
                  ) : (
                    specialists.map((s) => (
                      <label key={s.id} style={{ fontSize: 13, display: "flex", gap: 6 }}>
                        <input
                          type="checkbox"
                          checked={specIds.includes(s.id)}
                          onChange={() => toggleSpecialist(s.id)}
                        />
                        <span>{s.name}</span>
                      </label>
                    ))
                  )}
                </div>
                <textarea
                  className="input"
                  rows={2}
                  placeholder="Task for multi-agent coordination (e.g. Review overdue operations tasks and company policy)..."
                  value={multiTask}
                  onChange={(e) => setMultiTask(e.target.value)}
                />
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={running || !coordId || specIds.length === 0}
                >
                  Run Controlled Multi-Agent Workflow
                </button>
              </form>
            </section>
          )}

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>Recent Agent Executions &amp; Step Traces</h2>
            {executions.length === 0 ? (
              <EmptyState
                title="No executions yet"
                description="Run an agent above to inspect bounded execution steps, tool calls, and structured outputs."
              />
            ) : (
              <div style={{ display: "grid", gap: 12 }}>
                {executions.map((ex) => (
                  <div
                    key={ex.id}
                    style={{
                      padding: 12,
                      border: "1px solid var(--border)",
                      borderRadius: "var(--radius-sm)",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                      <strong>
                        Status: {ex.status} • Provider: {ex.provider} ({ex.execution_mode})
                      </strong>
                      <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                        Rounds: {ex.rounds_used} | Tools: {ex.tool_calls_used} | {ex.duration_ms}ms
                      </span>
                    </div>
                    <div style={{ fontSize: 13, marginTop: 6 }}>
                      <strong>Input:</strong> {ex.input_text}
                    </div>
                    {ex.output_text && (
                      <div style={{ fontSize: 13, marginTop: 4 }}>
                        <strong>Output:</strong> {ex.output_text}
                      </div>
                    )}
                    {ex.error_message && (
                      <div style={{ fontSize: 13, marginTop: 4, color: "#b91c1c" }}>
                        <strong>Guardrail / Error:</strong> {ex.error_message}
                      </div>
                    )}
                    {ex.steps.length > 0 && (
                      <div style={{ marginTop: 8, fontSize: 12 }}>
                        <strong>Steps:</strong>{" "}
                        {ex.steps
                          .map(
                            (s) =>
                              `#${s.step_index} ${s.step_type}${s.tool_name ? `(${s.tool_name})` : ""}:${s.status}`
                          )
                          .join(" → ")}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          {multiRuns.length > 0 && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Multi-Agent Run History</h2>
              <div style={{ display: "grid", gap: 10 }}>
                {multiRuns.map((mr) => (
                  <div
                    key={mr.id}
                    style={{
                      padding: 12,
                      border: "1px solid var(--border)",
                      borderRadius: "var(--radius-sm)",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <strong>
                        {mr.status} ({mr.execution_mode})
                      </strong>
                      <span style={{ fontSize: 12 }}>
                        Delegations: {mr.delegations_used}/{mr.max_delegations}
                      </span>
                    </div>
                    <div style={{ fontSize: 13, marginTop: 4 }}>
                      <strong>Task:</strong> {mr.task_input}
                    </div>
                    <div style={{ fontSize: 13, marginTop: 4 }}>
                      <strong>Result:</strong> {mr.final_result_json.result}
                    </div>
                    {(mr.final_result_json.blocked_actions?.length ?? 0) > 0 && (
                      <div style={{ fontSize: 12, color: "#b91c1c", marginTop: 4 }}>
                        <strong>Blocked for Approval:</strong>{" "}
                        {mr.final_result_json.blocked_actions?.join(", ")}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </>
  );
}
