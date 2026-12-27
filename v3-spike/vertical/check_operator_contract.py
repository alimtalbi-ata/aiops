#!/usr/bin/env python3
"""Fast, dependency-free GAMMA operator contract smoke check.

This is a source contract test, NOT an HTTP/OCI/browser qualification.
"""
from html.parser import HTMLParser
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
REQUIRED_IDS = {
    "overview-persisted", "overview-persisted-refresh", "overview-persisted-open",
    "overview-content", "overview-core-status", "overview-evidence-count",
    "overview-hypothesis", "overview-policy", "overview-hitl",
    "overview-journey-read", "overview-autonomy-read",
    "overview-timeline-open", "overview-verify-open",
    "overview-evidence", "overview-identity",
}
REQUIRED_SAFETY = (
    "Production DENY", "Aucune action sur les hôtes",
    "Une prévisualisation ne constitue pas une remédiation exécutée.",
    "La vérification exige des preuves distinctes.",
)

class OperatorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = set()
        self.duplicates = set()
        self.buttons = {}
        self.text = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        ident = values.get("id")
        if ident:
            if ident in self.ids:
                self.duplicates.add(ident)
            self.ids.add(ident)
            if tag == "button":
                self.buttons[ident] = values
    def handle_data(self, data):
        self.text.append(data)

def main():
    parser = OperatorParser()
    source = (ROOT / "operator.html").read_text(encoding="utf-8")
    parser.feed(source)
    errors = []
    missing = REQUIRED_IDS - parser.ids
    if missing:
        errors.append("missing operator IDs: " + ", ".join(sorted(missing)))
    if parser.duplicates:
        errors.append("duplicate IDs: " + ", ".join(sorted(parser.duplicates)))
    for ident in ("overview-persisted-refresh", "overview-persisted-open",
                  "overview-journey-read", "overview-autonomy-read",
                  "overview-timeline-open", "overview-verify-open"):
        attrs = parser.buttons.get(ident)
        if attrs is None or attrs.get("type") != "button":
            errors.append(f"{ident}: explicit type=button required")
    text = " ".join(" ".join(parser.text).split())
    for safety in REQUIRED_SAFETY:
        if safety not in text:
            errors.append("missing safety text: " + safety)
    # A visible control without its click handler is a silent operator failure.
    # This guards the actual inline JavaScript wiring, not just the HTML skeleton.
    for ident in ("overview-persisted-refresh", "overview-persisted-open",
                  "overview-journey-read", "overview-autonomy-read",
                  "overview-timeline-open", "overview-verify-open"):
        handler = f'$("' + ident + '").addEventListener("click",'
        if handler not in source:
            errors.append(f"{ident}: click handler missing")
    # The persisted catalogue must bind the opened Run and incident together.
    if 'selectDynamicRun(run,item.incident_id)' not in source:
        errors.append("persisted Run/incident binding missing")
    # Read-only verification must not implicitly claim recovery.
    if 'resetE17("UNKNOWN / DENY' not in source:
        errors.append("verification selection must start DENY")
    # A selected Run must use the scoped verified dynamic context, never a global reference.
    if '"/api/v1/incident-context/dynamic?run_id="+encodeURIComponent(run)' not in source:
        errors.append("selected Core Run endpoint missing")
    if 'r.run_id!==run' not in source or 'r.incident_id!==incident' not in source:
        errors.append("scoped Core Run/incident binding missing")
    if 'data.binding!=="VERIFIED_DYNAMIC_LAB_NODE"' not in source or 'c.tenant_acl_qualified!==false' not in source:
        errors.append("scoped Core safety fence missing")
    # Scoped Core must meet the same fail-closed safety invariants as global Core.
    core_loader = source.split('$("load-core").addEventListener("click",async()=>{', 1)
    core_loader = core_loader[1].split("\n});", 1)[0] if len(core_loader) == 2 else ""
    for required in ('core.tenant_acl_qualified!==false', 'core.policy!=="DENY"',
                     'core.rca!=="UNKNOWN"', '!Array.isArray(c.affected)',
                     '!Array.isArray(c.evidence)'):
        if required not in core_loader:
            errors.append("scoped Core invariant missing: " + required)
    # Changing the active incident must invalidate pending Core responses and stale text.
    selection = source.split("function selectDynamicRun(run,catalogueIncident=null){", 1)
    if len(selection) != 2 or not selection[1].split("\n}", 1)[0].find("++coreGeneration;") >= 0:
        errors.append("Core request generation not invalidated on selection change")
    if len(selection) != 2 or "++contextGeneration;" not in selection[1].split("\n}", 1)[0]:
        errors.append("incident context generation not invalidated on selection change")
    if len(selection) != 2 or '$("context-result").textContent="UNKNOWN / DENY — selection changed"' not in selection[1].split("\n}", 1)[0]:
        errors.append("stale incident context not cleared on selection change")
    if len(selection) != 2 or '$("core-result").textContent="UNKNOWN / DENY — selection changed"' not in selection[1].split("\n}", 1)[0]:
        errors.append("stale Core projection not cleared on selection change")
    # Core unavailability must not leave the operator in an indefinite loading state.
    if 'fetch(endpoint,{cache:"no-store",signal:AbortSignal.timeout(8000)})' not in source:
        errors.append("Core reference fetch requires a bounded timeout")
    if errors:
        print("GAMMA_OPERATOR_CONTRACT_FAIL")
        print("\n".join(errors))
        return 1
    print("GAMMA_OPERATOR_CONTRACT_PASS — source-only, not runtime-qualified")
    return 0

if __name__ == "__main__":
    sys.exit(main())
