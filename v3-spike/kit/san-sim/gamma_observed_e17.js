function validOntapCopies(mapping) {
  const ids = mapping.published_evidence_ids;
  return ids === undefined || (Array.isArray(ids) && ids.length === 3 &&
    ids.every(id => typeof id === "string" && /^EVD-[A-F0-9]{16}$/.test(id)) &&
    new Set([...mapping.source_evidence_ids, ...ids]).size === 6);
}

/* Optional authenticated same-origin Core mapping. The server independently
 * authorizes E17 and reads the canonical Core Run; no browser-supplied tenant.
 */
async function readGammaOntapCoreMapping(runId) {
  "use strict";
  if (typeof runId !== "string" || !/^RUN-[A-F0-9]{16}$/.test(runId))
    throw new Error("Invalid ONTAP Run identifier");
  const response = await fetch(
    "/api/v1/demo/ontap-core-mapping?run_id=" + encodeURIComponent(runId),
    {method: "GET", credentials: "same-origin", redirect: "error",
     cache: "no-store", headers: {"Accept": "application/json"}}
  );
  if (!response.ok) throw new Error("Core mapping unavailable");
  const result = await response.json();
  if (result?.schema !== "aiops.demo.ontap-core-publication-map.v1" ||
      result.source_e17_run_id !== runId ||
      result.core_readback_verified !== true ||
      result.source_to_core_provenance_verified !== false ||
      result.source_evidence_attached_to_core !== false ||
      result.tenant_acl_qualified !== false ||
      result.production_authorized !== false ||
      result.diagnosis_executed !== false ||
      result.remediation_executed !== false ||
      !/^INC-CI-INGEST-[a-f0-9]{32}$/.test(result.source_e17_incident_id) ||
      !/^RUN-[A-F0-9]{16}$/.test(result.published_core_run_id) ||
      result.published_core_run_id === runId ||
      !/^INC-CI-INGEST-[a-f0-9]{32}$/.test(result.published_core_incident_id) ||
      !["CREATED", "RUNNING", "WAITING", "BLOCKED", "RESOLVED", "FAILED", "CANCELLED"].includes(result.published_core_status) ||
      !Array.isArray(result.source_evidence_ids) ||
      result.source_evidence_ids.length !== 3 ||
      !validOntapCopies(result) ||
      new Set(result.source_evidence_ids).size !== 3 ||
      result.source_evidence_ids.some(id => !/^EVD-[A-F0-9]{16}$/.test(id)))
    throw new Error("Unverified Core mapping");
  return result;
}

/* Optional same-origin transport for the trusted Demo HTTP route.
 * The server owns E17 authorization and Enterprise bearer credentials.
 * Never send tenant, token, receipt, or Evidence IDs from the browser.
 */
async function readGammaOntapEnterpriseEvidence(runId) {
  "use strict";
  if (typeof runId !== "string" || !/^RUN-[A-F0-9]{16}$/.test(runId))
    throw new Error("Invalid Core Run identifier");
  const response = await fetch(
    "/api/v1/demo/ontap-enterprise-evidence?run_id=" + encodeURIComponent(runId),
    {method: "GET", credentials: "same-origin", redirect: "error",
     cache: "no-store", headers: {"Accept": "application/json"}}
  );
  if (!response.ok) throw new Error("Enterprise Evidence readback unavailable");
  const result = await response.json();
  if (!result || result.schema !== "aiops.demo.enterprise-three-phase-readback.v1"
      || result.source_readback_verified !== true
      || result.source_to_core_provenance_verified !== false
      || result.source_evidence_attached_to_core !== false
      || result.tenant_acl_qualified !== false
      || result.core_admitted !== false
      || !Array.isArray(result.phases) || result.phases.length !== 3
      || result.phases.some((phase, index) =>
           phase?.phase !== ["BASELINE", "DEGRADED", "RESTORED"][index]
           || typeof phase.external_id !== "string" || !phase.external_id
           || typeof phase.evidence_id !== "string" || !phase.evidence_id
           || !/^[a-f0-9]{64}$/.test(phase.source_sha256))
      || ["external_id", "evidence_id", "source_sha256"].some(
           key => new Set(result.phases.map(phase => phase[key])).size !== 3))
    throw new Error("Unverified Enterprise Evidence readback");
  return result;
}

