# E32 native — pack de démonstration consolidé V2

Audit local du 8 décembre 2026 : PASS, 7 ZIP originaux épinglés, 57 membres CRC valides, 13 PNG distincts et hashes conformes aux reçus (12 captures de dossier/console, 1 écran canal Mattermost sans résultat de commande), 9 Full HD dont le checkpoint canal. Pack local 3 858 222 octets SHA256 `79dab08b931b7cb291379006c164ea55eef1c869cab13085360ad7921f5c7237`, 24 membres CRC OK. Index SHA256 `866c40baa178d6a14212f3c53540b6c8c5803a0a16d421a4be82aaf07855ad19`. Les fichiers binaires du pack local ne sont pas publiés dans GitHub ; les originaux CI restent accessibles aux liens ci-dessous.

## Origines exactes

| Archive | Run | Artifact | SHA256 |
|---|---|---|---|
| Récepteur signé | 48049360131 | [16163033766](https://github.com/alimtalbi-ata/aiops/actions/runs/48049360131/artifacts/16163033766) | 593173605c0dde757a8d99d00c59cafc0702f521fb81dac795435ec47b9e4e49 |
| Projection | 48052311211 | [16161749933](https://github.com/alimtalbi-ata/aiops/actions/runs/48052311211/artifacts/16161749933) | c7f0664faa65f06431c97218c73e41ea295badf7946b9a99290f027f91570a7b |
| GAMMA Chromium local | — | script e7cd3dd4 | ec9454cd87185f127d207cc636a8d9b8545cb4f04b2a33294772b1cbb7d06dfd |
| Observabilité | 48054966493 | [16164864047](https://github.com/alimtalbi-ata/aiops/actions/runs/48054966493/artifacts/16164864047) | 69a3fc0085c22710736449598dcc220a218df168913203d80f6fafa5dd1d5b8b |
| GLPI | 48055957389 | [16165249618](https://github.com/alimtalbi-ata/aiops/actions/runs/48055957389/artifacts/16165249618) | 98e15b4a20db8cb1e91b1b6ad09ad7fcb78af4248ed9b4862ed4bda5b8014a7a |
| n8n | 48056332687 | [16166415081](https://github.com/alimtalbi-ata/aiops/actions/runs/48056332687/artifacts/16166415081) | c2678bf5c7b6263b7a1f5eb9cff802a7e574a71d317635fd096420e27ab0b28a |
| Mattermost | 48057666332 | [16166193411](https://github.com/alimtalbi-ata/aiops/actions/runs/48057666332/artifacts/16166193411) | ba38f88da29fc90b4261849a760e4d9c4e1dfd5145a6bb4a76bca230ada7f78d |

## Concordance contrôlée

Source métier d07a13e9d71990e5db9a064f3936f2c718828897, Run RUN-F2C64DBC2B2868E5, incident INC-CI-INGEST-30158d3a62416ee0b43a62254f6c005f, Temporal 01a2556c-ece9-7797-aa56-52f9e5f6fdac, Core RESOLVED v4, mesures 5/0/5. Trois Evidence EVD-46E6B6085872566D, EVD-915B58E138391650, EVD-CA2DEA23FC8B43FD. Texte GLPI/Mattermost identique SHA256 23a62bed1259e93fa6e3d831246f74ac4e46d123a06eefdfc65c93c64e40388c. Mattermost commande historique éphémère, commandes action et Run étranger refusés, 0 action métier.

Captures : GAMMA 6 (HTML hors ligne), Grafana 1, Prometheus 1, GLPI 1, n8n 2, Mattermost 1 résultat + 1 canal seulement. Tous les PNG des 7 ZIP indexés. Pas de capture Temporal du Run : reçu natif et digest de l'historique disponibles, historique complet natif non exporté ; aucune réexécution pour fabriquer la preuve. Core API readback qualifié, pas de capture DB du même runtime. Pas de Learn, pas de RCA prouvée, pas de timestamps de sondes originaux ni de KPI IA détaillés. Consoles historiques distinctes, pas de runtime commun vivant. CENTRAL d4c0baef inchangé ; HOLD L4 global, DENY production.

## Usage démonstration

GAMMA → Prometheus → Grafana → GLPI → n8n → Mattermost → reçus Temporal/Core. Étiqueter chaque capture historique. Présenter l'exécution n8n comme transformation locale, pas comme remédiation. A assembler la vidéo à partir des 12 captures de dossier/console ; C/CENTRAL traiter convergence sélective et prochaine recette vivante justifiée ; D contre-audit indépendant. Ne pas rejouer le cache récupéré.
