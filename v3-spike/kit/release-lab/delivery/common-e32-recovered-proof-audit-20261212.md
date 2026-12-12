# E32 rétabli — preuve indépendante du candidat commun d482ff84
## Identité
Producteur 48977570435, source d482ff8405a3acca208f6e854a6483528a4c061a.
Récepteur 0d713cc9dfb4f8bc164d502b524db54e223a0c68, CI 48998267466 SUCCESS, job 150708560228.
Archive originale 16627571111 : 280429 octets, 19 fichiers, CRC OK, SHA256 dc2503c8afc81da442b27569612e7b43bb3c86db343510fd89d801659fefa67e rehash local exact.
Daemon récepteur a6ddfbc8-e532-4c04-b59e-863501cceb85, distinct du producteur.
## Jointure indépendante
- Run RUN-10FC10153DBCABAA ; incident INC-CI-INGEST-1c793e7a150792d48df054deb7f4220e ; Temporal 01a26b26-6389-7265-a7dc-8cc2f4555593.
- Fixture CACHE_CONNECTION_FAILURE, ressource NODE-CI-ENT-CACHE-PAY ; mesure 5/0/5, RECOVERED. Core API et PG read-only RESOLVED v4, RECONCILE PASS, événement 3. Trois Evidence originelles référencées.
- Digest canonique JSON du reçu joint recalculé : 722e9adbd9267202e232c4be36465cd5e7348307734132e1d8d4c89f48972fd8, concorde avec Core, PG et reçu canonical.
- Le reçu canonical exporté est celui du premier lecteur historique; le job natif lie en plus canonical_batch_sha256. L'ajout exact de ce champ issu de Core (1c793e7a150792d48df054deb7f4220e26825df5fe8f71028e032d4a7d497c59) reconstitue le digest de réconciliation de1080d869797c89df77fdfd6b6773b8f74f7e390354775867d8db9ed779bea6. Codec vérifié dans dependency_cache_canonical_readback.py. Reconstruction du digest seulement, pas une relecture des payloads bruts.
- Historique Temporal 11 événements, une activité v3_dependency_autonomous_restore, tentative 1, maximum 1, workflow Completed. Digest déclaré d66ee95595bbe14e7d7b61b49ed4bb1cb1ed2ff720074f51eb086e38fbc24289 concordant avec joint et UI. Action SHA65942d3bb225cc1c27145ed54f0b0304160d754f43c36ff02546aacb6737d002 concordant avec le reçu historique. Durée calculée workflow 2.063518495 s, activité 2.028874053 s.
## Capture native contrôlée
temporal-history.png, PNG 1920x1080, SHA256 4d645d6936ba6186ed00d5da55847362b525850fe44cf9df8210944676d5bdd4 recalculée et conforme au reçu UI. Inspection visuelle: Run exact, statut COMPLETED, 11 événements, activité attempt1. 0 requête non-read transmise, 0 tentative write same-origin, 1 background bloquée. Source originale : https://github.com/alimtalbi-ata/aiops/actions/runs/48998267466/artifacts/16627571111 .
## Limites
PASS fonctionnel positif LAB et capture Temporal uniquement. signed_installation_qualified=false, canonical_evidence_qualified=false, worker_identity_attested=false, raw_payload_exported=false, learn_eligible=false, production_authorized=false. Pas de reçu individuel Analyst/Critic, pas de fenêtre temporelle Verify exportée, pas de capture GAMMA/GLPI/Grafana sur ce Run. Ne pas inventer latences IA ou courbe continue. Négatif 48985424235 demeure FAIL pré-readiness, cause non démontrée. Aucun transfert de PASS à Storage ni L4. Aucun rebuild ou replay. Le chantier C garde la propriété du transport Storage interne; donneur e7ce5818, contrat 48998628645 SUCCESS.
