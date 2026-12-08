# E32 native — preuve de convergence sur installation signée

Qualification du 8 décembre 2026, LAB synthétique uniquement.

## Tuple exact
- Producteur [48046770945](https://github.com/alimtalbi-ata/aiops/actions/runs/48046770945), source d07a13e9d71990e5db9a064f3936f2c718828897.
- Récepteur [48049360131](https://github.com/alimtalbi-ata/aiops/actions/runs/48049360131), checkout a5a6a9eb95f2a758513012caea685d3fd11a7ea4, job 147418743205, SUCCESS.
- [Archive de preuve](https://github.com/alimtalbi-ata/aiops/actions/runs/48049360131/artifacts/16163033766), 13 705 octets, SHA-256 593173605c0dde757a8d99d00c59cafc0702f521fb81dac795435ec47b9e4e49 ; 13 membres, CRC OK. Contrôle hors ligne des octets téléchargés.
- BOM sha256:dd2a59d4109dcf17d52fe9955cc08c7a58b803c6545a8c6d3ef4e487c45293ca ; TAR sha256:d4d34b358065878c9678e8a9d7c50443b09d837a7fff1de8c8c7693335943b42.
- Cold receiver : signature PASS (clé LAB éphémère), 17 images, 137 blobs restaurés, 13 conteneurs stock, 5 cibles Prometheus, 8 comparaisons de métriques, sans build ni checkout source produit.

## Continuité du Run

| Champ | Valeur |
|---|---|
| Run | RUN-F2C64DBC2B2868E5 |
| Incident | INC-CI-INGEST-30158d3a62416ee0b43a62254f6c005f |
| Domaine | CACHE_CONNECTION_FAILURE |
| Ressource | NODE-CI-ENT-CACHE-PAY |
| Temporal natif | 01a2556c-ece9-7797-aa56-52f9e5f6fdac |
| Review | PAI-6e69aca40cdf9aaa580c4ab13e576334 |
| Admission | LAB-3d2db10073374883b6773b1e5e3d0c5c |
| Mesures baseline / incident / après | 5 / 0 / 5 |
| Verdict | RECOVERED |
| Core | RESOLVED, version 1 → 4 |
| Étape RECONCILE | PASS, événement séquence 3 |
| Evidence | EVD-46E6B6085872566D, EVD-915B58E138391650, EVD-CA2DEA23FC8B43FD |
| Batch SHA-256 | 30158d3a62416ee0b43a62254f6c005f0d70df1bb024daa6b111fbc885d4e1ec |

Contrôle croisé hors ligne PASS : identité source/Run/incident/verdict, UUID natif, digest historique Temporal, digest Verify, action entre joined et canonical, trois références Evidence, préfixe du batch, version et étape terminale, daemon du claim/cold et run producteur. SHA-256 du JSON canonique trié et compact du joined recalculé : 86ad11b7c1893f4af01745b847d90e1f4bad5573252bddd167e7fab68e5be5bf, identique dans les reçus canonical, Core et API. Aucun nouveau test métier ni action.

## Limites impératives

- Le reçu canonical exporté historique n'inclut pas le batch natif complet. Son digest recalculé 1f094d42b2fb9f5cf1b4cef5c1bd9657d867ce4b230318fece70bcfd2e520672 diffère du digest canonical natif enregistré par Core (52da27e145559e1a0db91c8b65e7ee08fbcf009deabb7b022997c673e25a9056). Ne pas les assimiler. Le reçu Owner natif complet n'est pas exporté ; ses octets ne peuvent pas être audités indépendamment avec ce ZIP. La recette vivante et le readback Core sont acquis, pas une chaîne de hachages intégralement reconstituable hors ligne.
- Le ZIP ne contient ni journal détaillé des invocations IA ni captures fonctionnelles de ce Run. Les gates du scénario requièrent les modèles réels et une revue supportée, mais pas de KPI/token/attestation de modèle indépendamment reconstructible avec ce ZIP. Pas de preuve de cause racine.
- Gamma et Temporal UI : HTTP stock seulement ; Grafana/Prometheus : métriques stock, pas une capture du Run E32. GLPI/n8n non inclus dans les 17 images de ce paquet. Ne pas leur attribuer ce Run sans preuve.
- signed_installation_qualified=false dans le joined/canonical : conserver leurs qualifications locales ; cold PASS séparé. Claim action_execution_attested=false, pas d'identité Worker attestée par ce claim.
- Learn=false, production=false, pas de qualification vulnérabilités, pas de preuve de persistance du Run E32 après redémarrage du runtime complet. Scénario vivant récupéré uniquement ; BLOCKED couvert par tests de composition, pas par ce récepteur signé.
- CENTRAL d4c0baefad5bb91e816786cbaa1a5f03fece263c inchangé ; ce candidat divergent n'est pas fusionné. D doit décider indépendamment sur le tuple exact, pas de GO L4 global.

## Décision de convergence

Ne plus rejouer le scénario cache récupéré pour obtenir une preuve déjà acquise. Réutiliser ce dossier comme référence E32 native. A : storyboard et captures historiques clairement étiquetés, capturer un Run vivant uniquement au sein d'une recette suivante justifiée. C/CENTRAL : convergence sélective des deltas et restitution des reçus natifs/observabilité, sans fusion globale du candidat divergent. D : contre-audit indépendant du tuple et des limites. B : pas de deuxième implémentation du sélecteur. Prochaine recette nécessaire à définir sur un écart fonctionnel réel, notamment Learn ou non-récupération signée, en prévoyant la capture avant nettoyage. HOLD L4 global, DENY production.
