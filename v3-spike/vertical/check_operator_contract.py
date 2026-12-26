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
    parser.feed((ROOT / "operator.html").read_text(encoding="utf-8"))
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
    if errors:
        print("GAMMA_OPERATOR_CONTRACT_FAIL")
        print("\n".join(errors))
        return 1
    print("GAMMA_OPERATOR_CONTRACT_PASS — source-only, not runtime-qualified")
    return 0

if __name__ == "__main__":
    sys.exit(main())
