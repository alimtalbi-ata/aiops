# E32 : capturer le vrai dossier GAMMA sans réexécuter la revue

## État vérifié

- [La vue GAMMA de la branche QA `39d89f3f`](https://github.com/alimtalbi-ata/aiops/actions/runs/47709194799) passe le contrat HTML **avec reçus synthétiques**. Le [workflow navigateur voisin](https://github.com/alimtalbi-ata/aiops/actions/runs/47709194795) publie une capture de fixture ; l’étape de capture native de l’épisode est ignorée. Ne pas monter ces images comme écran de `RUN-3E4323A10A01BDB5`.
- [Le reçu OCI E32](https://github.com/alimtalbi-ata/aiops/actions/runs/47698016874/artifacts/16008610504) atteste la lecture Policy du cache Paiements : Run, incident, revue, actif, cible, empreinte du plan, décision DENY et deux appels modèles. Il ne contient ni la réponse de la vue GAMMA, ni les trois couples Evidence ID/empreinte, ni les métriques par modèle. L’empreinte du plan n’est pas l’empreinte du reçu de revue.
- Le [harnais signé](https://github.com/alimtalbi-ata/aiops/blob/aa147f1d16959b7afd2f992e6070f01e4ae0b707/v3-spike/kit/multiconsole/run_e32_signed_cache_readback_ci.sh) ne démarre pas GAMMA dans le projet témoin : Core, Twin, Evidence, Policy et PostgreSQL seuls, avec le propriétaire dans son volume privé. Les conteneurs et ce volume sont supprimés au nettoyage. Le ZIP ne permet donc pas de relire ce Run dans le portail.
- La [route de lecture existante](https://github.com/alimtalbi-ata/aiops/blob/39d89f3f289a62b6a6d35e2bd1aa14f3fe09264a/v3-spike/vertical/http_demo.py#L134) demande un Run et relit son contexte canonique. Le [lecteur natif](https://github.com/alimtalbi-ata/aiops/blob/8641caade2ed06182c8043b8dc81659a5c88421f/v3-spike/vertical/ai_invocation_ledger.py#L282) lit `ai_preaction_reviews` en lecture seule et refuse une revue ou un contexte absent. La vue ne valide ni une réponse Policy ni une fixture enrichie de valeurs historiques.

## Raccord à prendre lors de la prochaine recette justifiée

1. **B/C :** prévoir le point de lecture natif avant le nettoyage, avec le même Run et la même revue, et le registre E32 disponible pour GAMMA selon un profil LAB isolé en lecture seule. Pas de partage en écriture, pas d’injection a posteriori d’un faux registre, pas d’élargissement du réseau ou de mise à disposition du volume brut.
2. **A :** réutiliser Playwright et l’action de lecture native. Attester même Run, incident, revue, actif et trois références Evidence ; montrer valeurs Analyst/Critic effectivement persistées, « indisponible » si non enregistrées. Comparer les hashes des PNG et noter le SHA du portail, le SHA produit, le Run CI et la résolution.
3. **D :** refuser la substitution de Run, les jetons ou prompts dans les artefacts et toute nouvelle action ou inférence déclenchée par la lecture. Le panneau pré-action reste historique, distinct de Policy, Verify et Learn.

**Pas de nouvelle CI pour fabriquer la capture du Run déjà nettoyé.** Ce raccord ne bloque ni la démo historique vCenter/NAS ni l’implémentation du changement standard E32. L’image GAMMA et son contrat QA ne sont pas encore qualifiés ensemble sur le paquet signé.
