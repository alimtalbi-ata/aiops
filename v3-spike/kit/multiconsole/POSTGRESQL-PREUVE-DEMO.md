# PostgreSQL : preuve à montrer dans la démo

## Vérifié

Le [test moteur PostgreSQL 16](https://github.com/alimtalbi-ata/aiops/actions/runs/47463905278) au commit `8be60d7a98ad9189dcdc0c53d06e26696cb42061` charge les migrations du dépôt sur une base isolée sans port publié. La [trace JSON](https://github.com/alimtalbi-ata/aiops/actions/runs/47463905278/artifacts/15908542773) indique transaction en lecture seule, mode DEMO, deux empreintes et zéro reçu d’exécution pour le Run cible. Une mauvaise empreinte, un autre incident et un Run porteur d’un reçu sont rejetés. Une lecture répétée ne change pas le résultat.

Ce test valide la requête sur le **vrai moteur**, mais avec une **fixture**, pas un parcours installé et pas une capture d’écran. Le Run en AAAAA du reçu ne doit pas figurer comme incident opérateur.

## Prochaine preuve opérateur

- Dans un LAB **déjà démarré** et autorisé, reprendre un Run canonique depuis GAMMA et ses deux identifiants Evidence. Garder la preuve n8n ou GLPI séparée si elle porte un autre Run.
- Lancer uniquement le témoin versionné en lecture seule sur le PostgreSQL d’application, pas sur PostgreSQL Temporal. Ne pas rejouer le workflow. Vérifier deux empreintes exactes, le même incident et zéro reçu d’exécution pour ce Run.
- Préserver la sortie native expurgée et le relevé GAMMA. Pour une capture, montrer la sortie SQL du vrai client à côté de la vue du même Run dans GAMMA : mode, Run, incident, deux références et compteur. Ne pas filmer l’authentification, les chaînes d’accès, ni les payloads ; ne pas substituer un tableau recréé à la console.
- Si l’instance d’origine a disparu, offrir le reçu historique sous forme documentaire, sans le transformer en capture. Pour une nouvelle capture, attendre un autre Run exact dans un LAB autorisé ou demander une recette strictement ciblée.

Le [guide du parcours](https://github.com/alimtalbi-ata/aiops/blob/11eb0aaf85c6bc0ecb368aac4358fed392deca68/v3-spike/kit/multiconsole/PARCOURS-OPERATEUR.md) distingue les preuves déjà disponibles : identité du Run dans PostgreSQL, et concordance des empreintes entre n8n, GAMMA et GLPI. La comparaison directe des empreintes dans PostgreSQL reste à exécuter sur un Run installé.
