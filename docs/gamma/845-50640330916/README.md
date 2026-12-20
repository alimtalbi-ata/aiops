# Démonstration GAMMA · Lenteur HTTP et six consoles · 20 décembre 2026

**LAB synthétique · lecture seule · production interdite · L4 HOLD**

[Paquet Enterprise 50549280079](https://github.com/alimtalbi-ata/aiops/actions/runs/50549280079) au SHA `e4e006cff5cd36828135a31c550b767aaad444d3`. [Recette installée 50640330916, job 156258854818](https://github.com/alimtalbi-ata/aiops/actions/runs/50640330916/job/156258854818) au SHA récepteur `94651868136448a1106e634d03ca03a2c5254b43`. [Reçus](https://github.com/alimtalbi-ata/aiops/actions/runs/50640330916/artifacts/17371613760) et [captures Chromium](https://github.com/alimtalbi-ata/aiops/actions/runs/50640330916/artifacts/17371618680) du même job.

## Présenter en une minute

Extraire le ZIP de présentation et ouvrir **GAMMA-six-consoles.html**. Flèches pour naviguer, clic pour agrandir, Échap pour revenir. La présentation hors ligne lit les quatre images originales. Les gestes ci-dessous décrivent la navigation dans le LAB si les deux Run sont encore disponibles.

1. **Dossier** — File → Charger le catalogue → sélectionner `RUN-636A6156A9694FCB` → Ouvrir le dossier enregistré → Diagnostic → Evidence identifiers and SHA-256. Le Digital Twin indique deux nœuds potentiellement touchés. Quatre références étayent le symptôme. L'évaluation à règles laisse la cause inconnue et affiche Policy DENY. Aucun avis de modèle lié au dossier n'est visible.

![Contexte et évaluation à règles](gamma-context-1920x1080.png)

2. **Reprise** — Use selected Run for Verify → Outils techniques du LAB → Measured E17 recovery → Read persisted comparison candidates → choisir `RUN-B635AD8C9FB0D5F6` → Vérifier le rétablissement mesuré. Les valeurs lues sur les deux captures sont 10,582 ms à la référence, 121,036 ms pendant la lenteur et 10,594 ms après l'intervention LAB. Le serveur indique RECOVERED, à 0,012 ms de la référence. La mesure ne démontre pas à elle seule une causalité.

![Comparaison mesurée au format HD](gamma-verify-1920x1080.png)

[Voir la capture de comparaison 1440 × 900](gamma-verify-1440x900.png)

3. **Historique** — Dans Temporal, ouvrir le workflow du Run initial puis Event History. Contrôler l'exécution `01a293fb-b7a2-74c4-b89d-5e3e81b3ee16` et les 11 événements. L'action de la cible synthétique est RESET_LAB_HTTP_DELAY.

![Historique Temporal du même épisode](temporal-history-1920x1080.png)

## Ce que prouvent les reçus

Les captures concernent GAMMA et Temporal. Les reçus du profil signé associent aussi Prometheus, Grafana, GLPI (ticket 1) et n8n (une lecture) au même Run. Zéro tentative d'écriture navigateur sur la même origine. Le navigateur d'un opérateur nommé, la chronologie applicative complète, les deux avis IA, la persistance Learn et la restauration restent à démontrer ensemble. Le Run du paiement précédent, les fixtures et la refonte source #1138 sont exclus de cette présentation.

Pour reconstruire la présentation depuis ce dossier, utiliser `python3 -I build.py /chemin/17371613760.zip /chemin/17371618680.zip`, puis `python3 test_viewer.py` avec Playwright et Chromium installés. Les deux ZIP sont épinglés par SHA-256 dans le script.
