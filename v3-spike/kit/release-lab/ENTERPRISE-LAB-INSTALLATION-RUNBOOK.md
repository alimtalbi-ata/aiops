# AIOPS V3 Enterprise — Runbook de réception et de démonstration LAB

État documentaire : 2026-12-08. Candidat Enterprise source `62f3cdb38baf0c8c6f8b7fcede8177d15ff2bbd3`. Ce document décrit les mécanismes qualifiés et les limites du candidat, pas une autorisation de production.

## 1. Architecture et frontière de confiance

```mermaid
flowchart TD
    A["Archives retenues : 3 571 890 017 octets"] --> B["Admission locale : SHA-256 + inventaire"]
    R["Registre bootstrap signé : 10 145 462 octets"] --> C["Docker rootless dédié"]
    B --> C
    C --> D["Registre local 127.0.0.1:15080"]
    D --> E["Enterprise : 13 services"]
    C --> F["GLPI : 2 services"]
    C --> G["Mattermost : 3 services"]
    C --> H["n8n + Gateway : 2 services"]
    H --> I["Admission Core, réseau backend"]
    G -. "Callback sans binding : DENY" .-> E
    E --> J["GAMMA / Temporal / Prometheus / Grafana / Alertmanager"]
```

Le registre est un conteneur technique supplémentaire, non inclus dans les 20 services applicatifs cibles. Les 17 références d'images du socle comprennent des images de qualification non destinées à rester en service. Les 5 références natives et 2 références n8n s'ajoutent à l'inventaire, sans constituer un BOM global dédupliqué.

Le scénario cible utilise un daemon Docker rootless dédié, des réseaux backend internes et des publications HTTP limitées à loopback. Aucun socket Docker dans les conteneurs métier. Les secrets d'installation LAB ne doivent pas apparaître dans les captures ou reçus.

## 2. Inventaire de réception

