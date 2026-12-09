# E17 — Première recette nominative conteneurisée

## Preuve immuable

- Source : `0bbc6deaa90912f807a23fbcb73b8d30c7e1da1c`, run [48340337808](https://github.com/alimtalbi-ata/aiops/actions/runs/48340337808), job 148432699637 SUCCESS.
- Prévol [48340337645](https://github.com/alimtalbi-ata/aiops/actions/runs/48340337645) SUCCESS.
- [ZIP original 16304370501](https://github.com/alimtalbi-ata/aiops/actions/runs/48340337808/artifacts/16304370501), téléchargé et contrôlé : 12 970 octets, 10 membres, CRC OK, SHA-256 `717417b7b845450f481535d41cb02d1ed7acfeabbf84db4ecef91f564942b531`.
- Image propriétaire : `sha256:ee4e636118645a9b90f74ff2c9bc09cf9a1a0a05d0c6274116e838d725c6f0ba`.
- Base Worker : `sha256:4fe223dbbd7f62cd38a2701f0a208aaabe2a39cdad0b0f4c6561ca65747ca1e1`.
- BOM 9+1 et contexte liés par SHA-256 recalculés, même SHA source, Worker exact. Réseau interne, zéro port publié des services métier. Keycloak digest éprouvé `b12c63c23040beff917078db3d32acfefae21383dc96362cd4b47dd7a9e3ec43`.

## Épisode et preuve croisée

| Objet | Valeur |
|---|---|
| Run original / workflow ID | RUN-EA9FCB00156491C0 |
| Incident | INC-CI-INGEST-d1a9cb7028624bed88cc3f00c05fa78f |
| Tenant LAB | ACME |
| Run de comparaison | RUN-595BA6DF3D6305A3 |
| Contexte | b6a37a7f65f441c3f8115d521e03664bd305b23c27133fa2fab622489a72bdec |
| Reçu HITL | HITL-d156d71153674e34bcd8034582b5fe99 |
| SHA HITL | fbf41e32f02ccaeeb377f0b6a53a6892813088d9f66f180e57fffb19600c35c6 |
| Reçu action | ACT-e7d4da6ca6fa464baa3aafdcc4ea9c9b |
| SHA action recalculé | fce1ba133efc318e388442c27a148057323909728b645e333655744dedfd04aa |
| Historique Temporal | 11 événements, 1 activité terminée |
| Evidence | 4 originales, 6 comparaison, 10 identifiants distincts |
| Mesures médianes HTTP | 10,753 / 120,880 / 10,998 ms |
| Réduction | 109,882 ms / 90,90 % |
| Écart nominal après action | +2,28 % (tolérance ×1,5) |
| Verify | RECOVERED |

Refus anonyme et sans grant, refus explicite puis approbation SIMULATE_ONLY, soumission confirmée sans retry automatique. Relecture Worker, contexte et action identiques. Le SHA du reçu action a été recalculé sur le JSON canonique. Le ZIP ne contient pas les historiques natifs complets ni le reçu HITL brut ; leurs valeurs ne sont pas indépendamment recalculables depuis cette archive.

## Frontières et démonstration

Ce jalon est un PASS E17 installé **LAB**, pas un PASS global L4. La cible HTTP est synthétique, mesurée réellement. Operational DENY, production_authorized=false, executed_on_host=false, causality_established=false, core_business_stages_qualified=false, tenant_acl_qualified=false. Learn et navigateur non qualifiés ; aucun résultat Analyst/Critic réel dans ce ZIP. Ne pas présenter comme preuve de résolution Core ou de causalité.

Le conteneur et le registre ont été détruits ; aucune capture du Run original ne peut être recréée comme capture live. Conserver cette archive comme référence. Une seule nouvelle recette dédiée aux captures doit utiliser un nouveau Run explicitement lié au nouveau dossier de preuves ; pas de reconstruction artificielle du Run original.

- A : GAMMA / HITL nominatif / Verify dans le même parcours, captures 1920×1080 ; 1440×900 si nécessaire.
- B : raccorder diagnostic IA réel et Learn seulement si éligible, sans modifier la preuve acquise.
- C : conserver la distribution OCI exportable, l'identité des images et les preuves natives Temporal/PostgreSQL ; inclure GLPI, Grafana, n8n, Prometheus selon leur raccordement réel.
- D : contre-audit indépendant de l'original, puis recette de distribution et preuves natives.
- CENTRAL : ne pas relancer la campagne de base sans écart. Geler la référence 0bbc6dea ; le dossier est documentaire et ne transfère aucun PASS à un nouveau runtime.

Verdict : E17_INSTALLED_LAB_PASS ; L4 HOLD ; production DENY.
