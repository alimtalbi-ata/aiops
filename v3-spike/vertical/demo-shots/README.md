# Captures de référence GAMMA

Depuis Démos, ouvrir **NovaShop · Incident S3**. Les flèches parcourent les écrans, Taille réelle affiche les pixels d’origine et Échap ferme la vue. La lecture ne lance aucune opération. Lors d’une démo guidée, **Capture de référence** ouvre uniquement l’exemple de l’étape en cours.

| Scénario | Écrans Full HD | Archive GitHub Actions |
|---|---|---|
| NovaShop S3 | Catalogue, Grafana NOC, Grafana santé S3 | [#1042](https://github.com/alimtalbi-ata/aiops/actions/runs/49044515561/artifacts/16647206897) |
| NovaShop S3, autre exécution | GAMMA, RUN-19956F5714E403A2, BASELINE / FAULT / REFRESH | [#1055](https://github.com/alimtalbi-ata/aiops/actions/runs/50020032098/artifacts/17098129507) |
| Paiement ralenti | Diagnostic, décision, vérification, Learn | [#1193](https://github.com/alimtalbi-ata/aiops/actions/runs/52039306350/artifacts/17947716317) |
| Pic de latence et ENTERPRISE_DATACENTER_V3/NAS_1 | Diagnostic uniquement, un PNG par scénario | Même archive #1193 |

Les écrans #1193 utilisent des réponses HTTP simulées. Les images archivées ne valident aucune action du dossier courant. La dernière vue NovaShop montre le nettoyage du banc et ne prouve aucune remédiation Worker. Les historiques #1117 et #1119 imposent de conserver les identités distinctes. Le brouillon ACME #806 ne fournit aucun PNG réutilisable.

Les PNG sont inchangés. Le serveur LAB contrôle chaque empreinte dans DEMO_SHOTS. Sans correspondance exacte, aucune substitution. Le profil historique conserve ses restrictions. Aucune modification du kit OCI.

Recette dans v3-spike/vertical avec le serveur http_demo sur 8765 et Playwright installé.

    node check_guided_generation.cjs
    GAMMA_SCREENSHOTS=1 node check_guided_demo.cjs

## vCenter et suivi S3

Les trois PNG GAMMA [E36, campagne 52752640208](https://github.com/alimtalbi-ata/aiops/actions/runs/52752640208/artifacts/18241377650) proviennent du dossier vcenter de l’archive. SHA-256 du ZIP `9333bb8736d1aa1770f7d9c99034717d6cc43bd7fec1980911090c3f648c9e90`. Le diagnostic et les deux dossiers sont des simulations historiques indépendantes. Les modèles visibles appartiennent aux données de test. Le lecteur ne contacte aucun fournisseur. Un dossier VCENTER_API_DOWN vérifié propose une comparaison uniquement si le résultat correspond exactement à 0/5 ou 5/5. Les valeurs intermédiaires ne possèdent aucune capture.

Dans la vue Grafana Santé S3, le complément GLPI/n8n provient des reçus glpi-readback.json, glpi-after-n8n.json et n8n-reference.json de #1042. Le ticket 2 est lié à NOVASHOP_S3_DOWN, RUN-AA9E10DF0C1BDAC1 et EVD-C22B5DAF901ED1D5. Les deux inventaires GLPI sont identiques et la référence n8n porte execution_submitted=false. Ces données restent indépendantes du Run GAMMA de #1055. Les PR #43, #1125 et #1127 ne livrent pas de captures natives GLPI ou n8n.

Les noms originaux vCenter donnent la taille de la fenêtre Chromium. Les captures des panneaux mesurent 1556 × 512 pour le diagnostic et 1556 × 728 pour chaque dossier. Le zoom respecte les dimensions du PNG.
