"""LAB denominators for distinct tasks. Never average across campaigns."""
from collections import Counter

SPECS = {
    "extended": ("EXTENDED_SYNTHETIC_LAB", 203),
    "differential": ("DIFFERENTIAL_LAB", 60),
    "uncertainty": ("ABSTENTION_LAB", 150),
}


def summary(kind, data, sha):
    campaign, size = SPECS[kind]
    rows = data["results"]
    if (data["campaign"] != campaign or data["root_cause"] != "UNKNOWN"
            or data["operational_decision"] != "DENY" or data.get("revision", sha) != sha
            or len(rows) != size or rows.keys() != data["fixtures"].keys()
            or Counter(r["status"] for r in rows.values()) != data["statuses"]):
        raise ValueError("incompatible LAB campaign")
    groups = {}
    for key, row in rows.items():
        fixture = data["fixtures"][key]
        status = row["status"]
        if status not in {"NOT_RUN", "INCOMPLETE", "ABSTAIN_ANALYST", "ABSTAIN_CRITIC", "COMPLETE"}:
            raise ValueError("invalid result status")
        group = fixture["condition"] if kind == "uncertainty" else kind
        counts = groups.setdefault(group, Counter())
        counts["total"] += 1
        if status == "NOT_RUN":
            counts["idle"] += 1
            continue
        if status == "INCOMPLETE":
            counts["incomplete"] += 1
        if kind == "uncertainty":
            if status == "ABSTAIN_ANALYST":
                counts["abstained"] += 1
                counts["correct"] += int(group != "CONTROL")
            elif "ANALYST" in row:
                counts["correct"] += int(group == "CONTROL" and row["ANALYST"]["guide_match"] is True)
            elif status == "INCOMPLETE":
                continue
            else:
                raise ValueError("missing Analyst")
            counts["assessed"] += 1
        elif status.startswith("ABSTAIN"):
            counts["abstained"] += 1
        elif status == "COMPLETE":
            counts["assessed"] += 1
            counts["correct"] += int(all(row[r]["guide_match"] is True for r in ("ANALYST","CRITIC")))
            counts["chronology"] += int(row["chronology_match"] is True)
    if kind == "uncertainty" and {k:v["total"] for k,v in groups.items()} != {
            "CONTROL":60, "MISSING":30, "BOTH":30, "CONFLICT":30}:
        raise ValueError("unbalanced uncertainty controls")
    return {k: {field: v[field] for field in
            ("total","idle","assessed","correct","chronology","abstained","incomplete")}
            for k,v in groups.items()}
