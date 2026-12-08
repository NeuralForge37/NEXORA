import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import type {
  CRMActivity,
  CRMCompany,
  CRMContact,
  CRMLead,
  CRMOpportunity,
  PipelineStageSummary,
} from "../../shared/types/api";

type CRMTab = "companies" | "contacts" | "leads" | "pipeline" | "activities";

export function CRMPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [tab, setTab] = useState<CRMTab>("companies");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [companies, setCompanies] = useState<CRMCompany[]>([]);
  const [contacts, setContacts] = useState<CRMContact[]>([]);
  const [leads, setLeads] = useState<CRMLead[]>([]);
  const [opportunities, setOpportunities] = useState<CRMOpportunity[]>([]);
  const [pipeline, setPipeline] = useState<PipelineStageSummary[]>([]);
  const [activities, setActivities] = useState<CRMActivity[]>([]);

  // Forms
  const [compName, setCompName] = useState("");
  const [compDomain, setCompDomain] = useState("");
  const [compIndustry, setCompIndustry] = useState("");

  const [ctFirst, setCtFirst] = useState("");
  const [ctLast, setCtLast] = useState("");
  const [ctEmail, setCtEmail] = useState("");
  const [ctCompanyId, setCtCompanyId] = useState("");

  const [leadName, setLeadName] = useState("");
  const [leadEmail, setLeadEmail] = useState("");
  const [leadCompany, setLeadCompany] = useState("");
  const [leadSource, setLeadSource] = useState("inbound_web");

  const [oppTitle, setOppTitle] = useState("");
  const [oppAmount, setOppAmount] = useState("10000.00");
  const [oppCompanyId, setOppCompanyId] = useState("");

  const [actEntityId, setActEntityId] = useState("");
  const [actSubject, setActSubject] = useState("");
  const [actBody, setActBody] = useState("");

  const loadCRM = useCallback(async () => {
    setLoading(true);
    setError(null);
    const q = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    try {
      const [cRes, ctRes, lRes, oRes, pRes, aRes] = await Promise.all([
        apiRequest<CRMCompany[]>(`/crm/companies${q}`),
        apiRequest<CRMContact[]>(`/crm/contacts${q}`),
        apiRequest<CRMLead[]>(`/crm/leads${q}`),
        apiRequest<CRMOpportunity[]>(`/crm/opportunities${q}`),
        apiRequest<PipelineStageSummary[]>("/crm/pipeline"),
        apiRequest<CRMActivity[]>("/crm/activities"),
      ]);
      setCompanies(cRes.data);
      setContacts(ctRes.data);
      setLeads(lRes.data);
      setOpportunities(oRes.data);
      setPipeline(pRes.data);
      setActivities(aRes.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load CRM data.");
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    void loadCRM();
  }, [loadCRM]);

  async function handleCreateCompany(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<CRMCompany>("/crm/companies", {
        method: "POST",
        body: JSON.stringify({
          name: compName,
          domain: compDomain || null,
          industry: compIndustry || null,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setCompName("");
      setCompDomain("");
      setCompIndustry("");
      setSuccess("Company created.");
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create company.");
    }
  }

  async function handleArchiveCompany(id: string) {
    setError(null);
    try {
      await apiRequest(`/crm/companies/${id}/archive`, { method: "POST" });
      setSuccess("Company archived.");
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to archive company.");
    }
  }

  async function handleCreateContact(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<CRMContact>("/crm/contacts", {
        method: "POST",
        body: JSON.stringify({
          first_name: ctFirst,
          last_name: ctLast,
          email: ctEmail || null,
          company_id: ctCompanyId || null,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setCtFirst("");
      setCtLast("");
      setCtEmail("");
      setSuccess("Contact created.");
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create contact.");
    }
  }

  async function handleCreateLead(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<CRMLead>("/crm/leads", {
        method: "POST",
        body: JSON.stringify({
          full_name: leadName,
          email: leadEmail || null,
          company_name: leadCompany || null,
          source: leadSource,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setLeadName("");
      setLeadEmail("");
      setLeadCompany("");
      setSuccess("Lead created.");
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create lead.");
    }
  }

  async function handleConvertLead(lead: CRMLead) {
    setError(null);
    setSuccess(null);
    try {
      await apiRequest(`/crm/leads/${lead.id}/convert`, {
        method: "POST",
        body: JSON.stringify({
          opportunity_title: `${lead.company_name || lead.full_name} Opportunity`,
          amount: "5000.00",
          currency: "USD",
          probability: 30,
        }),
      });
      setSuccess(`Lead '${lead.full_name}' converted into Company, Contact, and Opportunity.`);
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to convert lead.");
    }
  }

  async function handleCreateOpportunity(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<CRMOpportunity>("/crm/opportunities", {
        method: "POST",
        body: JSON.stringify({
          title: oppTitle,
          amount: oppAmount,
          currency: "USD",
          company_id: oppCompanyId || null,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setOppTitle("");
      setSuccess("Opportunity created.");
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create opportunity.");
    }
  }

  async function handleMoveStage(oppId: string, stage: string) {
    setError(null);
    setSuccess(null);
    try {
      await apiRequest(`/crm/opportunities/${oppId}/stage`, {
        method: "POST",
        body: JSON.stringify({ stage }),
      });
      setSuccess(`Opportunity moved to ${stage}.`);
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid stage transition.");
    }
  }

  async function handleCreateActivity(e: React.FormEvent) {
    e.preventDefault();
    if (!actEntityId) return;
    setError(null);
    setSuccess(null);
    try {
      await apiRequest("/crm/activities", {
        method: "POST",
        body: JSON.stringify({
          entity_type: "company",
          entity_id: actEntityId,
          activity_type: "NOTE",
          subject: actSubject,
          body: actBody,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setActSubject("");
      setActBody("");
      setSuccess("Activity note added.");
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to log activity.");
    }
  }

  const nextStageMap = Object.fromEntries(pipeline.map((p) => [p.stage, p.allowed_next_stages]));

  return (
    <>
      <div className="page-header">
        <div>
          <h1>CRM &amp; Sales Pipeline</h1>
          <p className="page-subtitle">
            Manage customer accounts, contacts, lead qualification, pipeline stages, and activity notes.
          </p>
        </div>
        <div className="topbar-controls">
          <input
            aria-label="Search CRM records"
            className="input"
            style={{ width: 220 }}
            placeholder="Search CRM..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {(["companies", "contacts", "leads", "pipeline", "activities"] as CRMTab[]).map((t) => (
          <button
            key={t}
            type="button"
            className={`btn ${tab === t ? "btn-primary" : ""}`}
            onClick={() => setTab(t)}
          >
            {t.charAt(0).toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {loading ? (
        <LoadingState label="Loading CRM records..." />
      ) : (
        <>
          {tab === "companies" && (
            <>
              {hasPermission("crm:write") && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>Add Company Account</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateCompany(e)}>
                    <div className="grid-cards">
                      <div className="field">
                        <label htmlFor="c-name">Company Name</label>
                        <input id="c-name" className="input" required value={compName} onChange={(e) => setCompName(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="c-domain">Domain</label>
                        <input id="c-domain" className="input" placeholder="acme.com" value={compDomain} onChange={(e) => setCompDomain(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="c-ind">Industry</label>
                        <input id="c-ind" className="input" placeholder="SaaS / Manufacturing" value={compIndustry} onChange={(e) => setCompIndustry(e.target.value)} />
                      </div>
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">Create Company</button>
                    </div>
                  </form>
                </section>
              )}

              {companies.length === 0 ? (
                <EmptyState title="No companies yet" description="Create your first customer company or import via CSV." />
              ) : (
                <section className="card">
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Name</th>
                          <th>Domain</th>
                          <th>Industry</th>
                          <th>Status</th>
                          {hasPermission("crm:archive") && <th>Actions</th>}
                        </tr>
                      </thead>
                      <tbody>
                        {companies.map((c) => (
                          <tr key={c.id}>
                            <td><strong>{c.name}</strong></td>
                            <td className="mono">{c.domain ?? "-"}</td>
                            <td>{c.industry ?? "-"}</td>
                            <td><span className="badge badge-neutral">{c.status}</span></td>
                            {hasPermission("crm:archive") && (
                              <td>
                                {c.status === "ACTIVE" && (
                                  <button type="button" className="btn" onClick={() => void handleArchiveCompany(c.id)}>
                                    Archive
                                  </button>
                                )}
                              </td>
                            )}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}
            </>
          )}

          {tab === "contacts" && (
            <>
              {hasPermission("crm:write") && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>Add Contact</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateContact(e)}>
                    <div className="grid-cards">
                      <div className="field">
                        <label htmlFor="ct-f">First Name</label>
                        <input id="ct-f" className="input" required value={ctFirst} onChange={(e) => setCtFirst(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ct-l">Last Name</label>
                        <input id="ct-l" className="input" required value={ctLast} onChange={(e) => setCtLast(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ct-e">Email</label>
                        <input id="ct-e" type="email" className="input" value={ctEmail} onChange={(e) => setCtEmail(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ct-c">Company</label>
                        <select id="ct-c" className="select" value={ctCompanyId} onChange={(e) => setCtCompanyId(e.target.value)}>
                          <option value="">None</option>
                          {companies.map((c) => (
                            <option key={c.id} value={c.id}>{c.name}</option>
                          ))}
                        </select>
                      </div>
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">Create Contact</button>
                    </div>
                  </form>
                </section>
              )}
              <section className="card">
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>Name</th><th>Email</th><th>Status</th></tr>
                    </thead>
                    <tbody>
                      {contacts.map((ct) => (
                        <tr key={ct.id}>
                          <td>{ct.first_name} {ct.last_name}</td>
                          <td className="mono">{ct.email ?? "-"}</td>
                          <td>{ct.status}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {tab === "leads" && (
            <>
              {hasPermission("crm:write") && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>Add Lead</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateLead(e)}>
                    <div className="grid-cards">
                      <div className="field">
                        <label htmlFor="ld-name">Full Name</label>
                        <input id="ld-name" className="input" required value={leadName} onChange={(e) => setLeadName(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ld-email">Email</label>
                        <input id="ld-email" type="email" className="input" value={leadEmail} onChange={(e) => setLeadEmail(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ld-comp">Company Name</label>
                        <input id="ld-comp" className="input" value={leadCompany} onChange={(e) => setLeadCompany(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ld-src">Source</label>
                        <input id="ld-src" className="input" value={leadSource} onChange={(e) => setLeadSource(e.target.value)} />
                      </div>
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">Create Lead</button>
                    </div>
                  </form>
                </section>
              )}
              <section className="card">
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>Lead</th><th>Company</th><th>Source</th><th>Status</th><th>Action</th></tr>
                    </thead>
                    <tbody>
                      {leads.map((ld) => (
                        <tr key={ld.id}>
                          <td><strong>{ld.full_name}</strong><div className="mono">{ld.email ?? ""}</div></td>
                          <td>{ld.company_name ?? "-"}</td>
                          <td>{ld.source}</td>
                          <td><span className="badge badge-neutral">{ld.status}</span></td>
                          <td>
                            {hasPermission("crm:write") && !["CONVERTED", "DISQUALIFIED", "ARCHIVED"].includes(ld.status) && (
                              <button type="button" className="btn btn-primary" onClick={() => void handleConvertLead(ld)}>
                                Convert to Deal
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {tab === "pipeline" && (
            <>
              <div className="grid-cards">
                {pipeline.map((st) => (
                  <div key={st.stage} className="card">
                    <div className="mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>{st.stage}</div>
                    <div style={{ fontSize: 22, fontWeight: 700 }}>${st.total_value}</div>
                    <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{st.count} deals</div>
                  </div>
                ))}
              </div>

              {hasPermission("crm:write") && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>Create Sales Opportunity</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateOpportunity(e)}>
                    <div className="grid-cards">
                      <div className="field">
                        <label htmlFor="opp-t">Opportunity Title</label>
                        <input id="opp-t" className="input" required value={oppTitle} onChange={(e) => setOppTitle(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="opp-a">Amount (USD)</label>
                        <input id="opp-a" className="input" required value={oppAmount} onChange={(e) => setOppAmount(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="opp-c">Company</label>
                        <select id="opp-c" className="select" value={oppCompanyId} onChange={(e) => setOppCompanyId(e.target.value)}>
                          <option value="">None</option>
                          {companies.map((c) => (
                            <option key={c.id} value={c.id}>{c.name}</option>
                          ))}
                        </select>
                      </div>
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">Create Opportunity</button>
                    </div>
                  </form>
                </section>
              )}

              <section className="card">
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>Deal</th><th>Stage</th><th>Value</th><th>Prob.</th><th>Advance Stage</th></tr>
                    </thead>
                    <tbody>
                      {opportunities.map((opp) => (
                        <tr key={opp.id}>
                          <td><strong>{opp.title}</strong></td>
                          <td><span className="badge badge-neutral">{opp.stage}</span></td>
                          <td className="mono">{opp.currency} {opp.amount}</td>
                          <td>{opp.probability}%</td>
                          <td>
                            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                              {hasPermission("crm:write") &&
                                (nextStageMap[opp.stage] ?? []).map((ns) => (
                                  <button
                                    key={ns}
                                    type="button"
                                    className="btn"
                                    onClick={() => void handleMoveStage(opp.id, ns)}
                                  >
                                    → {ns}
                                  </button>
                                ))}
                            </div>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {tab === "activities" && (
            <>
              {hasPermission("crm:write") && companies.length > 0 && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>Log Company Note / Follow-up</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateActivity(e)}>
                    <div className="field">
                      <label htmlFor="act-comp">Company</label>
                      <select id="act-comp" className="select" required value={actEntityId} onChange={(e) => setActEntityId(e.target.value)}>
                        <option value="">Select company...</option>
                        {companies.map((c) => (
                          <option key={c.id} value={c.id}>{c.name}</option>
                        ))}
                      </select>
                    </div>
                    <div className="field">
                      <label htmlFor="act-sub">Subject</label>
                      <input id="act-sub" className="input" required value={actSubject} onChange={(e) => setActSubject(e.target.value)} />
                    </div>
                    <div className="field">
                      <label htmlFor="act-body">Notes</label>
                      <textarea id="act-body" className="textarea" rows={2} value={actBody} onChange={(e) => setActBody(e.target.value)} />
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">Save Note</button>
                    </div>
                  </form>
                </section>
              )}
              <section className="card">
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Time</th><th>Type</th><th>Subject</th><th>Details</th></tr></thead>
                    <tbody>
                      {activities.map((a) => (
                        <tr key={a.id}>
                          <td>{new Date(a.created_at).toLocaleString()}</td>
                          <td className="mono">{a.activity_type}</td>
                          <td>{a.subject}</td>
                          <td>{a.body}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </>
      )}
    </>
  );
}