Transport conservé : [run 47935235502](https://github.com/alimtalbi-ata/aiops/actions/runs/47935235502), artefact 16111561544, 3 571 890 017 octets, SHA-256 `ab06425ededa482ed8bb35203543fe116a88808c1ad2d5112381c7292f2efcef`, échéance 2027-03-07 22:32:59 UTC. Cette conservation GitHub est temporaire ; elle ne remplace pas un stockage privé pérenne.

| Archive originale | Artefact | Rôle |
|---|---:|---|
| enterprise-oci | 16106975563 | Images OCI |
| enterprise-auth | 16106295948 | Support et signature |
| enterprise-proof | 16105599911 | Preuves métier |
| native-images | 16107456707 | Export signé GLPI/Mattermost |
| native-support | 16109487699 | Support signé des consoles |
| native-startup-proof | 16110676580 | Reçu du démarrage autonome |
| n8n-images | 16085249548 | Images n8n et Gateway |
| n8n-installed-proof | 16095365918 | Preuves n8n historiques |

Complément bootstrap, distinct des huit archives : [run 48012824244](https://github.com/alimtalbi-ata/aiops/actions/runs/48012824244), artefact 16146431620, 10 145 462 octets, SHA-256 `eb5962d0f2604aea54e3713839592a656bbfa343573c6bb72b2d2f8793be25db`. Le nouveau reçu n8n sur le candidat courant (16110339317) n'est pas compris dans le transport conservé.

## 3. Préparation locale, qualifiée

Prérequis de la procédure d'admission : Python 3.12 (hashlib.file_digest), stockage privé, droits de lecture des archives, et espace disponible suffisant pour conserver le transport et extraire au moins 3,57 Go supplémentaires. L'espace Docker nécessaire au démarrage complet n'a pas encore fait l'objet d'un dimensionnement client.

Depuis un checkout de la branche QA contenant le catalogue exact, avec un dossier de destination inexistant :

```sh
python3 -B -O v3-spike/kit/release-lab/stage-enterprise-lab-distribution.py \
  /chemin/prive/retained.zip \
  v3-spike/kit/release-lab/enterprise-lab-distribution-catalog-20261207.json \
  /chemin/prive/staged
```

Résultat attendu : huit ZIP intacts, catalogue et stage-receipt.json. Le récepteur valide les identités avant publication du dossier ; en cas d'échec, il supprime sa préparation temporaire. Cette phase n'extrait pas les payloads internes et ne lance pas Docker.

Preuve : [run 48008767250](https://github.com/alimtalbi-ata/aiops/actions/runs/48008767250), 16144856047. Refus du transport invalide et préparation de huit originaux validés.

## 4. Démarrage et arrêt : recette CI, pas encore installateur client

Le récepteur `console-cold-receiver.py` et les compagnons imposent un runner GitHub hébergé non root et un daemon dédié vide. Ne pas supprimer ces gardes pour les exécuter sur un poste client.

- `--enterprise --expected-tuple` : restauration du socle et qualification technique.
- `--common-startup` : extension de la recette au chargement GLPI/Mattermost/n8n et vérification simultanée, sans import de workflow ni rejeu métier.
- `--offline-registry` : remplacement du pull externe du registre par le chargement du paquet bootstrap signé. Les références du BOM pointent vers le registre local.
- Le mode `--business` est une qualification distincte et ne doit pas être combiné avec le démarrage commun.

Les recettes CI arrêtent les conteneurs en fin de qualification. Ne pas présenter ces scripts comme un installateur persistant. Une procédure autonome hors CI doit encore gérer le cycle de vie, les secrets persistants, le choix des ports, les volumes, la reprise et l'arrêt propre. Le provisionnement Docker initial est un prérequis distinct du chargement des images hors connexion.

## 5. Contrôles de santé et exploitation LAB

| Console/service | Contrôle établi | Limite |
|---|---|---|
| GAMMA | HTTP et navigateur métier | Desktop 1920 × 1080 privilégié |
| Core/Twin/Evidence/Policy/Worker | Santé du socle, reçus et métriques | Pas d'action production |
| Temporal | Historique d'exécutions et lecture UI | Captures historiques de campagnes distinctes |
| Prometheus | 5 cibles du socle et requêtes natives | Les données archivées ne sont pas du live |
| Grafana | Concordance API et dashboard historique | Dashboard séparé, deux familles |
| Alertmanager | Signal de santé et recette antérieure | Ne pas assimiler à une nouvelle remédiation |
| GLPI | Configuration DB et HTTP | Ticket métier qualifié séparément |
| Mattermost | /api/v4/system/ping et refus callback non lié | Liaison métier à qualifier dans la distribution commune |
| n8n | /rest/settings et santé Gateway | Pas de remédiation autonome dans la recette de démarrage |

Pour un défaut de démarrage, consulter d'abord `startup-failure.json` (stderr Compose expurgé, états individuels, codes de sortie, santé). Ne pas afficher les environnements Docker complets, ni relancer une campagne métier pour résoudre un problème de packaging. Corriger le seul composant responsable.

## 6. Démonstration : scénario et provenance

Les captures originales du socle OCI source `62f3cdb3` sont issues du [run 47923109976](https://github.com/alimtalbi-ata/aiops/actions/runs/47923109976).

| Épisode | Run métier | Sondes nominal / incident / après | Verdict |
|---|---|---|---|
| vCenter | RUN-F86D591D7ECBCE98 | 5/5, 0/5, 5/5 | RECOVERED |
| NAS | RUN-100D793C5F2D1DC2 | 5/5, 0/5, 0/5 | NOT_RECOVERED |

Présenter Detect → Ingest → Correlate → Diagnose → Decide → Remediate → Verify → Learn avec les reçus correspondants. Distinguer une action effectivement exécutée d'une proposition, d'un refus ou d'une abstention. Le non-rétablissement n'est pas un succès de remédiation.

- GAMMA, GLPI et Mattermost : archive 16105599911, même campagne installée.
- n8n : [run 47935785317](https://github.com/alimtalbi-ata/aiops/actions/runs/47935785317), archive 16110339317, intake de trois incidents, exécution distincte. Ne pas la présenter comme une remédiation Temporal du même Run.
- Grafana/Prometheus : [run 48010527969](https://github.com/alimtalbi-ata/aiops/actions/runs/48010527969), archive 16144119223, 60 échantillons historiques et 36 contrôles des requêtes. Deux vues natives distinctes ; les trois PNG Grafana sont identiques.
- Temporal : [run 47912591094](https://github.com/alimtalbi-ata/aiops/actions/runs/47912591094), archive 16100184615, six épisodes de la campagne source. Ne pas attribuer ces captures aux Run OCI plus récents.

## 7. Critères restant à franchir

| Porte | État au 8 décembre |
|---|---|
| Admission locale des huit archives | PASS |
| Export et démarrage à froid du registre | PASS — [48013322509](https://github.com/alimtalbi-ata/aiops/actions/runs/48013322509) |
| Démarrage simultané des 20 services | En qualification — [48012927450](https://github.com/alimtalbi-ata/aiops/actions/runs/48012927450) |
| Récepteur commun avec bootstrap hors connexion | Développé, recette complète restante |
| Installation durable hors CI | Non qualifiée |
| Sauvegarde/restauration atomique multi-stockage commune | Non qualifiée |
| Production | DENY |

La qualification d'un composant ne vaut pas qualification du démarrage commun. La réussite de la recette de démarrage ne vaut pas qualification d'une nouvelle campagne métier. La politique de sécurité LAB et les preuves existantes restent inchangées.
