# B · Admission vCenter · 20 décembre 2026

[Job original 156065206586](https://github.com/alimtalbi-ata/aiops/actions/runs/50578186834/job/156065206586) · [archive 17346567410](https://github.com/alimtalbi-ata/aiops/actions/runs/50578186834/artifacts/17346567410) · source `e4e006cff5cd36828135a31c550b767aaad444d3`, récepteur `3d06ba2e2276a5c30fa73ee3cc1aeb6f1215396d`.

Le Critic a rendu CHALLENGE_CANDIDATE. Le [validateur](../vertical/dual_model_advisory.py) exige la même sélection et l’ensemble exact des citations, sans doublons. Les deux appels VALIDATED excluent un rejet de forme ou de citations par ce validateur. Ils ne permettent pas d’établir pourquoi le Critic conteste le candidat. DISPUTED bloque la préparation de l’action. Aucune modification du seuil, du prompt ou des modèles.

## Reproduction bornée

Depuis la racine, exécuter `python3 v3-spike/qa/test_845_proxy_wire.py -v`, puis `python3 v3-spike/qa/test_845_proxy_wire.py --compare chemin/vers/17346567410.zip`. Le second contrôle vérifie le SHA-256 du ZIP. Le script utilise la cible HTTP jetable du dépôt et un partage temporaire pour le témoin NAS. Les requêtes sont interceptées après sérialisation, sans trafic vers les modèles. Les réponses IA sont simulées.

Les trois phases comptent chacune cinq sondes. O001 désigne la référence, O002 la panne et O003 la nouvelle mesure avant avis. Le contrôle lie chaque alias à l’empreinte des échantillons et inspecte le JSON des deux rôles. À requêtes identiques, les réponses simulées de contestation, accord et abstention doivent produire respectivement DISPUTED, OBSERVATION_SUPPORTED et UNKNOWN. La revue seule ne donne aucune autorisation. L’absence de citations, une liste incomplète, un doublon ou un alias étranger doivent échouer avec CITATION_SET_MISMATCH.

La comparaison publie uniquement les empreintes **locales** des requêtes. Le résumé du job ne contient ni les octets ni leurs empreintes. C peut comparer ces valeurs lors de la prochaine recette justifiée si le producteur expose un jour une trace bornée par rôle. Ne pas rejouer le paquet pour chercher un accord.

## Paiement lent #845

Conserver le [jeu unique](latency_845.json) et [la recette D](https://github.com/alimtalbi-ata/aiops/actions/runs/50577120353/artifacts/17346012312). Les alias O001–O003 appartiennent au proxy. Ils ne remplacent aucune des quatre preuves du paiement. Le même incident possède des Run et empreintes distincts à chaque réception. C doit établir un lien vérifiable entre le Run applicatif et la cible E17 avant attribution de la mesure. L4 HOLD · production DENY.
