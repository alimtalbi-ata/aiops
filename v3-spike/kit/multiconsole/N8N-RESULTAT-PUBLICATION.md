# n8n : seuil de publication de l’écran de résultat

Lot dédié : [47450746951](https://github.com/alimtalbi-ata/aiops/actions/runs/47450746951) sur `27616e767b12357b92affcca555fbdd91b48a2a2`. C’est un **LAB source synthétique distinct** du parcours GLPI installé. Aucun résultat n’est déduit du test de connexion [47450244616](https://github.com/alimtalbi-ata/aiops/actions/runs/47450244616), qui prouve uniquement la lecture du workflow après redémarrage.

## Avant d’insérer le plan
1. Ouvrir les trois artefacts de **la même exécution** : `v3-n8n-one-native-seed`, `v3-n8n-one-native-result`, `v3-n8n-one-ui-checkpoints`. Relire leurs identités, empreintes ZIP et CRC. Une archive manquante ou un job interrompu ne qualifie pas le résultat.
2. Exiger le SHA complet et le même Run entre `receipt.json` de la semence et celui du dossier de capture. Le postcheck doit indiquer 1 reçu avant, 2 après, lignes canoniques inchangées et `browser_result_qualified=true`. Le reçu de capture doit attester une requête d’exécution UI, un rejeu rattaché au même Run et aucune autorisation de production.
3. Vérifier les SHA-256 des deux PNG natifs : contexte (canvas) et résultat (panneau visible). Ouvrir le résultat à 100 % : le Run, le nœud et le résultat doivent être lisibles ; aucun secret, champ de connexion ni donnée étrangère ne doit être visible. Regarder aussi le frame exporté.
4. Si conforme, présenter « le même Run revient après un rejeu, sans doublon ni remédiation » et non « le workflow n8n a réparé vCenter ». Placer ce plan près de la légende de LAB source, pas dans le bloc GLPI installé.
5. Si échec, enregistrer le premier point observé : connexion, lecture du workflow, canvas, activation native ou panneau de résultat. Reprendre uniquement à ce point, sans relancer les lots réussis. L’éditeur seul reste une preuve distincte et ne remplace jamais le résultat.

## Constat sur le premier essai

La semence CLI PASS lie `RUN-0E55261F43330508` à `INC-N8N-LAB-VCENTER_API_DOWN-DEMO1` ([reçu](https://github.com/alimtalbi-ata/aiops/actions/runs/47450746951/artifacts/15901902660)). Le [postcheck](https://github.com/alimtalbi-ata/aiops/actions/runs/47450746951/artifacts/15902217458) confirme **1 → 1** reçu de passerelle et les lignes canoniques inchangées. Les deux ZIP correspondent aux empreintes publiées et passent le contrôle CRC. L’échec journalisé est `native owner login HTTP 401`, après recréation du conteneur et **avant le premier clic** ; aucun résultat n8n natif n’est publiable. Le test simple de redémarrage reste valide dans son propre périmètre.

La reprise est [le diagnostic Compose autonome](https://github.com/alimtalbi-ata/aiops/actions/runs/47453618428), sans Core et sans rejouer un incident, destiné à distinguer import d’identifiants, import de workflow, exécution locale sans métier et recréation du conteneur. Aucun contournement de connexion.

## Étape suivante localisée

Le [diagnostic Compose](https://github.com/alimtalbi-ata/aiops/actions/runs/47457132698) a donné cinq connexions HTTP 200 après stabilisation des réglages. Puis [la recette source](https://github.com/alimtalbi-ata/aiops/actions/runs/47457680392) a consigné connexion valide, GET du workflow valide et canvas visible, mais a expiré en attendant la réponse à l’exécution. Son checkpoint est un canvas seul, jamais un résultat.

Le [contrôleur officiel n8n 2.40.6](https://github.com/n8n-io/n8n/blob/n8n%402.40.6/packages/cli/src/workflows/workflows.controller.ts) ajoute le workflow à la route d’exécution manuelle. Le garde et l’attente Playwright acceptaient encore l’ancienne route. Le [correctif](https://github.com/alimtalbi-ata/aiops/commit/6397b579c5784e38ed10e659d80d961689b55aa9) les aligne sur la route du seul workflow synthétique autorisé. L’activation reste native, une seule requête est permise et le verdict UI reste à vérifier.
