# PostgreSQL : preuve à montrer dans la démo

## Vérifié

Le [test moteur PostgreSQL 16](https://github.com/alimtalbi-ata/aiops/actions/runs/47463905278) au commit `8be60d7a98ad9189dcdc0c53d06e26696cb42061` charge les migrations du dépôt sur une base isolée sans port publié. La [trace JSON](https://github.com/alimtalbi-ata/aiops/actions/runs/47463905278/artifacts/15908542773) indique transaction en lecture seule, mode DEMO, deux empreintes et zéro reçu d’exécution pour le Run cible. Une mauvaise empreinte, un autre incident et un Run porteur d’un reçu sont rejetés. Une lecture répétée ne change pas le résultat.

Ce test valide la requête sur le **vrai moteur**, mais avec une **fixture**, pas un parcours installé et pas une capture d’écran. Le Run en AAAAA du reçu ne doit pas figurer comme incident opérateur.

## Prochaine preuve opérateur

- Dans un LAB **déjà démarré** et autorisé, reprendre un Run canonique depuis GAMMA et ses deux identifiants Evidence. Garder la preuve n8n ou GLPI séparée si elle porte un autre Run.
- Lancer uniquement le témoin versionné en lecture seule sur le PostgreSQL d’application, pas sur PostgreSQL Temporal. Ne pas rejouer le workflow. Vérifier deux empreintes exactes, le même incident et zéro reçu d’exécution pour ce Run.
- Préserver la sortie native expurgée et le relevé GAMMA. Pour une capture, montrer la sortie SQL du vrai client à côté de la vue du même Run dans GAMMA : mode, Run, incident, deux références et compteur. Ne pas filmer l’authentification, les chaînes d’accès, ni les payloads ; ne pas substituer un tableau recréé à la console.
- Si l’instance d’origine a disparu, offrir le reçu historique sous forme documentaire, sans le transformer en capture. Pour une nouvelle capture, attendre un autre Run exact dans un LAB autorisé ou demander une recette strictement ciblée.

Le [guide du parcours](https://github.com/alimtalbi-ata/aiops/blob/11eb0aaf85c6bc0ecb368aac4358fed392deca68/v3-spike/kit/multiconsole/PARCOURS-OPERATEUR.md) distingue les preuves déjà disponibles : identité du Run dans PostgreSQL, et concordance des empreintes entre n8n, GAMMA et GLPI. La comparaison directe des empreintes dans PostgreSQL est désormais qualifiée sur **le Run distinct ci-dessous**, pas rétroactivement sur le Run n8n–GLPI.

## Run installé vérifié

La [recette installée](https://github.com/alimtalbi-ata/aiops/actions/runs/47466212630) au SHA `b7fa6e27c42317092e09effdc2b33718cef76207` a récupéré les images signées du [producteur](https://github.com/alimtalbi-ata/aiops/actions/runs/47424226909). Source `5d2c44a6fbf96bd6f5b4ebcd6042f69cd201c9a6`. Le seul nouvel incident synthétique a été admis via GAMMA, sans lancer les compléments métier ni rejouer de workflow. PostgreSQL a été consulté en lecture seule et ne contient aucun reçu d’exécution pour ce Run.

| Champ | Valeur |
|---|---|
| Run | `RUN-5CD2DBF83A2A616E` |
| Incident | `INC-CI-INGEST-9c7b08ab75168e1533cbda25c1bf1b2c` |
| Mode | DEMO |
| `EVD-2BFD3EF0B490D979` | `cb2d924c0e48d07a1e74679a5e9350d706eea16a32c0ba0819893fdc99f1971c` |
| `EVD-B7DDC6ADDB784857` | `8e2e89ca20912cd38c74048890cdf99b47296257e608bb355f24ca32f10d07a4` |

Le [ZIP des quatre reçus](https://github.com/alimtalbi-ata/aiops/actions/runs/47466212630/artifacts/15909431753) a été contrôlé : empreinte `56d9bf7adc6dc578232b0416ebfd853bf1862b6ef22302e55355169bd6491555`, CRC valides, identités Run/incident/empreintes et moteur concordants. Aucun PNG n’est fourni. Ce résultat valide la preuve jointe GAMMA–PostgreSQL, pas la vidéo de ces consoles, ni n8n sur ce Run, ni le candidat #1035, ni la production.
