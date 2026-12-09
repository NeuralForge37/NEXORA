import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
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
  const { t, tx } = useLocale();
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
      setError(err instanceof ApiError ? err.message : tx("Failed to load CRM data.", "CRM verileri yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [search, tx]);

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
      setSuccess(tx("Company created.", "Şirket oluşturuldu."));
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to create company.", "Şirket oluşturulamadı."));
    }
  }

  async function handleArchiveCompany(id: string) {
    setError(null);
    try {
      await apiRequest(`/crm/companies/${id}/archive`, { method: "POST" });
      setSuccess(tx("Company archived.", "Şirket arşivlendi."));
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to archive company.", "Şirket arşivlenemedi."));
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
      setSuccess(tx("Contact created.", "Kişi oluşturuldu."));
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to create contact.", "Kişi oluşturulamadı."));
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
      setSuccess(tx("Lead created.", "Aday müşteri oluşturuldu."));
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to create lead.", "Aday müşteri oluşturulamadı."));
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
      setSuccess(tx(`Lead '${lead.full_name}' converted into Company, Contact, and Opportunity.`, `'${lead.full_name}' adayı Şirket, Kişi ve Fırsata dönüştürüldü.`));
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to convert lead.", "Aday dönüştürülemedi."));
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
      setSuccess(tx("Opportunity created.", "Satış fırsatı oluşturuldu."));
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to create opportunity.", "Satış fırsatı oluşturulamadı."));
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
      setSuccess(tx(`Opportunity moved to ${stage}.`, `Fırsat ${stage} aşamasına taşındı.`));
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Invalid stage transition.", "Geçersiz aşama geçişi."));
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
      setSuccess(tx("Activity note added.", "Aktivite notu eklendi."));
      await loadCRM();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to log activity.", "Aktivite kaydedilemedi."));
    }
  }

  const nextStageMap = Object.fromEntries(pipeline.map((p) => [p.stage, p.allowed_next_stages]));

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.crm.title")}</h1>
          <p className="page-subtitle">
            {t("page.crm.subtitle")}
          </p>
        </div>
        <div className="topbar-controls">
          <input
            aria-label={tx("Search CRM records", "CRM kayıtlarında ara")}
            className="input"
            style={{ width: 220 }}
            placeholder={tx("Search CRM...", "CRM içinde ara...")}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        {(
          [
            ["companies", tx("Companies", "Şirketler")],
            ["contacts", tx("Contacts", "Kişiler")],
            ["leads", tx("Leads", "Adaylar")],
            ["pipeline", tx("Pipeline", "Satış Hunisi")],
            ["activities", tx("Activities", "Aktiviteler")],
          ] as Array<[CRMTab, string]>
        ).map(([tabKey, label]) => (
          <button
            key={tabKey}
            type="button"
            className={`btn ${tab === tabKey ? "btn-primary" : ""}`}
            onClick={() => setTab(tabKey)}
          >
            {label}
          </button>
        ))}
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {loading ? (
        <LoadingState label={tx("Loading CRM records...", "CRM kayıtları yükleniyor...")} />
      ) : (
        <>
          {tab === "companies" && (
            <>
              {hasPermission("crm:write") && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Add Company Account", "Şirket Hesabı Ekle")}</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateCompany(e)}>
                    <div className="grid-cards">
                      <div className="field">
                        <label htmlFor="c-name">{tx("Company Name", "Şirket Adı")}</label>
                        <input id="c-name" className="input" required value={compName} onChange={(e) => setCompName(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="c-domain">{tx("Domain", "Alan Adı")}</label>
                        <input id="c-domain" className="input" placeholder="acme.com" value={compDomain} onChange={(e) => setCompDomain(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="c-ind">{tx("Industry", "Sektör")}</label>
                        <input id="c-ind" className="input" placeholder={tx("SaaS / Manufacturing", "SaaS / Üretim")} value={compIndustry} onChange={(e) => setCompIndustry(e.target.value)} />
                      </div>
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">{tx("Create Company", "Şirket Oluştur")}</button>
                    </div>
                  </form>
                </section>
              )}

              {companies.length === 0 ? (
                <EmptyState title={tx("No companies yet", "Henüz şirket yok")} description={tx("Create your first customer company or import via CSV.", "İlk müşteri şirketinizi oluşturun veya CSV ile içe aktarın.")} />
              ) : (
                <section className="card">
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>{t("common.name")}</th>
                          <th>{tx("Domain", "Alan Adı")}</th>
                          <th>{tx("Industry", "Sektör")}</th>
                          <th>{t("common.status")}</th>
                          {hasPermission("crm:archive") && <th>{t("common.actions")}</th>}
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
                                    {tx("Archive", "Arşivle")}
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
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Add Contact", "Kişi Ekle")}</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateContact(e)}>
                    <div className="grid-cards">
                      <div className="field">
                        <label htmlFor="ct-f">{tx("First Name", "Ad")}</label>
                        <input id="ct-f" className="input" required value={ctFirst} onChange={(e) => setCtFirst(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ct-l">{tx("Last Name", "Soyad")}</label>
                        <input id="ct-l" className="input" required value={ctLast} onChange={(e) => setCtLast(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ct-e">{t("common.email")}</label>
                        <input id="ct-e" type="email" className="input" value={ctEmail} onChange={(e) => setCtEmail(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ct-c">{tx("Company", "Şirket")}</label>
                        <select id="ct-c" className="select" value={ctCompanyId} onChange={(e) => setCtCompanyId(e.target.value)}>
                          <option value="">{tx("None", "Yok")}</option>
                          {companies.map((c) => (
                            <option key={c.id} value={c.id}>{c.name}</option>
                          ))}
                        </select>
                      </div>
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">{tx("Create Contact", "Kişi Oluştur")}</button>
                    </div>
                  </form>
                </section>
              )}
              <section className="card">
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>{t("common.name")}</th><th>{t("common.email")}</th><th>{t("common.status")}</th></tr>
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
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Add Lead", "Aday Müşteri Ekle")}</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateLead(e)}>
                    <div className="grid-cards">
                      <div className="field">
                        <label htmlFor="ld-name">{tx("Full Name", "Ad Soyad")}</label>
                        <input id="ld-name" className="input" required value={leadName} onChange={(e) => setLeadName(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ld-email">{t("common.email")}</label>
                        <input id="ld-email" type="email" className="input" value={leadEmail} onChange={(e) => setLeadEmail(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ld-comp">{tx("Company Name", "Şirket Adı")}</label>
                        <input id="ld-comp" className="input" value={leadCompany} onChange={(e) => setLeadCompany(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="ld-src">{tx("Source", "Kaynak")}</label>
                        <input id="ld-src" className="input" value={leadSource} onChange={(e) => setLeadSource(e.target.value)} />
                      </div>
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">{tx("Create Lead", "Aday Oluştur")}</button>
                    </div>
                  </form>
                </section>
              )}
              <section className="card">
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>{tx("Lead", "Aday")}</th><th>{tx("Company", "Şirket")}</th><th>{tx("Source", "Kaynak")}</th><th>{t("common.status")}</th><th>{t("common.actions")}</th></tr>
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
                                {tx("Convert to Deal", "Fırsata Dönüştür")}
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
                    <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{st.count} {tx("deals", "fırsat")}</div>
                  </div>
                ))}
              </div>

              {hasPermission("crm:write") && (
                <section className="card">
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Create Sales Opportunity", "Satış Fırsatı Oluştur")}</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateOpportunity(e)}>
                    <div className="grid-cards">
                      <div className="field">
                        <label htmlFor="opp-t">{tx("Opportunity Title", "Fırsat Başlığı")}</label>
                        <input id="opp-t" className="input" required value={oppTitle} onChange={(e) => setOppTitle(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="opp-a">{tx("Amount (USD)", "Tutar (USD)")}</label>
                        <input id="opp-a" className="input" required value={oppAmount} onChange={(e) => setOppAmount(e.target.value)} />
                      </div>
                      <div className="field">
                        <label htmlFor="opp-c">{tx("Company", "Şirket")}</label>
                        <select id="opp-c" className="select" value={oppCompanyId} onChange={(e) => setOppCompanyId(e.target.value)}>
                          <option value="">{tx("None", "Yok")}</option>
                          {companies.map((c) => (
                            <option key={c.id} value={c.id}>{c.name}</option>
                          ))}
                        </select>
                      </div>
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">{tx("Create Opportunity", "Fırsat Oluştur")}</button>
                    </div>
                  </form>
                </section>
              )}

              <section className="card">
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr><th>{tx("Deal", "Fırsat")}</th><th>{tx("Stage", "Aşama")}</th><th>{tx("Value", "Değer")}</th><th>{tx("Prob.", "Olasılık")}</th><th>{tx("Advance Stage", "Aşama İlerlet")}</th></tr>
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
                  <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Log Company Note / Follow-up", "Şirket Notu / Takip Kaydet")}</h2>
                  <form className="form-grid" onSubmit={(e) => void handleCreateActivity(e)}>
                    <div className="field">
                      <label htmlFor="act-comp">{tx("Company", "Şirket")}</label>
                      <select id="act-comp" className="select" required value={actEntityId} onChange={(e) => setActEntityId(e.target.value)}>
                        <option value="">{tx("Select company...", "Şirket seçin...")}</option>
                        {companies.map((c) => (
                          <option key={c.id} value={c.id}>{c.name}</option>
                        ))}
                      </select>
                    </div>
                    <div className="field">
                      <label htmlFor="act-sub">{tx("Subject", "Konu")}</label>
                      <input id="act-sub" className="input" required value={actSubject} onChange={(e) => setActSubject(e.target.value)} />
                    </div>
                    <div className="field">
                      <label htmlFor="act-body">{tx("Notes", "Notlar")}</label>
                      <textarea id="act-body" className="textarea" rows={2} value={actBody} onChange={(e) => setActBody(e.target.value)} />
                    </div>
                    <div>
                      <button type="submit" className="btn btn-primary">{tx("Save Note", "Notu Kaydet")}</button>
                    </div>
                  </form>
                </section>
              )}
              <section className="card">
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>{t("common.time")}</th><th>{tx("Type", "Tür")}</th><th>{tx("Subject", "Konu")}</th><th>{t("common.details")}</th></tr></thead>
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
