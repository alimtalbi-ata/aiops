"""Proposed Demo contract; no live Enterprise endpoint is assumed."""
import json
import sys

REQUIRED = {"synthetic_ingest": 1, "evidence_read": 1}
def negotiate(doc):
    if not isinstance(doc, dict) or doc.get("product") != "AIOps Enterprise":
        raise ValueError("unknown product")
    if type(doc.get("contract_major")) is not int or doc["contract_major"] != 1:
        raise ValueError("incompatible contract")
    caps = doc.get("capabilities")
    if not isinstance(caps, dict):
        raise ValueError("missing capabilities")
    for name, version in REQUIRED.items():
        if type(caps.get(name)) is not int or caps[name] != version:
            raise ValueError("unsupported capability: " + name)
    return {"compatible": True, "contract_major": 1, "capabilities": REQUIRED,
            "classification": "COMPATIBILITY_DOCUMENT_ONLY",
            "connected": False, "production_authorized": False}

def selftest():
    valid = {"product":"AIOps Enterprise","contract_major":1,"capabilities":dict(REQUIRED)}
    assert negotiate(valid)["compatible"]
    for bad in [{}, {**valid,"contract_major":2}, {**valid,"contract_major":True},
                {**valid,"capabilities":{}}, {**valid,"capabilities":{"synthetic_ingest":1,"evidence_read":2}}]:
        try:
            negotiate(bad)
        except ValueError:
            continue
        raise AssertionError("incompatible document accepted")
    print("PASS: proposed contract, one positive and five negative fixtures")

if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
    elif len(sys.argv)==2:
        try:
            with open(sys.argv[1]) as f:
                print(json.dumps(negotiate(json.load(f)),sort_keys=True))
        except (ValueError,OSError) as exc:
            sys.exit("DENY: "+str(exc))
    else:
        sys.exit("usage: enterprise_compat.py --selftest | capability-document.json")
