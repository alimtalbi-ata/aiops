# E29_V2 — Rejeu mesuré des deux modèles sur le diagnostic DNS historique

Status: **outil livré, qualification LLM réelle NON EXÉCUTÉE ici**.
Ne PAS lire ce document comme une qualification L4 ou une restauration DNS.

## Provenance du diagnostic source

- GitHub Actions run : https://github.com/alimtalbi-ata/aiops/actions/runs/46301848198
- Artifact : https://github.com/alimtalbi-ata/aiops/actions/runs/46301848198/artifacts/15326293709
- Source SHA historique : `c28d5ce6d909144a832e528bc4ada01e9ef44825`.
- Source JSON : `dns-model-review.json` dans le ZIP E28 (nom de classe `V3_DNS_REAL_MODEL_REVIEW`).
- État historique E29_V1 : Analyste qwen2.5:0.5b-instruct ABSTAIN, Critique non appelé, 203 tokens déclarés, 2295.734ms ; 0 Worker, 0 restauration.

**Verrou d'identité (lot QA du 29/11/2026)** : le CLI refuse désormais toute
substitution de `dns-model-review.json` et compare son SHA-256 JSON canonique
`867b7c7dfdb764ef3773aae11b9aba83b35e029b4c54955068907d0b7a9b153c`,
ainsi que le `diagnostic_sha256`
`71349548d6ae32421d9eba43a4eca83ff586ecb23b5ddda8fb87e7f4063c8a3e`,
le Run `RUN-1E846874E60CF006` et l'incident
`INC-CI-INGEST-c04f32df6fe8a70ab123284825104af8`.
Ce contrôle prouve la concordance avec le jeu d'archive étudié, **pas** une
signature cryptographique de provenance externe.

## Exécuter E29_V2 avec de vrais modèles en LAB borné

Sur une machine LAB où **deux serveurs de modèles OpenAI-compatibles sont déjà disponibles**
sur deux ports de boucle locale distincts, à partir de la branche qui contient E29_V2 :

```bash
set -euo pipefail
unzip -p /chemin/artefact-e28.zip dns-model-review.json > /tmp/e29-historical-dns.json
python v3-spike/qa/e29_dns_replay_benchmark.py \
  --artifact-json /tmp/e29-historical-dns.json \
  --analyst-endpoint http://127.0.0.1:19000/v1/chat/completions \
  --analyst-model qwen2.5:0.5b-instruct \
  --critic-endpoint http://127.0.0.1:19001/v1/chat/completions \
  --critic-model qwen2.5:7b-instruct \
  --timeout-seconds 120 > /tmp/e29-replay-result.json
```

**19000 et 19001 sont des ports d'exemple, pas des ports confirmés ouverts.**
Les modèles, tags, digests et leur provenance doivent être relevés dans le reçu de CI/LAB.

- Code de sortie `0` : candidat d'observation IA positif, Analyste + Critique validés. Ce n'est pas une résolution.
- Code de sortie `1` : pas de candidat positif (ABSTAIN, désaccord, provider défaillant ou reçu non conforme).
- Une entrée hors LAB, une action déjà exécutée, une cible de production, un timeout non borné ou un endpoint non autorisé sont refusés.
- Les métadonnées conservent `replay_only=true`, `action_authorized=false`, `worker_executions=0`, `operational_decision=DENY`.
- Toujours conserver le JSON généré, l'identité des deux modèles et les versions de prompt pour le cahier de tests D.

## Recette et KPI à fournir par B/D

Ce script rejoue **exclusivement le cas historique SERVFAIL positif**, même si
un vrai modèle peut répondre ABSTAIN ou CHALLENGE. Pour la matrice complète,
B/D doivent exécuter **séparément** les scénarios avec preuves insuffisantes ou
contradictoires en générant de nouveaux diagnostics qualifiés ; ne pas
modifier le JSON historique pour contourner son empreinte. Les cas insuffisants
peuvent court-circuiter l'appel LLM dans le diagnostic déterministe :
**ne jamais comptabiliser un tel cas comme un refus généré par un modèle**.

Recette reproductible du verrou source (test sans serveur de modèles) :

```bash
AIOPS_E28_ARTIFACT_ZIP=/chemin/artefact-e28.zip \\
  PYTHONPATH=v3-spike/qa python -m unittest -v test_e29_dns_source_pin
```

En CI, ce test s'exécute dans le job `historical-e28-artifact` après téléchargement
de l'archive GitHub Actions `15326293709`; une archive manquante doit produire
un **échec**, jamais un `SKIP`. Localement, sur ce véritable ZIP, sept tests
de verrou source ont réussi (49/49 tests combinés avec les autres suites
historiques QA). Ces tests ne qualifient ni IA réelle E29_V2 ni Worker DNS.

Consigner exact source SHA, diagnostic SHA, Evidence IDs/digests, rôle/modèle,
prompt E29_V2, statut, verdict, compteurs de tokens provider, latence, retries,
et la différence E29_V1 / V2. Une abstention reste normale si les preuves ne
permettent pas de sélectionner le candidat.

**Limitation décisive** : ce rejeu part du diagnostic historique déjà conservé,
pas d'un nouveau Run Core, ni d'une preuve de lecture canonique Postgres.
Il ne peut pas qualifier la chaîne autonome sans un nouveau Run métier,
admission Policy/HITL, Worker LAB réversible, Verify indépendant et Learn liés
aux mêmes Evidence. C et D restent propriétaires de ces gates.
