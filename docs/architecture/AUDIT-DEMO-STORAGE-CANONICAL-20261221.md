# AIOps V3 Demo — audit de correspondance Storage et catalogue Enterprise

**Date :** 21 décembre 2026. **Source exacte :** `830bfb0d82344e4ff43c61c5c6d83ce45f6808af` (PR #1147). Audit en lecture seule, sans aucune modification d'Enterprise ni publication d'Evidence. Le catalogue Discovery ne constitue pas un registre Policy.

## Synthèse vérifiée

Le résultat part des 42 couples catalogue/moteur déjà qualifiés localement (24 bloc, 18 NAS), de `arrayCase()` et `NAS_CANONICAL` réellement exécutés par Node, et de `list_enterprise_incidents("storage")` (17 types de découverte dans le snapshot).

| État | Cas | Signification |
|---|---:|---|
| CANDIDATE_DISCOVERY_ONLY | 24 | Le type candidat existe ; ni liaison d'actif ni admission Enterprise n'est prouvée |
| EXISTING_TYPE_REVIEW | 4 | Type existant à réutiliser après revue sémantique et typage des actifs |
| NO_EXACT_TYPE_IN_SNAPSHOT | 13 | Aucun type précisément concordant dans le catalogue inspecté |
| ASSET_FAMILY_MISMATCH | 1 | Candidat historique incohérent entre bloc et NAS |
| TOTAL | 42 | Les 42 restent démontrables localement ; aucune promotion automatique |

Les 17 cas initialement `null` se répartissent en 4 réutilisations candidates et 13 sans équivalent exact. Parmi les 25 valeurs non nulles, une correspondance historique est suspecte. Les 24 autres restent des candidats de découverte, pas des incidents canoniques qualifiés.

## Réutilisations prioritaires — ONTAP bloc

| ID (préfixe storage.block.ontap.) | Type existant proposé pour revue | Actif canonique | Signal catalogue |
|---|---|---|---|
| capacity | SAN_CAPACITY | SAN_VOLUME | free_bytes |
| path-loss | SAN_MULTIPATH_DEGRADED | SAN_PATH | active_paths |
| replication-link | SAN_REPLICATION_LAG | SAN_VOLUME | replication_lag_seconds |
| replication-lag | SAN_REPLICATION_LAG | SAN_VOLUME | replication_lag_seconds |

Les quatre scénarios utilisent les mêmes états de modèle bloc que PowerMax, PowerStore et FlashArray. Attention : les octets libres du pool ne prouvent pas à eux seuls le périmètre d'un volume ; le nombre de chemins ne prouve pas une E/S ; un lien de réplication restauré ne suffit pas à établir le retour dans le RPO. Ne renseigner le type canonique qu'après liaison explicite du véritable actif de démonstration au Twin et contrôle indépendant de la télémétrie, de l'identité Run et de sa révision. Conserver les ID publics du catalogue.

## Lacunes exactes — 13 cas

| Famille | Profils | Cas | Nombre | Pourquoi ne pas forcer une correspondance |
|---|---|---|---:|---|
| Snapshot local bloc | powermax, powerstore, flasharray | snapshot-failure | 3 | NAS_SNAPSHOT_FAILURE attend NAS_VOLUME ; BACKUP_FAILURE n'est pas le même signal |
| Copie distante bloc | powermax, powerstore, flasharray, ontap | snapshot-copy-lag | 4 | Le retard d'une copie snapshot ne prouve pas un retard de réplication volume |
| Réplication NAS | ontap-nas, flashblade, powerscale | replication-link, replication-lag | 6 | Les services fichiers n'établissent pas un incident SAN_VOLUME |

Recherche de PR ciblée sur SAN_SNAPSHOT_FAILURE, SAN_SNAPSHOT_COPY_LAG et NAS_REPLICATION_LAG : aucun résultat retourné ; ce n'est pas une preuve d'absence exhaustive hors du snapshot. Ne pas ajouter de types au registre Enterprise uniquement pour rendre la démonstration verte. Conserver les signaux et reçus bruts, la causalité UNKNOWN lorsque non démontrée et l'abstention en l'absence de correspondance.

## Écart historique supplémentaire — ONTAP snapshot bloc

`storage.block.ontap.snapshot-failure` remonte `NAS_SNAPSHOT_FAILURE` via `arrayCase`. Or `array-model.mjs` / `server.mjs` projettent la cible `lab-array-01`, et le catalogue Enterprise attend `NAS_VOLUME`. Ce candidat ne doit pas être promu automatiquement. La recette historique GAMMA et l'observateur valident cette valeur brute : conserver les anciennes preuves, ne pas réécrire leurs octets ni leurs empreintes, et traiter l'écart de classification dans un delta coordonné du modèle, du mock, de l'observateur et du lecteur GAMMA. Les autres cas `ontap-nas` restent distincts.

## Exécution reproductible

Depuis la racine du checkout exact, enregistrer le code ci-dessous dans un fichier temporaire, exécuter `python3 /tmp/audit-storage.py` puis conserver son JSON. Le test invoque les modèles JS réels ; il ne démarre pas le simulateur et ne refait pas sa recette HTTP. Les comptes fixes ci-dessous sont une assertion du **snapshot** et doivent être revus lors d'une évolution volontaire du catalogue.

```python
import json, subprocess, sys
from pathlib import Path
root = Path.cwd()
storage = root / 'v3-spike/kit/san-sim'
vertical = root / 'v3-spike/vertical'
sys.path[:0] = [str(storage), str(vertical)]
from collections import Counter
from multivendor_catalog import catalog
from enterprise_incident_portfolio import list_enterprise_incidents
from enterprise_incident_portfolio import get_enterprise_incident
rows=catalog()["scenarios"]
actual=json.loads(subprocess.check_output(["node","--input-type=module","-e","import {arrayCase} from './array-model.mjs';import {NAS_CANONICAL} from './nas-model.mjs';let s='';for await(const c of process.stdin)s+=c;console.log(JSON.stringify(JSON.parse(s).map(r=>r.family==='block'?arrayCase(r.profile,r.simulator_scenario):NAS_CANONICAL[r.simulator_scenario])))"],input=json.dumps(rows),text=True,cwd=storage))
registry={r["incident_type"]:r for r in list_enterprise_incidents("storage")}
review={"capacity":"SAN_CAPACITY","path-loss":"SAN_MULTIPATH_DEGRADED","replication-link":"SAN_REPLICATION_LAG","replication-lag":"SAN_REPLICATION_LAG"}
out=[]
for row,current in zip(rows,actual,strict=True):
    family,profile,scenario=row["family"],row["profile"],row["simulator_scenario"]
    suggested=None
    if current:
        entry=get_enterprise_incident(current)
        assert current in registry and entry["action_authorized"] is False
        state="CANDIDATE_DISCOVERY_ONLY"
        if family=="block" and current.startswith("NAS_"):
            state="ASSET_FAMILY_MISMATCH"
            reason="block model projects lab-array-01; canonical type expects NAS_VOLUME"
        else: reason="existing candidate; no typed Enterprise Run or asset admission"
        canonical=entry
    elif family=="block" and profile=="ontap" and scenario in review:
        suggested=review[scenario]
        canonical=get_enterprise_incident(suggested)
        state="EXISTING_TYPE_REVIEW"
        reason="same block model signal as other arrays; typed SAN asset and scope not established"
    else:
        canonical=None
        state="NO_EXACT_TYPE_IN_SNAPSHOT"
        reason=("local block snapshot failure differs from NAS/backup" if scenario=="snapshot-failure" else
                "remote snapshot-copy lag differs from volume replication lag" if scenario=="snapshot-copy-lag" else
                "NAS file-service replication does not establish a SAN volume incident")
    out.append({"id":row["id"],"current":current,"candidate_for_review":suggested,"state":state,
                "catalog_asset_type":canonical["asset_type"] if canonical else None,
                "catalog_signal":canonical["signal"] if canonical else None,
                "reason":reason,"enterprise_admitted":False,"action_authorized":False})
assert len(out)==42
counts=Counter(r["state"] for r in out)
assert counts=={"CANDIDATE_DISCOVERY_ONLY":24,"ASSET_FAMILY_MISMATCH":1,"EXISTING_TYPE_REVIEW":4,"NO_EXACT_TYPE_IN_SNAPSHOT":13},counts
assert all(not r["enterprise_admitted"] and not r["action_authorized"] for r in out)
print(json.dumps({"schema":"storage-canonical-audit.v1","storage_catalog_size":len(registry),"summary":counts,"rows":out},indent=2))
```

## Décision de convergence

- Priorité : démontrer une seule admission canonique ONTAP **bloc** de bout en bout avec liaison d'actif et Evidence native, puis appliquer le même contrat aux trois autres cas s'il est compatible.
- Ne pas renommer les ID publics ni reclassifier les anciens brouillons. Vérifier la compatibilité des lecteurs avec les versions historiques.
- Catalogue Discovery : `maturity=PLANNED`, `operational_decision=DENY`, `action_authorized=false`. Aucun droit Worker/HITL, Verify, ni preuve I/O ne peut en être déduit.
- La redistribution Demo reste optionnelle : pas de dépendance Enterprise→Demo, ni de modification ou redéploiement du cœur pour installer la Demo.
- Sources de preuve : [42 scénarios API](https://github.com/alimtalbi-ata/aiops/pull/1147#issuecomment-7918431537), [144 brouillons Evidence](https://github.com/alimtalbi-ata/aiops/pull/1147#issuecomment-7918503604), sources `array-model.mjs`, `nas-model.mjs`, `datacenter_incident_catalog.py`, `enterprise_incident_portfolio.py`.
