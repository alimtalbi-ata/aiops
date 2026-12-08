# AIOPS V3 Full Enterprise — exploitation du candidat b812ad4b

Note complémentaire au README historique du kit neuf images. Elle décrit le contenu réellement livré dans le ZIP signé Full Enterprise, sans modifier ce ZIP ni transmettre un verdict runtime. LAB synthétique Linux/amd64 uniquement.

## Identité et contrôle indépendant

- Producteur [48168782921](https://github.com/alimtalbi-ata/aiops/actions/runs/48168782921), source `b812ad4b412b55571aadc262c4fdd3e6d490e252`, SUCCESS.
- [ZIP métadonnées 16222211966](https://github.com/alimtalbi-ata/aiops/actions/runs/48168782921/artifacts/16222211966), 8 879 383 octets, SHA-256 `be58eb7c85daf69f2c48593efd60ef102e2540c31211a339b39f277f460bb890`.
- [ZIP OCI 16221119452](https://github.com/alimtalbi-ata/aiops/actions/runs/48168782921/artifacts/16221119452), 3 513 692 296 octets, digest GitHub `d7708476201e666d20c3537b9613797c63a6aae50926b8a52c4ee4cf7b5c6dbb`. Vérification des octets OCI et du TAR au récepteur, pas de transfert de verdict.
- BOM SHA-256 `c0bf8404d11c6513892cfee833e40be5fe0698a4fa1e02375525453dcd42503d`; TAR signé SHA-256 `e00a66062a8f5c9edb1bc65e2a93da910cb141a15bba761e542b88cf71e3217b`.
- Clé Ed25519 éphémère LAB, empreinte DER `6e0484496aab7b7366665bd78d9108e54ae7a6de49ffd292544b26a651457cd3`.
- [Pins exacts du récepteur](https://github.com/alimtalbi-ata/aiops/commit/3cb1fd81ebfb0aaa72ce94e39b906d88d413586a). [Recette installée unique 48171235947](https://github.com/alimtalbi-ata/aiops/actions/runs/48171235947), transfert en cours lors de la rédaction. Ne pas déclencher une seconde recette.

## Topologie réellement incluse : 24 images, 19 services démarrés prévus

| Ensemble | Rôles BOM | Démarrage prévu dans la recette |
|---|---|---|
| Socle technique | postgres, core, twin, evidence, policy, temporal-postgres, temporal, worker, gamma | 9 |
| Consoles | alertmanager, grafana, prometheus, temporal-ui | 4 |
| Intégrations | n8n, n8n-intake, glpi, glpi-db, mattermost, mattermost-db, mattermost-callback | 6; callback non lié exclu |
| Appliances QA | e17-target, capacity-client, enterprise-owner, enterprise-browser | à la demande; pas 4 services permanents |

Total BOM = 9+4+7+4 = 24. Démarrage prévu = 13 techniques + 6 métiers. Les appliances de diagnostic et navigateur sont transitoires. Ollama/Qwen sont une dépendance LAB externe au BOM; leur préchauffage est orchestré par le récepteur, pas une preuve d'installation hors ligne autonome.

## Accès aux applications

Les ports ci-dessous sont extraits des fichiers Compose du ZIP signé, pas d'une configuration de développement.

| Application | Accès |
|---|---|
| GAMMA | 127.0.0.1:18080 |
| Grafana | Port hôte loopback attribué par Compose vers 3000 |
| Prometheus | Port hôte loopback attribué par Compose vers 9090 |
| Alertmanager | Port hôte loopback attribué par Compose vers 9093 |
| Temporal UI | Port hôte loopback attribué par Compose vers 8080 |
| GLPI | 127.0.0.1:`GLPI_LAB_PORT` vers 80, projet séparé |
| Mattermost | 127.0.0.1:`MM_LAB_PORT` vers 8065, projet séparé |
| n8n | Aucun port hôte publié; accès interne 5678, réseau n8n_integration |
| Core/Twin/Evidence/Policy/Worker/PostgreSQL/Temporal | Réseau backend interne, aucun port hôte |

Une fois démarrés, les ports dynamiques se lisent avec `docker compose --project-name v3-full-technical-ci -f compose.yml -f compose.consoles.yml port <service> <port-interne>`. Pour n8n ne pas ajouter de port public : le CLI et le navigateur de recette peuvent utiliser le namespace dédié. Le workflow CLI isolé n'est pas présenté comme une exécution visible dans l'historique de l'interface serveur.

## Stockage et profils

- Socle : postgres-data, temporal-data, gamma-audit.
- Consoles : v3-alertmanager-data, v3-grafana-data, v3-prometheus-data.
- n8n : v3-n8n-data. Mattermost : v3-mattermost-db.
- GLPI : aucun volume nommé déclaré dans son Compose signé; ne pas en déduire une garantie de sauvegarde ou de persistance après recréation.
- Dossier GAMMA n8n : overlay signé compose.gamma-n8n-history-lab.yml, volumes externes originaux journal RO (/state/n8n-journal), guard RW (/state/n8n-guard, verrouillage SQLite). Owner arrêté avant lecture. Aucune reprovision du témoin/autorité.
- Les seeds SQL signés base, expanded, datacenter sont chargés dans l'ordre avant admission du scénario vCenter. Ils sont synthétiques.
- Ne pas utiliser simultanément les profils historiques GAMMA; le profil n8n a un Run canonique fixé.

## Ordre de la recette et critères d'acceptation

1. Vérifier métadonnées, digest ZIP, signature Ed25519, manifeste, BOM/SBOM, TAR. Restaurer les 24 images exactes sur daemon indépendant à froid, sans build ni substitution.
2. Démarrer les 13 services techniques et 6 métiers; contrôler les réseaux, les images et les compteurs SQL/Prometheus/Grafana. Callback Mattermost non lié exclu.
3. Exécuter un seul CLI n8n pour VCENTER_API_DOWN; lire le Run créé et le ticket REST GLPI associé.
4. Appeler la paire réelle Analyst/Critic; persister quatre Evidence, corréler au même Run, enregistrer décision/referral HITL. Comparer les références et empreintes à SQL. Ne pas assimiler le proxy LAB à une panne physique vCenter réelle.
5. Arrêter l'owner, ouvrir les originaux dans GAMMA historique, vérifier l'égalité du dossier et les quatre empreintes de fichiers avant/après lecture Chromium. Captures GAMMA 1920x1080 et 1440x900, Grafana et GLPI 1920x1080 si les sélecteurs natifs sont qualifiés. Les compteurs Grafana sont agrégés, non une causalité par incident.
6. Lire le verdict et les archives du récepteur. Distinguer capture KO et preuve métier; aucun faux écran. Pour ce parcours DENY, zéro Worker/Temporal exécuté, zéro action autorisée, aucune restauration prétendue. La qualification d'une remédiation automatique ou HITL approuvée nécessite un autre parcours réellement autorisé.

## Frontières explicites

Producteur signé PASS, runtime/cold install/L4 en attente du récepteur au moment de la rédaction. Pas de scan de vulnérabilités exécuté, pas d'attestation de domaines de restauration indépendants, pas d'autorisation production. Ne pas présenter cette note comme une nouvelle signature ou comme un résultat de recette. Le README de base reste inchangé pour préserver les octets signés.
