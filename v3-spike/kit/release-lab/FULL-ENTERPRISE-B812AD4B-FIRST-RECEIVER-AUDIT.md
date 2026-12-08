# Contre-audit du premier parcours installé b812ad4b

Source b812ad4b412b55571aadc262c4fdd3e6d490e252, récepteur 3cb1fd81ebfb0aaa72ce94e39b906d88d413586a, run [48171235947](https://github.com/alimtalbi-ata/aiops/actions/runs/48171235947). Verdict workflow FAIL (PNG dimensions). Ce document exploite les preuves partielles sans transférer un PASS global.

Original [16224160216](https://github.com/alimtalbi-ata/aiops/actions/runs/48171235947/artifacts/16224160216), 22297 octets, SHA256 a3b1723c7314ee3dc1bb8a97f7058c84c80dd98807fcc4f8f3632ee622ae1a13 recalculé, CRC OK, 17 entrées. Daemon indépendant c749d1a3-113a-40e2-8af9-84065ea2fcb1, distinct du producteur f2fc19b1-b50b-4211-8947-c720beb255cc.

## Contre-calcul effectué sur les JSON originaux

| Contrôle | Résultat |
|---|---|
| Restauration OCI | reçu PASS, 24 images, 24 manifests, signature/support/SBOM vérifiés, product_build=false |
| Identité des conteneurs techniques et métier | 13+6, les 19 engine_image_id concordent avec cold-images.json |
| Review SHA256 canonique | 6c4e8ee4c92f41bc8269d371bd1d11f470a59f2d0ba6ced699fde9db77a9b07a |
| Evidence SHA256 canonique | 2539e32c51f1dc9e9e5de97cf32583a4d0189fe616611531d25345841f3fc6e5 |
| Referral SHA256 canonique | a05565c9272e4fd3b337471728aae28f90dc3e00e9b5d874e2de64d5e01e539e |
| GAMMA dossier SHA256 canonique | fa5bd42a69df3e2d6ec8e981625219ce397245f72ea1f992f9ddaec338b34281 |
| Evidence SQL read-only | 4 références et empreintes concordantes |
| Compteurs SQL/Prometheus/Grafana | Runs total 1→2, running/blocked/resolved restent à 0, huit comparaisons |
| Captures | non publiées; contrôle PNG incorrect |
| Intégrité des stores avant/après Chromium | reçu absent |
| Qualification runtime globale | non acquise |

Les trois empreintes review/evidence/referral sont recalculées depuis les objets originaux en JSON trié, séparateurs compacts, et concordent avec le dossier. Le digest GAMMA est calculé sur l'objet du dossier lui-même. Les compteurs de supervision sont des agrégats, pas une mesure d'impact utilisateur par incident.

## Scénario démontrable borné

Run RUN-42176B51C7A4BF3E, incident INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1, ticket GLPI 1. Admission n8n unique; owner phase COMPLETE et PASS_INTEGRATED_REAL_MODEL_PAIR. Twin 52 nœuds, 90 liens. Racine de référence NODE-CI-ENT-ESXI-PAR. Exposition potentielle: application Payments, groupe Finance, 3 utilisateurs; aucune causalité ni indisponibilité utilisateur attestée. Mesures proxy loopback HTTP 5/5 nominal, 0/5 incident, 0/5 fraîcheur avant revue. Deux Qwen E33_V2: Analyst 1638.644 ms / 272 tokens SELECT_CANDIDATE; Critic 26200.810 ms / 327 tokens CHALLENGE_CANDIDATE; 0 retry, provider_identity_attested=false. DISPUTED, cause UNKNOWN, HUMAN_APPROVAL, AWAITING_HUMAN_REVIEW, DENY. Core CREATED, 0 gates, 0 nonpending stages, 0 execution receipts, 0 Worker. Ne pas présenter ce parcours comme une remédiation exécutée.

## Décision de suite

Correction du contrôle PNG sur récepteur uniquement 1cc1864b; recette propre unique [48173619051](https://github.com/alimtalbi-ata/aiops/actions/runs/48173619051), mêmes originaux signés. Les preuves du second récepteur doivent rester dans leur propre dossier, sans jointure artificielle au premier Run. Ne pas relancer une troisième campagne sans défaut précis. Les preuves historiques Worker/Verify ne sont pas transférables à ce Run DENY. Les flags cold_install_qualified=false, runtime_qualified=false et production_authorized=false du reçu OCI restent inchangés.

Cette note est un contre-audit de reçus déjà produits, pas une signature du produit ni une nouvelle recette.