async function readGammaOntapObservations(runId) {
  "use strict";
  if (typeof runId !== "string" || !/^RUN-[A-F0-9]{16}$/.test(runId))
    throw new Error("Invalid ONTAP Run identifier");
  const response = await fetch(
    "/api/v1/demo/ontap-observations?run_id=" + encodeURIComponent(runId),
    {method: "GET", credentials: "same-origin", redirect: "error",
     cache: "no-store", headers: {"Accept": "application/json"}}
  );
  if (!response.ok) throw new Error("ONTAP observations unavailable");
  const result = await response.json();
  if (result?.schema !== "gamma.ontap.synthetic-paths.v1" ||
      result.run !== runId || result.core_admitted !== false ||
      result.diagnosis_status !== "NOT_EXECUTED" ||
      result.remediation_status !== "NOT_EXECUTED" ||
      !Array.isArray(result.observations) || result.observations.length !== 3 ||
      !Array.isArray(result.timeline) || result.timeline.length !== 3)
    throw new Error("Unverified ONTAP observations");
  return result;
}

/* Load after GAMMA operator.html. Only the authenticated host supplies read(run). */
function mountGammaOntap(read, readCoreMapping, readEnterpriseEvidence) {
  "use strict";
  const status = document.querySelector("#e17-recovery #e17-state");
  const input = document.getElementById("e17-original");
  if (!status || !input || typeof read !== "function" || document.getElementById("ontap-e17"))
    throw new Error("GAMMA E17 host required");
  const panel = document.createElement("section");
  panel.id = "ontap-e17";
  panel.setAttribute("aria-label", "Observation des chemins ONTAP");
  panel.innerHTML = `
    <style>
      #ontap-e17{background:#f6f9fc;border:1px solid #cbd9e7;border-radius:10px;padding:15px 18px;margin:12px 0;color:#173652}
      #ontap-e17 .ot-head{display:flex;align-items:center;justify-content:space-between;gap:12px}
      #ontap-e17 h3{margin:0;font:650 17px/1.5 system-ui;color:#122f4a}
      #ontap-e17 .ot-label{font:650 11px/1.6 system-ui;letter-spacing:1.2px;color:#186878}
      #e17-recovery #ontap-e17 button{background:#145e79;color:white;padding:8px 16px;min-height:36px;font-size:14px;border:0}
      #ontap-e17 .ot-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:10px 0}
      #ontap-e17 .ot-phase{background:white;border:1px solid #dae3ee;border-radius:7px;padding:12px;min-width:0}
      #ontap-e17 .ot-phase b{display:block;font:650 14px/1.5 system-ui;color:#244967}
      #ontap-e17 .ot-phase strong{display:block;font:650 20px/1.6 system-ui;color:#156553}
      #ontap-e17 .ot-phase[data-loss] strong{color:#995004}
      #ontap-e17 .ot-bar{display:flex;gap:5px;margin:4px 0 10px}
      #ontap-e17 .ot-bar i{flex:1;background:#258377;height:7px;border-radius:4px}
      #ontap-e17 [data-loss] .ot-bar i:last-child{background:repeating-linear-gradient(120deg,#f9dca8 0 4px,#fff3dd 4px 8px)}
      #ontap-e17 .ot-core{border:1px solid #b8cadb;background:white;border-radius:7px;padding:12px;margin:12px 0}
      #ontap-e17 .ot-timeline{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;padding:0;list-style:none;margin:12px 0}
      #ontap-e17 .ot-timeline li{border-left:3px solid #258377;padding:5px 10px;background:white;min-width:0}
      #ontap-e17 .ot-timeline b{display:block;font:650 13px/1.5 system-ui}
      @media(max-width:850px){#ontap-e17 .ot-grid,#ontap-e17 .ot-timeline{grid-template-columns:1fr}}
      #ontap-e17 code{display:block;color:#465d74;font:12px/1.6 monospace;overflow-wrap:anywhere;white-space:normal}
      #ontap-e17 .ot-message,#ontap-e17 small{display:block;margin:6px 0 0;color:#375168;font:13px/1.5 system-ui;overflow-wrap:anywhere}
    </style>
    <div class="ot-head"><div><div class="ot-label">STOCKAGE · DONNÉES SYNTHÉTIQUES</div>
      <h3>Redondance des chemins ONTAP</h3></div>
      <button type="button">Lire les observations</button></div>
    <div class="ot-core" hidden><button type="button" class="ot-core-read">Vérifier le Run Core</button><div class="ot-core-result" role="status"></div></div>
    <div class="ot-core ot-evidence" hidden><button type="button" class="ot-evidence-read">Relire les Evidence Enterprise</button><div class="ot-evidence-result" role="status"></div></div>
    <div class="ot-message" role="status"></div><div class="ot-data"></div>`;
  status.after(panel);
  const catalogue = document.querySelector(".gamma-catalogue .gamma-primary");
  if (catalogue) {
    const link = document.createElement("a");
    link.className = "ux-back";
    link.href = "#e17-recovery";
    link.textContent = "Examiner un incident ONTAP";
    link.addEventListener("click", () => input.focus({preventScroll: true}));
    catalogue.append(link);
  }
  const message = panel.querySelector(".ot-message");
  const data = panel.querySelector(".ot-data");
  const button = panel.querySelector(".ot-head button");
  const corePanel = panel.querySelector(".ot-core");
  const coreButton = panel.querySelector(".ot-core-read");
  const coreResult = panel.querySelector(".ot-core-result");
  const evidencePanel = panel.querySelector(".ot-evidence");
  const evidenceButton = panel.querySelector(".ot-evidence-read");
  const evidenceResult = panel.querySelector(".ot-evidence-result");
  let evidenceRequest = 0;
  let loadedRun = null;
  let loadedIncident = null;
  let loadedEvidence = null;
  let generation = 0;
  let coreRequest = 0;
  function clear() {
    generation++;
    coreRequest++;
    evidenceRequest++;
    evidenceButton.disabled = false;
    evidencePanel.hidden = true;
    evidenceResult.replaceChildren();
    coreButton.disabled = false;
    data.replaceChildren();
    loadedRun = null;
    loadedIncident = null;
    loadedEvidence = null;
    corePanel.hidden = true;
    coreResult.replaceChildren();
    message.textContent = "Lecture seule du Run de l’incident.";
  }
  clear();
  new MutationObserver(clear).observe(status, {childList:true});
  input.addEventListener("input", clear);
  window.addEventListener("pagehide", clear);
  function node(tag, value) {
    const n = document.createElement(tag);
    n.textContent = value;
    return n;
  }
  button.addEventListener("click", async () => {
    clear();
    const ticket = generation, run = input.value.trim();
    const current = () => generation === ticket && input.value.trim() === run;
    if (!/^RUN-[A-F0-9]{16}$/.test(run)) {
      message.textContent = "Sélectionnez un Run d’incident valide.";
      return;
    }
    message.textContent = "Vérification des trois observations…";
    try {
      const result = await read(run);
      if (!current()) return;
      const rows = result?.observations;
      if (result?.schema !== "gamma.ontap.synthetic-paths.v1" || result.run !== run ||
          typeof result.incident !== "string" || !/^INC-CI-INGEST-[a-f0-9]{32}$/.test(result.incident) ||
          !Array.isArray(rows) || rows.length !== 3 || new Set(rows.map(r => r.evidence)).size !== 3)
        throw new Error();
      const events = result.timeline;
      if (!Array.isArray(events) || events.length !== 3 || result.core_admitted !== false ||
          result.diagnosis_status !== "NOT_EXECUTED" || result.remediation_status !== "NOT_EXECUTED")
        throw new Error();
      const grid = document.createElement("div");
      grid.className = "ot-grid";
      for (const [i,r] of rows.entries()) {
        if (r.phase !== ["BASELINE","DEGRADED","RESTORED"][i] || r.revision !== i+1 ||
            r.expected !== 2 || r.active !== [2,1,2][i] || typeof r.evidence !== "string" ||
            !/^EVD-[A-F0-9]{16}$/.test(r.evidence)) throw new Error();
        const event = events[i];
        if (event?.phase !== r.phase || event.revision !== r.revision ||
            event.evidence_id !== r.evidence || event.source !== "SYNTHETIC_LAB") throw new Error();
        const card = ontapPhaseCard(i, r, r.evidence);
        grid.append(card);
      }
      message.textContent = run + "  ·  " + result.incident;
      loadedRun = run;
      loadedIncident = result.incident;
      loadedEvidence = rows.map(r => r.evidence);
      corePanel.hidden = typeof readCoreMapping !== "function";
      evidencePanel.hidden = typeof readEnterpriseEvidence !== "function";
      const timeline = document.createElement("ol");
      timeline.className = "ot-timeline";
      timeline.setAttribute("aria-label", "Chronologie des observations Evidence");
      for (const [i, r] of rows.entries()) {
        const event = document.createElement("li");
        event.append(node("b", ["État initial", "Perte de redondance", "Retour à la redondance"][i]),
                     node("code", "Révision " + r.revision + " · " + r.evidence));
        timeline.append(event);
      }
      data.replaceChildren(grid, timeline,
        node("small", "Chronologie issue des observations synthétiques relues via E17. Incident Core non confirmé ici. Diagnostic IA non exécuté. Aucune remédiation exécutée."));
    } catch {
      if (current()) {
        data.replaceChildren();
        message.textContent = "Observations indisponibles pour cette session.";
      }
    }
  });
  evidenceButton.addEventListener("click", async () => {
    const run = loadedRun, evidence = loadedEvidence, ticket = generation;
    if (!run || typeof readEnterpriseEvidence !== "function" || evidenceButton.disabled) return;
    const requestId = ++evidenceRequest;
    evidenceButton.disabled = true;
    evidenceResult.textContent = "Relecture des trois Evidence Enterprise…";
    try {
      // The authenticated host owns authorization and bearer; the browser passes only the selected run.
      const result = await readEnterpriseEvidence(run);
      if (ticket !== generation || requestId !== evidenceRequest ||
          loadedRun !== run || input.value.trim() !== run) return;
      if (result?.schema !== "aiops.demo.enterprise-three-phase-readback.v1" ||
          result.source_readback_verified !== true ||
          result.source_to_core_provenance_verified !== false ||
          result.source_evidence_attached_to_core !== false ||
          result.tenant_acl_qualified !== false || result.core_admitted !== false ||
          !Array.isArray(result.phases) || result.phases.length !== 3 ||
          !result.phases.every((p, i) =>
            p?.phase === ["BASELINE", "DEGRADED", "RESTORED"][i] &&
            typeof p.external_id === "string" && p.external_id.length > 0 &&
            typeof p.evidence_id === "string" && p.evidence_id.length > 0 &&
            /^[a-f0-9]{64}$/.test(p.source_sha256)) ||
          new Set(result.phases.map(p => p.evidence_id)).size !== 3 ||
          new Set(result.phases.map(p => p.external_id)).size !== 3 ||
          new Set(result.phases.map(p => p.source_sha256)).size !== 3)
        throw new Error("Unverified Enterprise readback");
      evidenceResult.replaceChildren(
        node("b", "Trois sources Enterprise relues et vérifiées"),
        ...result.phases.map(p => node("code", p.phase + " · " + p.evidence_id + " · SHA256 " + p.source_sha256.slice(0, 12) + "…")),
        node("small", "Sources E17 relues. La provenance et le rattachement au Run publié restent non vérifiés par cette lecture."));
    } catch {
      if (ticket === generation && requestId === evidenceRequest && loadedRun === run)
        evidenceResult.textContent = "Relecture Enterprise indisponible ou non vérifiée.";
    } finally {
      if (ticket === generation && requestId === evidenceRequest) evidenceButton.disabled = false;
    }
  });
  coreButton.addEventListener("click", async () => {
    const run = loadedRun, incident = loadedIncident, evidence = loadedEvidence, ticket = generation;
    if (!run || typeof readCoreMapping !== "function" || coreButton.disabled) return;
    const requestId = ++coreRequest;
    coreButton.disabled = true;
    coreResult.textContent = "Relecture authentifiée du Run Core…";
    try {
      const mapping = await readCoreMapping(run);
      if (ticket !== generation || requestId !== coreRequest || loadedRun !== run || input.value.trim() !== run) return;
      if (mapping?.schema !== "aiops.demo.ontap-core-publication-map.v1" ||
          mapping.source_e17_run_id !== run ||
          mapping.source_e17_incident_id !== incident ||
          mapping.core_readback_verified !== true ||
          mapping.source_to_core_provenance_verified !== false ||
          mapping.source_evidence_attached_to_core !== false ||
          mapping.tenant_acl_qualified !== false ||
          mapping.production_authorized !== false ||
          mapping.diagnosis_executed !== false ||
          mapping.remediation_executed !== false ||
          !["CREATED", "RUNNING", "WAITING", "BLOCKED", "RESOLVED", "FAILED", "CANCELLED"].includes(mapping.published_core_status) ||
          !/^RUN-[A-F0-9]{16}$/.test(mapping.published_core_run_id) ||
          !/^INC-CI-INGEST-[a-f0-9]{32}$/.test(mapping.published_core_incident_id) ||
          mapping.published_core_run_id === run ||
          !Array.isArray(mapping.source_evidence_ids) ||
          mapping.source_evidence_ids.length !== 3 ||
          !validOntapCopies(mapping) ||
          !mapping.source_evidence_ids.every((id, i) => /^EVD-[A-F0-9]{16}$/.test(id) &&
            id === evidence?.[i]))
        throw new Error("Unverified Core mapping");
      coreResult.replaceChildren(
        node("b", "Run Core relu · " + mapping.published_core_status),
        node("code", mapping.published_core_run_id),
        node("code", mapping.published_core_incident_id),
        ...(mapping.published_evidence_ids ? [
          node("b", "3 copies Evidence relues pour le Run Core"),
          ...mapping.published_evidence_ids.map((id, i) =>
            node("code", ["Avant", "Incident", "Retour à la normale"][i] + " · " + id)),
          node("small", "Les trois copies Evidence ont été relues pour l’identifiant du Run publié. Leur rattachement natif au Core et la provenance ONTAP complète restent non qualifiés. Aucun diagnostic IA ni action exécutée.")
        ] : [node("small", "Correspondance indicative : provenance ONTAP → Core non vérifiée. Evidence non rattachées. Aucun diagnostic IA ni action exécutée.")]));
    } catch {
      if (ticket === generation && requestId === coreRequest && loadedRun === run)
        coreResult.textContent = "Correspondance Core indisponible ou non vérifiée.";
    } finally {
      if (ticket === generation && requestId === coreRequest) coreButton.disabled = false;
    }
  });
}

// Presentation only. The caller validates provenance and supplies the detail label.
function ontapPhaseCard(i, r, detail) {
  function node(tag, value) {
    const n = document.createElement(tag);
    n.textContent = value;
    return n;
  }
  const card = document.createElement("div");
  card.className = "ot-phase";
  if (r.active < r.expected) card.dataset.loss = "";
  const bar = document.createElement("div");
  bar.className = "ot-bar";
  bar.setAttribute("aria-hidden","true");
  bar.append(node("i",""),node("i",""));
  card.append(node("b",["01   Référence","02   Perte de redondance","03   Redondance restaurée"][i]),
    node("strong",r.active + " / 2 " + (r.active === 1 ? "chemin actif" : "chemins actifs")),
    bar,node("code",detail));
  return card;
}
