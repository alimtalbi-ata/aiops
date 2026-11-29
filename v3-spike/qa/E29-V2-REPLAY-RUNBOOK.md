# E29_V2 — Rejeu mesuré des deux modèles sur le diagnostic DNS historique

Status: **outil livré, qualification LLM réelle NON EXÉCUTÉE ici**.
Ne PAS lire ce document comme une qualification L4 ou une restauration DNS.

## Provenance du diagnostic source

- GitHub Actions run : https://github.com/alimtalbi-ata/aiops/actions/runs/46301848198
- Artifact : https://github.com/alimtalbi-ata/aiops/actions/runs/46301848198/artifacts/15326293709
- Source SHA historique : `c28d5ce6d909144a832e528bc4ada01e9ef44825`.
- Source JSON : `dns-model-review.json` dans le ZIP E28 (nom de classe `V3_DNS_REAL_MODEL_REVIEW`).
- État historique E29_V1 : Analyste qwen2.5:0.5b-instruct ABSTAIN, Critique non appelé, 203 tokens déclarés, 2295.734ms ; 0 Worker, 0 restauration.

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

Rejouer au minimum un cas SERVFAIL positif et un cas insuffisant ou contradictoire,
sans modifier les réponses des modèles. Les cas insuffisants peuvent court-circuiter
l'appel LLM dans le diagnostic déterministe : **ne jamais comptabiliser un tel cas
comme un refus généré par un modèle**.

Consigner exact source SHA, diagnostic SHA, Evidence IDs/digests, rôle/modèle,
prompt E29_V2, statut, verdict, compteurs de tokens provider, latence, retries,
et la différence E29_V1 / V2. Une abstention reste normale si les preuves ne
permettent pas de sélectionner le candidat.

**Limitation décisive** : ce rejeu part du diagnostic historique déjà conservé,
pas d'un nouveau Run Core, ni d'une preuve de lecture canonique Postgres.
Il ne peut pas qualifier la chaîne autonome sans un nouveau Run métier,
admission Policy/HITL, Worker LAB réversible, Verify indépendant et Learn liés
aux mêmes Evidence. C et D restent propriétaires de ces gates.
