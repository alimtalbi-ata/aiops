# vCenter · Critic isolé du 20 décembre 2026

Le [reçu C](https://github.com/alimtalbi-ata/aiops/actions/runs/50578186834/artifacts/17346567410) sur la source signée e4e006c donne deux appels validés pour vCenter. Le Critic conteste le candidat. NAS passe. Le ZIP ne conserve pas les requêtes. Le [contrôle B](https://github.com/alimtalbi-ata/aiops/actions/runs/50601392388) fournit la sérialisation locale E33_V2 utilisée ici. On ne peut pas attribuer rétroactivement ces octets au run C.

## Protocole

Une sonde HTTP locale mesure trois séries de cinq requêtes. Le scénario de panne persistante donne 5, 0, 0 succès. Pour le contre-exemple, la cible est restaurée avant la dernière série, soit 5, 0, 5 succès. Cette mesure restaurée sert exclusivement au contrôle négatif hors admission. Chaque entrée distincte part une seule fois vers Qwen 2.5 7B instruct sur Ollama. La sélection Analyst est fixée par le banc de test. La sortie doit respecter le schéma et les trois citations. Aucun Worker, aucune autorisation, aucune qualification OCI.

## Variante descriptive écartée

[5953bd0](https://github.com/alimtalbi-ata/aiops/commit/5953bd0e2165c4932fe8767b125a513b9506cabe) · [CI 50619307127](https://github.com/alimtalbi-ata/aiops/actions/runs/50619307127) · [reçu 17362648905](https://github.com/alimtalbi-ata/aiops/actions/runs/50619307127/artifacts/17362648905).

La référence locale reproduit CHALLENGE_CANDIDATE. Avec une description explicite et les comptes attendus dans le candidat, le modèle répond AGREE_CANDIDATE dans les deux cas. Ce faux positif après restauration invalide la variante. Le contrôle négatif a bien fait échouer la CI. Aucun changement de la règle de consensus.

## Comparaison numérique seule écartée

[8006081](https://github.com/alimtalbi-ata/aiops/commit/8006081688a0080becbb777e03f01b33ccbd5d1a) · [CI 50619549018](https://github.com/alimtalbi-ata/aiops/actions/runs/50619549018) · [reçu 17363536697](https://github.com/alimtalbi-ata/aiops/actions/runs/50619549018/artifacts/17363536697).

E33_V4 compare les trois comptes dans une consigne réservée au Critic LAB. Les contextes diffèrent uniquement par fresh. Le Critic valide encore les deux hypothèses. La règle numérique seule ne suffit pas pour ce modèle sur ces deux entrées.
