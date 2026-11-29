import React, { useState, useEffect } from "react";
import {
  Car, PhoneCall, MessageSquare, ShieldCheck, IndianRupee,
  Cake, Flame, Clock, CheckCircle2, LogOut, Search, FileText, Settings, Sparkles, Upload
} from "lucide-react";

const API = `http://${window.location.hostname}:8000`;

export default function App() {
  const [auth, setAuth] = useState(() => {
    const saved = localStorage.getItem("sudipsos_auth");
    return saved ? JSON.parse(saved) : null;
  });
  const [loginForm, setLoginForm] = useState({ username: "sudip", password: "sudip123" });
  const [loginErr, setLoginErr] = useState("");

  // VAHAN API Config stored locally
  const [vahanCfg, setVahanCfg] = useState(() => {
    const s = localStorage.getItem("sudipsos_vahan_cfg");
    return s ? JSON.parse(s) : { api_url: "", api_key: "" };
  });
  const [showVahanModal, setShowVahanModal] = useState(false);
  const [verifyingVahan, setVerifyingVahan] = useState(false);

  const [tab, setTab] = useState("missions");
  const [missionFilter, setMissionFilter] = useState("ALL"); // ALL | FOLLOW_UP | ANNIVERSARY | INSURANCE | TAX_GATE
  const [overview, setOverview] = useState(null);
  const [missions, setMissions] = useState([]);
  const [vehicles, setVehicles] = useState([]);
  const [segment, setSegment] = useState("ALL");
  const [searchQ, setSearchQ] = useState("");
  const [selectedVehicleId, setSelectedVehicleId] = useState(null);
  const [isMobile, setIsMobile] = useState(() => window.innerWidth < 900);
  useEffect(() => {
    const onResize = () => setIsMobile(window.innerWidth < 900);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  const [workspace, setWorkspace] = useState(null);

  const [logForm, setLogForm] = useState({
    channel: "CALL",
    outcome: "INTERESTED",
    summary_note: "",
    quoted_price: "",
    next_followup_date: "",
    next_followup_action: "CALL",
    next_followup_note: "",
  });

  const [finForm, setFinForm] = useState({
    acquisition_cost: 0,
    refurbishment_cost: 0,
    rto_transfer_cost: 0,
    other_expenses: 0,
    selling_price: 0,
    inventory_status: "LEAD",
  });

  const [intakeForm, setIntakeForm] = useState({
    full_name: "",
    phone: "",
    address: "",
    registration_no: "",
    make: "",
    model: "",
    mfg_year: 2021,
    fuel_type: "Petrol",
    registration_date: "",
    tax_valid_upto: "",
    expected_seller_price: "",
  });

  const [importFile, setImportFile] = useState(null);
  const [importStats, setImportStats] = useState(null);
  const [importing, setImporting] = useState(false);

  const headers = auth ? { Authorization: `Bearer ${auth.access_token}` } : {};

  async function apiFetch(path, opts = {}) {
    const res = await fetch(`${API}${path}`, {
      ...opts,
      headers: { ...headers, ...(opts.headers || {}) },
    });
    if (res.status === 401) {
      logout();
      throw new Error("Session expired");
    }
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || "Request failed");
    }
    return res.json();
  }

  async function handleLogin(e) {
    e.preventDefault();
    setLoginErr("");
    try {
      const res = await fetch(`${API}/api/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(loginForm),
      });
      if (!res.ok) throw new Error("Invalid username or password");
      const data = await res.json();
      localStorage.setItem("sudipsos_auth", JSON.stringify(data));
      setAuth(data);
    } catch (err) {
      setLoginErr(err.message);
    }
  }

  function logout() {
    localStorage.removeItem("sudipsos_auth");
    setAuth(null);
    setSelectedVehicleId(null);
  }

  async function refreshAll() {
    if (!auth) return;
    try {
      const [ov, ms, vs] = await Promise.all([
        apiFetch("/api/reports/overview"),
        apiFetch("/api/missions"),
        apiFetch(`/api/vehicles?filter_segment=${segment}&q=${encodeURIComponent(searchQ)}`),
      ]);
      setOverview(ov);
      setMissions(ms.missions || []);
      setVehicles(vs.vehicles || []);
    } catch (e) {
      console.error(e);
    }
  }

  async function openWorkspace(vid) {
    setSelectedVehicleId(vid);
    const data = await apiFetch(`/api/vehicles/${vid}`);
    if (window.innerWidth < 900) {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
    setWorkspace(data);
    if (data.finance) {
      setFinForm({
        acquisition_cost: data.finance.acquisition_cost || 0,
        refurbishment_cost: data.finance.refurbishment_cost || 0,
        rto_transfer_cost: data.finance.rto_transfer_cost || 0,
        other_expenses: data.finance.other_expenses || 0,
        selling_price: data.finance.selling_price || 0,
        inventory_status: data.vehicle.inventory_status,
      });
    } else {
      setFinForm({
        acquisition_cost: 0,
        refurbishment_cost: 0,
        rto_transfer_cost: 0,
        other_expenses: 0,
        selling_price: 0,
        inventory_status: data.vehicle.inventory_status,
      });
    }
  }

  async function runVahanVerify(vid) {
    setVerifyingVahan(true);
    try {
      const res = await apiFetch(`/api/vehicles/${vid}/vahan-verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          api_url: vahanCfg.api_url || null,
          api_key: vahanCfg.api_key || null,
          simulate_if_no_key: true,
        }),
      });
      await refreshAll();
      await openWorkspace(vid);
      alert(`VAHAN Verified (${res.source})\nOwner: ${res.vahan_data.owner_name}\nInsurance Upto: ${res.vahan_data.insurance_valid_upto || "N/A"}\nTax Upto: ${res.vahan_data.tax_valid_upto || "N/A"}`);
    } catch (err) {
      alert(err.message);
    } finally {
      setVerifyingVahan(false);
    }
  }

  useEffect(() => {
    refreshAll();
  }, [auth, segment]);

  function openWhatsApp(phone, text) {
    const digits = (phone || "").replace(/\D/g, "");
    if (!digits) return alert("No valid phone number available.");
    window.open(`https://wa.me/${digits}?text=${encodeURIComponent(text)}`, "_blank");
  }

  async function submitInteraction(e, personId, vehicleId, completeFollowupId = null) {
    e.preventDefault();
    if (!logForm.summary_note.trim()) return alert("Please enter a brief note.");
    await apiFetch("/api/interactions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        person_id: personId,
        vehicle_id: vehicleId,
        channel: logForm.channel,
        outcome: logForm.outcome,
        summary_note: logForm.summary_note,
        quoted_price: logForm.quoted_price ? Number(logForm.quoted_price) : null,
        complete_followup_id: completeFollowupId,
        next_followup_date: logForm.next_followup_date || null,
        next_followup_action: logForm.next_followup_action,
        next_followup_note: logForm.next_followup_note || null,
      }),
    });
    setLogForm({
      channel: "CALL",
      outcome: "INTERESTED",
      summary_note: "",
      quoted_price: "",
      next_followup_date: "",
      next_followup_action: "CALL",
      next_followup_note: "",
    });
    await refreshAll();
    if (vehicleId) await openWorkspace(vehicleId);
  }

  async function saveFinance(e) {
    e.preventDefault();
    await apiFetch(`/api/vehicles/${selectedVehicleId}/finance`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        acquisition_cost: Number(finForm.acquisition_cost),
        refurbishment_cost: Number(finForm.refurbishment_cost),
        rto_transfer_cost: Number(finForm.rto_transfer_cost),
        other_expenses: Number(finForm.other_expenses),
        selling_price: Number(finForm.selling_price),
        inventory_status: finForm.inventory_status,
      }),
    });
    await refreshAll();
    await openWorkspace(selectedVehicleId);
    alert("Finance & Inventory Status Updated");
  }

  async function handleDocUpload(e) {
    const file = e.target.files?.[0];
    if (!file || !selectedVehicleId) return;
    const fd = new FormData();
    fd.append("entity_type", "VEHICLE");
    fd.append("entity_id", String(selectedVehicleId));
    fd.append("doc_type", "RC_OR_DOC");
    fd.append("file", file);
    await fetch(`${API}/api/documents/upload`, { method: "POST", headers, body: fd });
    await openWorkspace(selectedVehicleId);
  }

  async function downloadDoc(docId, filename) {
    const res = await fetch(`${API}/api/documents/${docId}/download`, { headers });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
  }

  async function submitIntake(e) {
    e.preventDefault();
    try {
      const res = await apiFetch("/api/intake", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...intakeForm,
          mfg_year: intakeForm.mfg_year ? Number(intakeForm.mfg_year) : null,
          expected_seller_price: intakeForm.expected_seller_price ? Number(intakeForm.expected_seller_price) : null,
        }),
      });
      setIntakeForm({
        full_name: "", phone: "", address: "", registration_no: "",
        make: "", model: "", mfg_year: 2021, fuel_type: "Petrol",
        registration_date: "", tax_valid_upto: "", expected_seller_price: "",
      });
      await refreshAll();
      setTab("vehicles");
      openWorkspace(res.vehicle_id);
    } catch (err) {
      alert(err.message);
    }
  }

  async function runSheetImport(dryRun) {
    if (!importFile) return alert("Select a CSV or Excel (.xlsx) file first.");
    setImporting(true);
    try {
      const fd = new FormData();
      fd.append("dry_run", dryRun ? "true" : "false");
      fd.append("file", importFile);
      const res = await fetch(`${API}/api/import/sheet`, { method: "POST", headers, body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Import failed");
      setImportStats(data);
      if (!dryRun) await refreshAll();
    } catch (err) {
      alert(err.message);
    } finally {
      setImporting(false);
    }
  }

  if (!auth) {
    return (
      <div style={styles.loginWrap}>
        <form onSubmit={handleLogin} style={styles.loginCard}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
            <div style={styles.logoOrb}><Car size={22} color="#38bdf8" /></div>
            <div>
              <h1 style={{ margin: 0, fontSize: 22, color: "#f8fafc", letterSpacing: "-0.02em" }}>SudipsOS</h1>
              <div style={{ fontSize: 11, color: "#38bdf8", fontWeight: 600, letterSpacing: "0.08em" }}>COMMAND COCKPIT</div>
            </div>
          </div>
          <p style={{ color: "#94a3b8", marginTop: 6, fontSize: 13 }}>
            Automotive Dealership Operating System • VAHAN Intelligence • Revenue Triggers
          </p>
          {loginErr && <div style={styles.errBox}>{loginErr}</div>}
          <label style={styles.label}>Operator ID</label>
          <input
            style={styles.input}
            value={loginForm.username}
            onChange={(e) => setLoginForm({ ...loginForm, username: e.target.value })}
          />
          <label style={styles.label}>Access Key</label>
          <input
            type="password"
            style={styles.input}
            value={loginForm.password}
            onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })}
          />
          <button type="submit" style={styles.primaryBtn}>Launch Cockpit</button>
          <div style={{ marginTop: 14, fontSize: 12, color: "#64748b", textAlign: "center" }}>
            Owner: <span style={{ color: "#cbd5e1" }}>sudip / sudip123</span> &nbsp;|&nbsp; Staff: <span style={{ color: "#cbd5e1" }}>staff / staff123</span>
          </div>
        </form>
      </div>
    );
  }

  const followUpCount = missions.filter((m) => m.bucket === "FOLLOW_UP").length;
  const annivCount = missions.filter((m) => m.bucket === "ANNIVERSARY").length;
  const insCount = missions.filter((m) => m.bucket === "INSURANCE").length;
  const taxCount = missions.filter((m) => m.bucket === "TAX_GATE").length;

  const filteredMissions = missionFilter === "ALL"
    ? missions
    : missions.filter((m) => m.bucket === missionFilter);

  return (
    <div style={styles.appShell}>
      {/* Top Telemetry Command Bar */}
      <header style={styles.header}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={styles.logoOrb}><Car size={20} color="#38bdf8" /></div>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <strong style={{ fontSize: 17, letterSpacing: "-0.02em" }}>SudipsOS</strong>
              <span style={styles.roleBadge}>{auth.role}</span>
            </div>
            <div style={{ fontSize: 11, color: "#64748b" }}>Kharagpur • West Bengal Dealership Command</div>
          </div>
        </div>

        <nav style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button style={tab === "missions" ? styles.navActive : styles.navBtn} onClick={() => setTab("missions")}>
            <Sparkles size={14} /> Cockpit ({missions.length})
          </button>
          <button style={tab === "vehicles" ? styles.navActive : styles.navBtn} onClick={() => setTab("vehicles")}>
            <Car size={14} /> Fleet & Leads ({vehicles.length})
          </button>
          <button style={tab === "intake" ? styles.navActive : styles.navBtn} onClick={() => setTab("intake")}>
            + New Seller / Car
          </button>
          {auth.role === "OWNER" && (
            <>
              <button style={tab === "import" ? styles.navActive : styles.navBtn} onClick={() => setTab("import")}>
                <Upload size={14} /> RTO Import
              </button>
              <button
                style={styles.navBtn}
                onClick={async () => {
                  const res = await fetch(`${API}/api/export/excel`, { headers });
                  const blob = await res.blob();
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement("a");
                  a.href = url;
                  a.download = "SudipsOS_Updated_RTO_Data.xlsx";
                  a.click();
                }}
              >
                Export Excel
              </button>
            </>
          )}
        </nav>

        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <button
            style={styles.vahanCfgBtn}
            onClick={() => setShowVahanModal(!showVahanModal)}
            title="Configure VAHAN RC API Key"
          >
            <Settings size={14} /> VAHAN API {vahanCfg.api_key ? "● LIVE" : "○ SANDBOX"}
          </button>
          <span style={{ fontSize: 13, color: "#cbd5e1" }}>{auth.full_name}</span>
          <button onClick={logout} style={styles.logoutBtn} title="Sign Out"><LogOut size={15} /></button>
        </div>
      </header>

      {/* VAHAN API Key Configuration Drawer */}
      {showVahanModal && (
        <div style={styles.vahanDrawer}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <strong style={{ color: "#38bdf8", fontSize: 14 }}>VAHAN RC Verification API Configuration</strong>
            <button style={styles.linkBtn} onClick={() => setShowVahanModal(false)}>Close</button>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1.5fr 1fr auto", gap: 10, alignItems: "end" }}>
            <div>
              <label style={styles.label}>VAHAN Endpoint URL (e.g. Surepass / Eko / API Sathi)</label>
              <input
                placeholder="https://api.yourprovider.in/v1/vahan/rc"
                style={{ ...styles.input, marginBottom: 0 }}
                value={vahanCfg.api_url}
                onChange={(e) => setVahanCfg({ ...vahanCfg, api_url: e.target.value })}
              />
            </div>
            <div>
              <label style={styles.label}>Bearer / X-API-Key</label>
              <input
                type="password"
                placeholder="Paste your VAHAN API key..."
                style={{ ...styles.input, marginBottom: 0 }}
                value={vahanCfg.api_key}
                onChange={(e) => setVahanCfg({ ...vahanCfg, api_key: e.target.value })}
              />
            </div>
            <button
              style={styles.primaryBtnSmall}
              onClick={() => {
                localStorage.setItem("sudipsos_vahan_cfg", JSON.stringify(vahanCfg));
                setShowVahanModal(false);
                alert("VAHAN API credentials saved locally.");
              }}
            >
              Save Key
            </button>
          </div>
        </div>
      )}

      {/* Telemetry KPI Strip */}
      {overview && (
        <div style={styles.kpiGrid}>
          <div style={styles.kpiCard}>
            <div style={styles.kpiLabel}>TOTAL LEADS</div>
            <div style={styles.kpiVal}>{overview.total_seller_leads.toLocaleString("en-IN")}</div>
          </div>
          <div style={{ ...styles.kpiCard, borderColor: "#f59e0b44" }}>
            <div style={{ ...styles.kpiLabel, color: "#fbbf24" }}>PRIORITY FOLLOW-UPS</div>
            <div style={{ ...styles.kpiVal, color: "#fbbf24" }}>{overview.due_or_overdue_followups}</div>
          </div>
          <div style={{ ...styles.kpiCard, borderColor: "#10b98144" }}>
            <div style={{ ...styles.kpiLabel, color: "#34d399" }}>INSURANCE DUE ≤ 10D</div>
            <div style={{ ...styles.kpiVal, color: "#34d399" }}>{insCount}</div>
          </div>
          <div style={{ ...styles.kpiCard, borderColor: "#38bdf844" }}>
            <div style={{ ...styles.kpiLabel, color: "#38bdf8" }}>WB TAX GATE ≤ 10D</div>
            <div style={{ ...styles.kpiVal, color: "#38bdf8" }}>{overview.tax_due_within_10_days}</div>
          </div>
          <div style={styles.kpiCard}>
            <div style={styles.kpiLabel}>IN STOCK</div>
            <div style={styles.kpiVal}>{overview.vehicles_in_stock}</div>
          </div>
          {auth.role === "OWNER" && (
            <div style={{ ...styles.kpiCard, borderColor: "#22c55e44" }}>
              <div style={{ ...styles.kpiLabel, color: "#4ade80" }}>PROJECTED PROFIT</div>
              <div style={{ ...styles.kpiVal, color: "#4ade80" }}>
                ₹{(overview.projected_stock_profit_inr || 0).toLocaleString("en-IN")}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Main Split Cockpit */}
      <div style={{ ...styles.mainLayout, gridTemplateColumns: isMobile ? "1fr" : "1.2fr 1fr" }}>
        {/* Left Radar Column */}
        <div style={{ ...styles.leftPane, display: isMobile && workspace ? "none" : "block" }}>
          {tab === "missions" && (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12, flexWrap: "wrap", gap: 8 }}>
                <h2 style={styles.secTitle}>Kaira Mission Radar</h2>
                {/* Dedicated Cockpit Action Filter Buttons */}
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  <button
                    style={missionFilter === "ALL" ? styles.filterActive : styles.filterBtn}
                    onClick={() => setMissionFilter("ALL")}
                  >
                    All ({missions.length})
                  </button>
                  <button
                    style={missionFilter === "FOLLOW_UP" ? styles.filterFollowUpActive : styles.filterFollowUp}
                    onClick={() => setMissionFilter("FOLLOW_UP")}
                  >
                    <Flame size={13} /> Priority Follow-Ups ({followUpCount})
                  </button>
                  <button
                    style={missionFilter === "ANNIVERSARY" ? styles.filterAnnivActive : styles.filterAnniv}
                    onClick={() => setMissionFilter("ANNIVERSARY")}
                  >
                    <Cake size={13} /> Anniversary ({annivCount})
                  </button>
                  <button
                    style={missionFilter === "INSURANCE" ? styles.filterInsActive : styles.filterIns}
                    onClick={() => setMissionFilter("INSURANCE")}
                  >
                    <ShieldCheck size={13} /> Insurance 10d ({insCount})
                  </button>
                  <button
                    style={missionFilter === "TAX_GATE" ? styles.filterTaxActive : styles.filterTax}
                    onClick={() => setMissionFilter("TAX_GATE")}
                  >
                    <Clock size={13} /> WB Tax Gate ({taxCount})
                  </button>
                </div>
              </div>

              {filteredMissions.length === 0 && (
                <div style={styles.emptyBox}>No active missions in this filter bucket right now.</div>
              )}

              {filteredMissions.map((m) => {
                const isFollowUp = m.bucket === "FOLLOW_UP";
                const isAnniv = m.bucket === "ANNIVERSARY";
                const isIns = m.bucket === "INSURANCE";
                const accent = isFollowUp ? "#f59e0b" : isIns ? "#10b981" : isAnniv ? "#ec4899" : "#38bdf8";

                return (
                  <div
                    key={m.mission_id}
                    style={{
                      ...styles.missionCard,
                      borderLeft: `4px solid ${accent}`,
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                      <span style={{ ...styles.intentTag, color: accent, borderColor: `${accent}55` }}>
                        {m.intent_type.replaceAll("_", " ")}
                      </span>
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        {m.verification_status === "VAHAN_VERIFIED" && (
                          <span style={styles.vahanBadge}>✓ VAHAN VERIFIED</span>
                        )}
                        <span style={{ fontSize: 11, color: "#94a3b8" }}>Conf: <b>{m.confidence}</b></span>
                      </div>
                    </div>

                    <div style={{ fontSize: 16, fontWeight: 700, marginTop: 6, color: "#f8fafc" }}>
                      {m.person_name} — <span style={{ color: "#38bdf8" }}>{m.vehicle_label}</span>
                    </div>
                    <div style={{ fontSize: 13, color: "#cbd5e1", marginTop: 4 }}>{m.reason}</div>
                    <div style={{ fontSize: 11, color: "#64748b", marginTop: 3 }}>Evidence: {m.evidence}</div>

                    <div style={{ display: "flex", gap: 8, marginTop: 12, flexWrap: "wrap" }}>
                      <button
                        style={isAnniv ? styles.annivWaBtn : styles.waBtn}
                        onClick={() => openWhatsApp(m.phone, m.whatsapp_draft)}
                      >
                        <MessageSquare size={14} /> {isAnniv ? "Send Anniversary Wish" : "Send WhatsApp"}
                      </button>
                      <a href={`tel:${m.phone}`} style={styles.callBtn}>
                        <PhoneCall size={14} /> Call {m.phone}
                      </a>
                      {m.vehicle_id && (
                        <button
                          style={styles.outlineBtn}
                          onClick={() => openWorkspace(m.vehicle_id)}
                        >
                          Open Cockpit & VAHAN Verify
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {tab === "vehicles" && (
            <div>
              <div style={{ display: "flex", gap: 8, marginBottom: 12 }}>
                <input
                  placeholder="Search reg no (WB36...), make, model..."
                  style={{ ...styles.input, marginBottom: 0, flex: 1 }}
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && refreshAll()}
                />
                <button style={styles.primaryBtnSmall} onClick={refreshAll}><Search size={14} /></button>
              </div>
              <div style={{ display: "flex", gap: 6, marginBottom: 14, flexWrap: "wrap" }}>
                {[
                  ["ALL", "All Fleet"],
                  ["INSURANCE_DUE_10D", "Insurance Due ≤ 10d"],
                  ["TAX_DUE_10D", "WB Tax Due ≤ 10d"],
                  ["AGE_4_TO_5_YR", "4–5 Yr WB Window"],
                  ["IN_STOCK", "In Stock"],
                ].map(([key, label]) => (
                  <button
                    key={key}
                    style={segment === key ? styles.pillActive : styles.pill}
                    onClick={() => setSegment(key)}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {vehicles.map((v) => (
                <div
                  key={v.id}
                  onClick={() => openWorkspace(v.id)}
                  style={{
                    ...styles.vehicleRow,
                    borderColor: selectedVehicleId === v.id ? "#38bdf8" : "#1e293b",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ color: "#f8fafc" }}>{v.registration_raw} — {v.make} {v.model}</strong>
                    <div style={{ display: "flex", gap: 6 }}>
                      {v.verification_status === "VAHAN_VERIFIED" && <span style={styles.vahanBadge}>✓ VAHAN</span>}
                      <span style={styles.statusTag}>{v.inventory_status}</span>
                    </div>
                  </div>
                  <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>
                    Owner: <b style={{ color: "#e2e8f0" }}>{v.owner_name}</b> ({v.phone || "No phone"}) • Reg: {v.registration_date || "N/A"} • Ins: <b style={{ color: "#34d399" }}>{v.insurance_valid_upto || "N/A"}</b> • Tax: <b style={{ color: "#38bdf8" }}>{v.tax_valid_upto || "N/A"}</b>
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === "intake" && (
            <form onSubmit={submitIntake} style={styles.cardBox}>
              <h2 style={styles.secTitle}>New Seller & Vehicle Intake</h2>
              <div style={styles.formGrid}>
                <div>
                  <label style={styles.label}>Seller Full Name *</label>
                  <input required style={styles.input} value={intakeForm.full_name} onChange={(e) => setIntakeForm({ ...intakeForm, full_name: e.target.value })} />
                </div>
                <div>
                  <label style={styles.label}>Phone Number *</label>
                  <input required style={styles.input} placeholder="9832112233" value={intakeForm.phone} onChange={(e) => setIntakeForm({ ...intakeForm, phone: e.target.value })} />
                </div>
                <div>
                  <label style={styles.label}>Registration No *</label>
                  <input required style={styles.input} placeholder="WB-36-J-4045" value={intakeForm.registration_no} onChange={(e) => setIntakeForm({ ...intakeForm, registration_no: e.target.value })} />
                </div>
                <div>
                  <label style={styles.label}>Address / City</label>
                  <input style={styles.input} value={intakeForm.address} onChange={(e) => setIntakeForm({ ...intakeForm, address: e.target.value })} />
                </div>
                <div>
                  <label style={styles.label}>Make</label>
                  <input style={styles.input} value={intakeForm.make} onChange={(e) => setIntakeForm({ ...intakeForm, make: e.target.value })} />
                </div>
                <div>
                  <label style={styles.label}>Model</label>
                  <input style={styles.input} value={intakeForm.model} onChange={(e) => setIntakeForm({ ...intakeForm, model: e.target.value })} />
                </div>
                <div>
                  <label style={styles.label}>Registration Date</label>
                  <input type="date" style={styles.input} value={intakeForm.registration_date} onChange={(e) => setIntakeForm({ ...intakeForm, registration_date: e.target.value })} />
                </div>
                <div>
                  <label style={styles.label}>Tax Valid Upto</label>
                  <input type="date" style={styles.input} value={intakeForm.tax_valid_upto} onChange={(e) => setIntakeForm({ ...intakeForm, tax_valid_upto: e.target.value })} />
                </div>
              </div>
              <button type="submit" style={styles.primaryBtn}>Save & Open VAHAN Verification</button>
            </form>
          )}

          {tab === "import" && auth.role === "OWNER" && (
            <div style={styles.cardBox}>
              <h2 style={styles.secTitle}>RTO Workbook Importer (2021-26 RTO Data.xlsx)</h2>
              <p style={{ fontSize: 13, color: "#94a3b8" }}>
                Automatically reads <code>Sheet1</code>, <code>FOLLOWUP_LOG</code>, <code>OWNER_HISTORY</code>, and <code>Make_Mapping</code>, normalizes +91 numbers & registration plates, and auto-calculates West Bengal 5-year tax dates.
              </p>
              <input
                type="file"
                accept=".csv,.xlsx,.xls"
                onChange={(e) => setImportFile(e.target.files?.[0] || null)}
                style={{ marginBottom: 14, color: "#e2e8f0" }}
              />
              <div style={{ display: "flex", gap: 10 }}>
                <button disabled={importing} style={styles.outlineBtn} onClick={() => runSheetImport(true)}>
                  1. Dry-Run Preview
                </button>
                <button disabled={importing} style={styles.primaryBtnSmall} onClick={() => runSheetImport(false)}>
                  2. Execute Verified Import
                </button>
              </div>
              {importStats && <pre style={styles.preBox}>{JSON.stringify(importStats, null, 2)}</pre>}
            </div>
          )}
        </div>

        {/* Right Telemetry Workspace Column */}
        <div id="workspace-panel" style={{ ...styles.rightPane, display: isMobile && !workspace ? "none" : "block" }}>
          {!workspace ? (
            <div style={styles.emptyWorkspace}>
              Select any mission or vehicle on the left to open its <b>360° Telemetry & VAHAN Verification Cockpit</b>.
            </div>
          ) : (
            <div>
              {isMobile && (
                <button
                  onClick={() => {
                    setWorkspace(null);
                    setSelectedVehicleId(null);
                  }}
                  style={{
                    width: "100%",
                    marginBottom: 12,
                    padding: "10px 14px",
                    borderRadius: 8,
                    border: "1px solid #38bdf866",
                    background: "#0f2942",
                    color: "#38bdf8",
                    fontWeight: 700,
                    fontSize: 14,
                    textAlign: "left",
                    cursor: "pointer",
                  }}
                >
                  ← Back to Cockpit List
                </button>
              )}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10 }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: 19, color: "#f8fafc" }}>
                    {workspace.vehicle.registration_raw} — {workspace.vehicle.make} {workspace.vehicle.model}
                  </h2>
                  <div style={{ fontSize: 12, color: "#94a3b8", marginTop: 4 }}>
                    Reg Date: <b style={{ color: "#e2e8f0" }}>{workspace.vehicle.registration_date || "N/A"}</b> &nbsp;|&nbsp;
                    Insurance: <b style={{ color: "#34d399" }}>{workspace.vehicle.insurance_valid_upto || "N/A"}</b> &nbsp;|&nbsp;
                    Tax Upto: <b style={{ color: "#38bdf8" }}>{workspace.vehicle.tax_valid_upto || "N/A"}</b>
                  </div>
                </div>

                <button
                  disabled={verifyingVahan}
                  style={workspace.vehicle.verification_status === "VAHAN_VERIFIED" ? styles.vahanVerifiedBtn : styles.vahanVerifyBtn}
                  onClick={() => runVahanVerify(workspace.vehicle.id)}
                >
                  <ShieldCheck size={15} />
                  {verifyingVahan
                    ? "Fetching VAHAN..."
                    : workspace.vehicle.verification_status === "VAHAN_VERIFIED"
                    ? "VAHAN Verified (Re-Sync)"
                    : "Verify via VAHAN API"}
                </button>
              </div>

              {/* Linked People (VPR) */}
              <div style={styles.subCard}>
                <strong style={{ color: "#38bdf8", fontSize: 13 }}>Registered Owner & VPR Links</strong>
                {workspace.linked_people.map((p) => {
                  const phone = p.contacts?.[0]?.value || "";
                  return (
                    <div key={p.vpr_id} style={{ marginTop: 8, fontSize: 13 }}>
                      <div style={{ color: "#f8fafc" }}>
                        <b>{p.full_name}</b> <span style={{ color: "#94a3b8" }}>({p.role} • {p.confidence})</span>
                      </div>
                      <div style={{ color: "#94a3b8", fontSize: 12 }}>{p.address || "Address pending VAHAN verify"} • {phone}</div>
                      {phone && (
                        <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                          <button
                            style={styles.waBtn}
                            onClick={() => openWhatsApp(phone, workspace.vehicle.smart_wa_script || `Namaskar ${p.full_name} ji, regarding your ${workspace.vehicle.registration_raw}.`)}
                          >
                            <MessageSquare size={13} /> WhatsApp
                          </button>
                          <a href={`tel:${phone}`} style={styles.callBtn}><PhoneCall size={13} /> Call</a>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              {/* Log Interaction & Schedule Priority Follow-Up */}
              {workspace.linked_people[0] && (
                <form
                  onSubmit={(e) => submitInteraction(e, workspace.linked_people[0].person_id, workspace.vehicle.id)}
                  style={styles.subCard}
                >
                  <strong style={{ color: "#fbbf24", fontSize: 13 }}>Log Call / Insurance Pitch & Set Priority Follow-Up</strong>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 8 }}>
                    <select style={styles.input} value={logForm.channel} onChange={(e) => setLogForm({ ...logForm, channel: e.target.value })}>
                      <option value="CALL">CALL</option>
                      <option value="WHATSAPP">WHATSAPP</option>
                      <option value="VISIT">VISIT</option>
                    </select>
                    <select style={styles.input} value={logForm.outcome} onChange={(e) => setLogForm({ ...logForm, outcome: e.target.value })}>
                      <option value="INSURANCE_PITCHED">INSURANCE RENEWAL PITCHED</option>
                      <option value="INTERESTED">INTERESTED IN SELLING</option>
                      <option value="PRICE_NEGOTIATION">PRICE NEGOTIATION</option>
                      <option value="CALL_LATER">CALL LATER</option>
                      <option value="NOT_INTERESTED">NOT INTERESTED</option>
                    </select>
                  </div>
                  <input
                    placeholder="Notes (e.g., Renewing insurance next week; asked ₹4.4L for car)"
                    style={styles.input}
                    value={logForm.summary_note}
                    onChange={(e) => setLogForm({ ...logForm, summary_note: e.target.value })}
                  />
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <input
                      type="number"
                      placeholder="Quoted / Offer Price (₹)"
                      style={styles.input}
                      value={logForm.quoted_price}
                      onChange={(e) => setLogForm({ ...logForm, quoted_price: e.target.value })}
                    />
                    <input
                      type="date"
                      title="Next Priority Follow-Up Date"
                      style={styles.input}
                      value={logForm.next_followup_date}
                      onChange={(e) => setLogForm({ ...logForm, next_followup_date: e.target.value })}
                    />
                  </div>
                  <button type="submit" style={styles.primaryBtnSmall}>Save Note & Queue Priority Follow-Up</button>
                </form>
              )}

              {/* Timeline */}
              <div style={styles.subCard}>
                <strong style={{ color: "#e2e8f0", fontSize: 13 }}>Interaction & Verification Timeline ({workspace.timeline.length})</strong>
                {workspace.timeline.map((t) => (
                  <div key={t.id} style={{ borderLeft: "2px solid #38bdf8", paddingLeft: 10, marginTop: 8, fontSize: 12 }}>
                    <div style={{ color: "#f8fafc" }}>
                      <b>{t.channel}</b> • <span style={{ color: "#38bdf8" }}>{t.outcome}</span>
                      {t.quoted_price ? ` • ₹${t.quoted_price.toLocaleString("en-IN")}` : ""}
                    </div>
                    <div style={{ color: "#cbd5e1" }}>{t.summary_note}</div>
                    <div style={{ fontSize: 10, color: "#64748b" }}>{new Date(t.created_at).toLocaleString()}</div>
                  </div>
                ))}
              </div>

              {/* Documents */}
              <div style={styles.subCard}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong style={{ color: "#e2e8f0", fontSize: 13 }}>Documents ({workspace.documents.length})</strong>
                  <label style={styles.uploadLabel}>
                    + Upload RC / Policy
                    <input type="file" hidden onChange={handleDocUpload} />
                  </label>
                </div>
                {workspace.documents.map((d) => (
                  <div key={d.id} style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginTop: 6, color: "#cbd5e1" }}>
                    <span><FileText size={13} /> {d.filename}</span>
                    <button style={styles.linkBtn} onClick={() => downloadDoc(d.id, d.filename)}>Download</button>
                  </div>
                ))}
              </div>

              {/* Owner-Only Deal Finance Ledger */}
              {auth.role === "OWNER" && (
                <form onSubmit={saveFinance} style={styles.subCard}>
                  <strong style={{ color: "#4ade80", fontSize: 13 }}>Deal Finance & Stock Status (Owner Only)</strong>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, marginTop: 8 }}>
                    <div>
                      <label style={styles.label}>Status</label>
                      <select style={styles.input} value={finForm.inventory_status} onChange={(e) => setFinForm({ ...finForm, inventory_status: e.target.value })}>
                        <option value="LEAD">LEAD</option>
                        <option value="IN_INSPECTION">IN_INSPECTION</option>
                        <option value="ACQUIRED_IN_STOCK">ACQUIRED_IN_STOCK</option>
                        <option value="RESERVED">RESERVED</option>
                        <option value="SOLD">SOLD</option>
                      </select>
                    </div>
                    <div>
                      <label style={styles.label}>Acquisition Cost (₹)</label>
                      <input type="number" style={styles.input} value={finForm.acquisition_cost} onChange={(e) => setFinForm({ ...finForm, acquisition_cost: e.target.value })} />
                    </div>
                    <div>
                      <label style={styles.label}>Refurbishment (₹)</label>
                      <input type="number" style={styles.input} value={finForm.refurbishment_cost} onChange={(e) => setFinForm({ ...finForm, refurbishment_cost: e.target.value })} />
                    </div>
                    <div>
                      <label style={styles.label}>Selling Price (₹)</label>
                      <input type="number" style={styles.input} value={finForm.selling_price} onChange={(e) => setFinForm({ ...finForm, selling_price: e.target.value })} />
                    </div>
                  </div>
                  <button type="submit" style={styles.primaryBtnSmall}>Update Finance Ledger</button>
                </form>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

const styles = {
  appShell: { fontFamily: "'Inter', system-ui, sans-serif", background: "#060b16", minHeight: "100vh", color: "#e2e8f0" },
  header: { background: "linear-gradient(90deg, #0b1324 0%, #0f172a 100%)", borderBottom: "1px solid #1e293b", padding: "12px 20px", display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 },
  logoOrb: { width: 36, height: 36, borderRadius: 10, background: "#0f2942", border: "1px solid #38bdf844", display: "flex", alignItems: "center", justifyContent: "center" },
  roleBadge: { background: "#0f2942", color: "#38bdf8", border: "1px solid #38bdf855", padding: "2px 8px", borderRadius: 999, fontSize: 10, fontWeight: 700 },
  navBtn: { background: "#0f172a", color: "#94a3b8", border: "1px solid #1e293b", padding: "7px 12px", borderRadius: 8, cursor: "pointer", fontSize: 12, display: "inline-flex", alignItems: "center", gap: 6 },
  navActive: { background: "linear-gradient(135deg, #0284c7 0%, #2563eb 100%)", color: "#fff", border: "1px solid #38bdf866", padding: "7px 12px", borderRadius: 8, cursor: "pointer", fontSize: 12, fontWeight: 600, display: "inline-flex", alignItems: "center", gap: 6 },
  vahanCfgBtn: { background: "#0f172a", color: "#38bdf8", border: "1px solid #38bdf844", padding: "6px 10px", borderRadius: 8, cursor: "pointer", fontSize: 11, fontWeight: 600, display: "inline-flex", alignItems: "center", gap: 5 },
  vahanDrawer: { background: "#0b1324", borderBottom: "1px solid #38bdf844", padding: "12px 20px" },
  logoutBtn: { background: "#1e293b", color: "#f87171", border: "none", padding: 7, borderRadius: 8, cursor: "pointer" },
  kpiGrid: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 10, padding: "14px 20px" },
  kpiCard: { background: "#0b1324", border: "1px solid #1e293b", borderRadius: 10, padding: "12px 14px" },
  kpiLabel: { fontSize: 10, fontWeight: 700, letterSpacing: "0.06em", color: "#94a3b8" },
  kpiVal: { fontSize: 22, fontWeight: 800, marginTop: 4, color: "#f8fafc" },
  mainLayout: { display: "grid", gridTemplateColumns: "1.2fr 1fr", gap: 16, padding: "0 20px 24px" },
  leftPane: { background: "#0b1324", border: "1px solid #1e293b", borderRadius: 12, padding: 16 },
  rightPane: { background: "#0b1324", border: "1px solid #1e293b", borderRadius: 12, padding: 16 },
  secTitle: { margin: 0, fontSize: 16, color: "#f8fafc" },
  filterBtn: { background: "#0f172a", color: "#94a3b8", border: "1px solid #1e293b", padding: "5px 10px", borderRadius: 999, fontSize: 11, cursor: "pointer" },
  filterActive: { background: "#e2e8f0", color: "#0f172a", border: "1px solid #e2e8f0", padding: "5px 10px", borderRadius: 999, fontSize: 11, fontWeight: 700, cursor: "pointer" },
  filterFollowUp: { background: "#451a0366", color: "#fbbf24", border: "1px solid #f59e0b55", padding: "5px 10px", borderRadius: 999, fontSize: 11, fontWeight: 600, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4 },
  filterFollowUpActive: { background: "#f59e0b", color: "#0f172a", border: "1px solid #f59e0b", padding: "5px 10px", borderRadius: 999, fontSize: 11, fontWeight: 700, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4 },
  filterAnniv: { background: "#50072466", color: "#f472b6", border: "1px solid #ec489955", padding: "5px 10px", borderRadius: 999, fontSize: 11, fontWeight: 600, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4 },
  filterAnnivActive: { background: "#ec4899", color: "#fff", border: "1px solid #ec4899", padding: "5px 10px", borderRadius: 999, fontSize: 11, fontWeight: 700, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4 },
  filterIns: { background: "#064e3b66", color: "#34d399", border: "1px solid #10b98155", padding: "5px 10px", borderRadius: 999, fontSize: 11, fontWeight: 600, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4 },
  filterInsActive: { background: "#10b981", color: "#0f172a", border: "1px solid #10b981", padding: "5px 10px", borderRadius: 999, fontSize: 11, fontWeight: 700, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4 },
  filterTax: { background: "#0c4a6e66", color: "#38bdf8", border: "1px solid #38bdf855", padding: "5px 10px", borderRadius: 999, fontSize: 11, fontWeight: 600, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4 },
  filterTaxActive: { background: "#38bdf8", color: "#0f172a", border: "1px solid #38bdf8", padding: "5px 10px", borderRadius: 999, fontSize: 11, fontWeight: 700, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 4 },
  missionCard: { border: "1px solid #1e293b", borderRadius: 10, padding: 13, marginBottom: 10, background: "#0f172a" },
  intentTag: { background: "#060b16", border: "1px solid #334155", fontSize: 10, fontWeight: 700, padding: "2px 8px", borderRadius: 5, letterSpacing: "0.04em" },
  vahanBadge: { background: "#064e3b", color: "#34d399", border: "1px solid #10b98166", fontSize: 10, fontWeight: 700, padding: "2px 7px", borderRadius: 5 },
  statusTag: { background: "#1e293b", color: "#cbd5e1", fontSize: 10, fontWeight: 600, padding: "2px 8px", borderRadius: 5 },
  waBtn: { background: "#16a34a", color: "#fff", border: "none", padding: "6px 11px", borderRadius: 7, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, fontWeight: 600 },
  annivWaBtn: { background: "linear-gradient(135deg, #db2777 0%, #9333ea 100%)", color: "#fff", border: "none", padding: "6px 11px", borderRadius: 7, cursor: "pointer", display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, fontWeight: 600 },
  callBtn: { background: "#0284c7", color: "#fff", textDecoration: "none", padding: "6px 11px", borderRadius: 7, display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, fontWeight: 600 },
  outlineBtn: { background: "#0b1324", color: "#e2e8f0", border: "1px solid #334155", padding: "6px 11px", borderRadius: 7, cursor: "pointer", fontSize: 12 },
  vahanVerifyBtn: { background: "linear-gradient(135deg, #0284c7 0%, #0ea5e9 100%)", color: "#fff", border: "none", padding: "8px 12px", borderRadius: 8, cursor: "pointer", fontSize: 12, fontWeight: 700, display: "inline-flex", alignItems: "center", gap: 6 },
  vahanVerifiedBtn: { background: "#064e3b", color: "#34d399", border: "1px solid #10b98166", padding: "8px 12px", borderRadius: 8, cursor: "pointer", fontSize: 12, fontWeight: 700, display: "inline-flex", alignItems: "center", gap: 6 },
  pill: { background: "#0f172a", color: "#94a3b8", border: "1px solid #1e293b", padding: "5px 11px", borderRadius: 999, fontSize: 12, cursor: "pointer" },
  pillActive: { background: "#38bdf8", color: "#0f172a", border: "1px solid #38bdf8", padding: "5px 11px", borderRadius: 999, fontSize: 12, fontWeight: 700, cursor: "pointer" },
  vehicleRow: { border: "1px solid #1e293b", borderRadius: 9, padding: 11, marginBottom: 8, cursor: "pointer", background: "#0f172a" },
  subCard: { border: "1px solid #1e293b", borderRadius: 9, padding: 12, marginTop: 12, background: "#0f172a" },
  emptyWorkspace: { color: "#64748b", padding: 40, textAlign: "center", fontSize: 14 },
  emptyBox: { color: "#64748b", padding: 24, textAlign: "center", fontSize: 13, border: "1px dashed #1e293b", borderRadius: 10 },
  input: { width: "100%", boxSizing: "border-box", padding: "8px 10px", borderRadius: 7, border: "1px solid #334155", background: "#060b16", color: "#f8fafc", marginBottom: 8, fontSize: 13 },
  label: { display: "block", fontSize: 11, fontWeight: 600, marginBottom: 3, color: "#94a3b8" },
  primaryBtn: { width: "100%", background: "linear-gradient(135deg, #0284c7 0%, #2563eb 100%)", color: "#fff", border: "none", padding: "10px 14px", borderRadius: 8, fontWeight: 700, cursor: "pointer" },
  primaryBtnSmall: { background: "#0284c7", color: "#fff", border: "none", padding: "8px 12px", borderRadius: 7, fontWeight: 600, cursor: "pointer", fontSize: 12 },
  uploadLabel: { background: "#1e293b", color: "#38bdf8", border: "1px solid #38bdf844", padding: "4px 9px", borderRadius: 6, fontSize: 11, cursor: "pointer" },
  linkBtn: { background: "none", border: "none", color: "#38bdf8", cursor: "pointer", fontSize: 12, textDecoration: "underline" },
  formGrid: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 },
  cardBox: { padding: 4 },
  preBox: { background: "#060b16", color: "#38bdf8", border: "1px solid #1e293b", padding: 12, borderRadius: 8, fontSize: 12, overflowX: "auto", marginTop: 12 },
  loginWrap: { display: "flex", justifyContent: "center", alignItems: "center", minHeight: "100vh", background: "radial-gradient(circle at top, #0f2942 0%, #060b16 65%)" },
  loginCard: { background: "#0b1324", border: "1px solid #1e293b", padding: 30, borderRadius: 14, width: 350, boxShadow: "0 20px 40px rgba(0,0,0,0.5)" },
  errBox: { background: "#450a0a", color: "#fca5a5", border: "1px solid #dc2626", padding: 8, borderRadius: 7, fontSize: 12, marginBottom: 10 },
};
