# GAMMA HD · Paiement lent #845

**LAB synthétique · L4 HOLD · production DENY**. Captures Chromium originales sur le profil installé du [producteur 50549280079](https://github.com/alimtalbi-ata/aiops/actions/runs/50549280079), source `e4e006cff5cd36828135a31c550b767aaad444d3`. [Recette 50606241605](https://github.com/alimtalbi-ata/aiops/actions/runs/50606241605/job/156152082914) au SHA `e195a0d4ee22ee39ae9ba788b5066d01a44ddb7e`. [Originaux et reçus](https://github.com/alimtalbi-ata/aiops/actions/runs/50606241605/artifacts/17358182218).

## Présenter en lecture seule

Ouvrir GAMMA-paiement.html après extraction du ZIP de présentation. Utiliser les flèches, cliquer pour agrandir, Échap pour revenir. La présentation rejoue les images et ne contacte aucun service. Le parcours dans le LAB exige les deux Run conservés.

1. File → Charger le catalogue → choisir `RUN-E00A26B303A9E72E` → Ouvrir le dossier enregistré → Diagnostic → Digital Twin → déplier « Evidence identifiers and SHA-256 ». Incident `INC-CI-INGEST-a06ed808142bf057d6f1b4107010fdc0`. Quatre références, deux nœuds potentiellement touchés. Policy SIMULATE.

![Diagnostic et références](gamma-context-1920x1080.png)

2. « Use selected Run for Verify » → Outils techniques du LAB → Measured E17 recovery → choisir la comparaison persistée `RUN-5946D1D90A4B532C` → vérifier le rétablissement mesuré. Six références de comparaison. Mesures HTTP de 10,578 à 120,953 puis 10,702 ms. La baisse de 91,15 % entre incident et reprise ne suffit pas à établir la cause.

![Comparaison des Run](gamma-verify-1920x1080.png)

3. Temporal → workflow du Run initial → Event History. Vérifier les 11 événements et l’activité de remise à zéro du délai LAB. Intervention scriptée sur une cible jetable. Aucune automatisation IA qualifiée.

![Historique Temporal](temporal-history-1920x1080.png)

Les images ne valident ni Analyst/Critic réels, ni Learn persistant, ni la restauration. Ne pas compléter ce dossier avec les vues de simulation d’un autre Run. Pour reconstruire hors ligne à partir des originaux, exécuter `python3 -I build.py /chemin/17358182218.zip` dans ce répertoire puis `python3 test_viewer.py` avec Playwright et Chromium installés.
