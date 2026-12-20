# B · Paiement mesuré sur Enterprise · 20 décembre 2026

[Run 50606241605 et job 156152082914](https://github.com/alimtalbi-ata/aiops/actions/runs/50606241605/job/156152082914) · [archive originale](https://github.com/alimtalbi-ata/aiops/actions/runs/50606241605/artifacts/17358182218) · produit `e4e006cff5cd36828135a31c550b767aaad444d3` · récepteur `e195a0d4ee22ee39ae9ba788b5066d01a44ddb7e`.

## Jeu commun A/C/D

Dans l'archive, lire payment-845.json et les projections PostgreSQL et Temporal du même job. Le jeu est celui d'une cible HTTP synthétique jetable. Les mesures du LAB sont réelles. Ne pas importer le dossier de simulation ni les mesures d'un autre Run.

| Étape | Identité ou résultat |
|---|---|
| Détection et corrélation | Référence, injection de délai, mesure dégradée et journal HTTP vers INC-CI-INGEST-a06ed808142bf057d6f1b4107010fdc0 |
| Dossier d'origine | RUN-E00A26B303A9E72E · 4 preuves · RESOLVED |
| Décision | Refus anonyme et sans droit. Policy SIMULATE. Droit synthétique limité à RESET_LAB_HTTP_DELAY |
| Worker | Temporal 01a292c4-336f-7a4b-be94-680afe9ba8c0 · 11 événements · 1 activité terminée |
| Comparaison | RUN-5946D1D90A4B532C · 6 preuves · dossier distinct |
| Vérification | 10,578 → 120,953 → 10,702 ms. Réduction de 110,251 ms, soit 91,15 % de la valeur dégradée |
| Limites | Médianes publiées, échantillons bruts non recalculés. Relecture Analyst/Critic à règles hors ligne. Sans preuve UNKNOWN et DENY. Cause non établie, aucune inférence réelle ni Learn qualifié sur ce Run |

Pour régénérer le jeu vérifié, lancer `python3 v3-spike/qa/verify_payment_845.py 17358182218.zip`. Les contrôles négatifs de `check_payment_845_negative.py` utilisent le même argument. Ils modifient seulement des copies en mémoire. Les tests de cohérence des locataires et droits ne qualifient pas une ACL en exploitation.

## vCenter séparé

Sur le [paquet](https://github.com/alimtalbi-ata/aiops/actions/runs/50578186834), le désaccord E33_V2 reste bloquant. Les [essais de paire](https://github.com/alimtalbi-ata/aiops/actions/runs/50624843130) et [du propriétaire](https://github.com/alimtalbi-ata/aiops/actions/runs/50625209751) ont les mêmes empreintes de requêtes pour le cas persistant. Seule la requête Analyst correspond également à la reproduction locale E33_V2 de B. Le Critic expérimental E33_V7 classe la panne persistante et la restauration entre rôles distinctement. Dans ce dernier cas la mesure O003 a changé. Aucun transfert de consensus, aucune admission ni exécution Worker déduite de ces essais.

**L4 HOLD · production DENY.** A présente le contexte et la comparaison de la même archive. D vérifie indépendamment les deux Run. B et C doivent rattacher les avis réels, la décision d’escalade et la relecture Learn à une prochaine recette qualifiée.
