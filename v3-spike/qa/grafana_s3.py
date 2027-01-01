"""Rebuild only the S3 archive panels from the bound demo evidence."""
import json
from pathlib import Path


def build(root):
    cases = json.loads((root / "copilot/incidents.json").read_text())
    for key, case in cases.items():
        path = root / f"noc/gamma-s3-{key}.json"
        d = json.loads(path.read_text())
        panels = {p["id"]: p for p in d["panels"]}
        assert d["uid"] == path.stem and len(panels) == 8
        assert all(t in panels[7]["options"]["content"] for t in (case["run"], case["evidence"], "GLPI nº " + key))
        d["version"] = 2
        after = {obj: (status, ms) for obj, status, ms in case["after"]}
        assert set(after) <= {r[0] for r in case["during"]}
        assert len(after) == (1 if key == "3" else 3)
        for i, (obj, code, _) in enumerate(case["during"], 1):
            label = ("Image", "Description", "Vidéo")[i - 1]
            p = panels[i]
            p["title"] = label + " · HTTP"
            p["description"] = obj + " · Archive LAB. Une absence de contrôle ne vaut pas rétablissement."
            before = "#bd3b56" if code != 200 else "#256aa0"
            pairs = [("Incident", code, before)]
            if obj in after:
                pairs.append(("Contrôle", after[obj][0], "#147d73"))
            else:
                p["title"] += " · Non remesuré"
            compare(p, pairs)
        peak = panels[4]
        peak["title"] = "Durée maximale · " + ("image au contrôle" if key == "3" else "lectures S3")
        compare(peak, [("Incident", max(r[2] for r in case["during"]), "#b56724" if key == "4" else "#514ba1"),
                       ("Contrôle", max(ms for status, ms in after.values()), "#147d73")])
        chart = panels[5]
        chart["gridPos"]["h"] = 14
        chart["fieldConfig"]["defaults"]["custom"]["axisWidth"] = 100
        if key == "4":
            default = chart["fieldConfig"]["defaults"]
            default["thresholds"] = {"mode":"absolute","steps":[{"color":"transparent","value":None},{"color":"#ffcf70","value":500}]}
            default["custom"]["thresholdsStyle"] = {"mode":"dashed"}
        panels[8]["options"]["content"] = {
            "2": "**Incident** · 3 erreurs HTTP 503 sur 3. Le catalogue reste disponible.\n\n**Contrôle LAB** · 3 lectures HTTP 200. La durée d’une erreur ne mesure pas la disponibilité.",
            "3": "**Contrôle LAB** · Image HTTP 200 en 10,080 ms, empreinte identique à la référence.\n\nDescription et vidéo non remesurées. Le refus de la démo reste distinct de cette archive.",
            "4": "**Incident** · 3 lectures sur 3 dépassent 500 ms malgré HTTP 200. Sonde à 811 ms.\n\n**Contrôle LAB** · 3 lectures sous le seuil. Sonde à 7,997 ms."
        }[key]
        panels[6]["gridPos"]["h"] = 9
        panels[8]["gridPos"].update(y=17,h=5)
        path.write_text(json.dumps(d, ensure_ascii=False, indent=2)+"\n")


def compare(panel, pairs):
    panel["targets"][0]["csvContent"] = ",".join(p[0] for p in pairs)+"\n"+",".join(str(p[1]) for p in pairs)
    panel["options"].update(textMode="value_and_name", orientation="horizontal", wideLayout=False)
    panel["fieldConfig"]["overrides"] = [
        {"matcher":{"id":"byName","options":title},
         "properties":[{"id":"color","value":{"mode":"fixed","fixedColor":color}}]}
        for title, _, color in pairs
    ]


if __name__ == "__main__":
    build(Path("v3-spike/vertical"))
