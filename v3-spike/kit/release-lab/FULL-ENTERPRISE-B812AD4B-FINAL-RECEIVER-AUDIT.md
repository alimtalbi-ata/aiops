# Qualification installée b812ad4b — deuxième récepteur, verdict exact

- Producteur 48168782921, source b812ad4b412b55571aadc262c4fdd3e6d490e252.
- Récepteur [48173619051](https://github.com/alimtalbi-ata/aiops/actions/runs/48173619051), commit b0aab4ae499a711739cf8533a0eca04255098882, job 147857714713 SUCCESS.
- [Original 16223234692](https://github.com/alimtalbi-ata/aiops/actions/runs/48173619051/artifacts/16223234692), 524098 octets, SHA256 abead9fe16d720a81671875cc1fa87bfb1fc9d9c886044cff73430fa5ba58450 recalculé conforme, CRC OK, 25 membres.
- Daemon récepteur acb7f369-41c8-4062-8ac1-b3c28ca0e20b distinct du producteur. 24 images/236 blobs restaurés, 19/19 identités conteneurs vérifiées contre cold-images.json. combined-startup PASS, 13 techniques + 6 métiers. Les flags cold_install_qualified=false, runtime_qualified=false, production_authorized=false restent ceux des reçus.

## Même incident et dossier retenu

RUN-A9107662E7953268, INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1, ticket GLPI 1. Correspondance exacte Run entre intake, GLPI, owner, GAMMA et captures; SHA du reçu intake recalculé et égal au ticket; SHA ticket natif égal au reçu capture. Les trois digests JSON canoniques review, Evidence, referral sont recalculés et égaux à GAMMA. Dossier owner == GAMMA, digest 145e40b9d3633d92fd971fa7683a2713d0e7e139a35568229408ceb8e9266245 égal au reçu navigateur. SQL read-only : 4 Evidence, zéro gates, zéro execution receipts, zéro nonpending stages. 2 appels validés, Analyst Qwen 0.5B 2.390388 s / 272 tokens SELECT_CANDIDATE, Critic Qwen 7B 36.482608 s / 327 tokens CHALLENGE_CANDIDATE; total 38.872996 s, zéro retry. DISPUTED, UNKNOWN, HUMAN_APPROVAL, AWAITING_HUMAN_REVIEW, DENY. Aucun Worker soumis. Provider identity non attestée. Mesures proxy LAB, non panne physique vCenter.

Reçu des quatre fichiers persistants avant/après lecture GAMMA PASS, owner arrêté, appliance de fingerprint lecture seule : world.sqlite3, dossier.ready.json, authority.db, witness.db. Ceci vérifie les empreintes rapportées par la recette, pas une restauration de domaines indépendants. Les bases originales ne sont pas incluses dans le ZIP.

## Captures vérifiées

| Original PNG | Dimensions | SHA256 |
|---|---|---|
| gamma-1920x1080.png | 1920x1080 | 214275262b15ab9123e54094fb906d7a5535cba1dcc8230e46b854001e0797f8 |
| gamma-1440x900.png | 1440x900 | voir reçu n8n-retained-browser.json |
| glpi-retained-ticket-1920x1080.png | 1920x1080 | 2f05bbf38f928f94510e1a0cecf6531fa41cc077ba6e4d75cfb91f81a780b64d |

3/3 signature PNG, dimensions IHDR et SHA256 recalculés conformes. Inspection visuelle GAMMA 1920 et GLPI 1920 : Run visible et cohérent, dossier DENY et ticket natif New, pas de fausse action. GAMMA refuse Run étranger et POST selon reçu navigateur.

## Écart restant : Grafana capture

grafana-retained-capture-failure.json : RuntimeError, FAIL, même Run. Le dashboard signé et la supervision sont fonctionnels selon reçus dashboard/technical-startup/n8n-installed-observability : 8 comparaisons avant/après, Runs 1→2, autres compteurs 0. La cause précise du défaut de capture n'est pas enregistrée; ne pas prétendre qu'un sélecteur ou un login particulier a échoué. Le workflow est SUCCESS car la capture est volontairement distincte du verdict métier. Capture Grafana non qualifiée; n8n UI et Temporal UI métier non capturées. Aucun replay supplémentaire décidé. Prochaine priorité : exploiter les captures réelles, corriger la visibilité du diagnostic Grafana de manière bornée, adapter le parcours de remédiation sur le contrat 24 images sans transfert des qualifications historiques.

Verdict : parcours installé n8n–GLPI–Twin–IA–Evidence–Policy/HITL–GAMMA historique PASS pour ce scénario de désaccord; captures GAMMA et GLPI PASS; démonstration multiportail complète et remédiation/L4 non acquises. Production DENY.
