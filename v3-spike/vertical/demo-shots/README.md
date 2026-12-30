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
